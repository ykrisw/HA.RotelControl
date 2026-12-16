"""Exercise reconnects and command safety using real loopback TCP sockets."""

import asyncio
import importlib.util
import logging
import unittest
from contextlib import suppress
from pathlib import Path
from unittest.mock import patch

from rotel_simulator import RotelSimulator, wait_for

SPEC = importlib.util.spec_from_file_location(
    "rotel_protocol_under_test",
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "rotel_control"
    / "protocol.py",
)
protocol = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(protocol)


class RotelProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        timing = patch.multiple(
            protocol,
            RESPONSE_TIMEOUT=0.15,
            OPTIONAL_TIMEOUT=0.04,
            POLL_INTERVAL=0.1,
            INITIAL_RETRY=0.04,
            MAX_RETRY=0.2,
        )
        timing.start()
        self.addCleanup(timing.stop)
        self.sim = await RotelSimulator().start()
        self.addAsyncCleanup(self.sim.stop)
        self.changes = []
        self.client = protocol.RotelClient(
            "127.0.0.1",
            self.sim.port,
            lambda: self.changes.append(self.client.available),
        )
        self.task = None
        self.addAsyncCleanup(self.stop_client)

    def start_client(self):
        self.task = asyncio.create_task(self.client.run())

    async def stop_client(self):
        if self.task is not None:
            self.task.cancel()
            with suppress(asyncio.CancelledError):
                await self.task
            self.task = None

    async def test_probe_requires_matching_response_and_closes_socket(self):
        self.sim.fragment = True
        await protocol.probe("127.0.0.1", self.sim.port)
        await wait_for(lambda: not self.sim.connections)
        self.sim.ignored_queries.add("power")
        with self.assertRaises(protocol.ResponseTimeout):
            await protocol.probe("127.0.0.1", self.sim.port)
        await wait_for(lambda: not self.sim.connections)

    async def test_initial_state_zero_and_all_fields_from_fragmented_frames(self):
        self.sim.fragment = True
        messages = []
        handler = logging.Handler()
        handler.emit = messages.append
        logger = logging.getLogger(protocol.__name__)
        logger.addHandler(handler)
        self.addCleanup(logger.removeHandler, handler)
        self.start_client()
        await wait_for(lambda: self.client.available)
        self.assertEqual(
            self.client.state,
            {
                "power": True,
                "source": "OPT 1",
                "volume": 0,
                "mute": False,
                "freq": "44.1k",
                "bypass": False,
                "bass": 2,
                "treble": 0,
                "balance": -2,
                "speaker": "a",
                "dimmer": 3,
                "pcusb_class": "2",
                "update_mode": "auto",
            },
        )
        self.assertFalse(any(record.levelno >= logging.WARNING for record in messages))
        self.assertFalse(any(command.endswith("!") for command in self.sim.received))
        await self.stop_client()
        await wait_for(lambda: not self.sim.connections)

    async def test_commands_volume_limit_zero_and_deduplication(self):
        self.start_client()
        await wait_for(lambda: self.client.available)
        await asyncio.gather(
            *(self.client.set_value("power", False, "power_off!") for _ in range(3))
        )
        await self.client.set_value("power", True, "power_on!")
        await self.client.set_value("source", "PC-USB", "pcusb!")
        await self.client.set_value("source", "CD", "cd!")
        await self.client.set_value("mute", True, "mute_on!")
        await self.client.set_value("mute", False, "mute_off!")
        for step in (-1, 1, 1, 1, -1, -1, -1):
            await self.client.step_volume(step, 2)
        self.assertEqual(self.client.state["volume"], 0)
        self.assertEqual(self.client.state["source"], "CD")
        self.assertEqual(
            [c for c in self.sim.received if c.endswith("!")],
            [
                "power_off!",
                "power_on!",
                "pcusb!",
                "cd!",
                "mute_on!",
                "mute_off!",
                "vol_01!",
                "vol_02!",
                "vol_01!",
                "vol_00!",
            ],
        )
        self.assertEqual(self.sim.max_connections, 1)

    async def test_unresponsive_established_socket_is_replaced_and_resynced(self):
        self.start_client()
        await wait_for(lambda: self.client.available)
        self.sim.silent = True
        self.assertEqual(len(self.sim.connections), 1)
        await wait_for(lambda: not self.client.available)
        self.sim.values.update(volume="17", source="coax1", balance="R03", freq="96k")
        self.sim.silent = False
        await wait_for(lambda: self.client.available)
        self.assertEqual(self.client.state["volume"], 17)
        self.assertEqual(self.client.state["source"], "COAX 1")
        self.assertEqual(self.client.state["balance"], 3)
        self.assertEqual(self.client.state["freq"], "96k")
        self.assertFalse(any(c.endswith("!") for c in self.sim.received))
        self.assertEqual(self.sim.max_connections, 1)

    async def test_lost_acknowledgement_never_replays_command_or_queued_action(self):
        self.start_client()
        await wait_for(lambda: self.client.available)
        self.sim.freeze_after_command = True
        results = await asyncio.gather(
            self.client.step_volume(1, 40),
            self.client.step_volume(1, 40),
            return_exceptions=True,
        )
        self.assertTrue(
            all(isinstance(result, protocol.CommunicationError) for result in results)
        )
        await wait_for(lambda: not self.client.available)
        self.sim.freeze_after_command = self.sim.silent = False
        await wait_for(lambda: self.client.available)
        self.assertEqual(self.client.state["volume"], 1)
        self.assertEqual([c for c in self.sim.received if c.endswith("!")], ["vol_01!"])

    async def test_device_restart_and_later_listener_availability(self):
        await self.sim.stop()
        self.start_client()
        await asyncio.sleep(0.22)
        self.assertFalse(self.client.available)
        await self.sim.start()
        await wait_for(lambda: self.client.available)
        await self.sim.stop()
        await wait_for(lambda: not self.client.available)
        self.sim.values.update(mute="on", volume="00")
        await self.sim.start()
        await wait_for(lambda: self.client.available)
        self.assertIs(self.client.state["mute"], True)
        self.assertEqual(self.client.state["volume"], 0)

    async def test_missing_optional_value_does_not_invent_volume_or_reuse_stale_state(
        self,
    ):
        self.sim.ignored_queries.update({"freq", "speaker", "volume"})
        self.start_client()
        await wait_for(lambda: self.client.available)
        self.assertFalse({"freq", "speaker", "volume"} & self.client.state.keys())
        with self.assertRaises(protocol.CommunicationError):
            await self.client.step_volume(1, 40)
        self.assertFalse(any(c.endswith("!") for c in self.sim.received))

    async def test_stopping_blocks_new_connections_attempts(self):
        self.sim.silent = True
        self.start_client()
        await wait_for(lambda: bool(self.sim.connections))
        await self.stop_client()
        await wait_for(lambda: not self.sim.connections)
        count = len(self.sim.received)
        await asyncio.sleep(0.25)
        self.assertEqual(len(self.sim.received), count)

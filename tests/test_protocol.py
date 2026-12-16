"""Exercise reconnects and command safety using real loopback TCP sockets."""

import asyncio
import importlib.util
import logging
import unittest
import weakref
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
        await self.client.set_value("power", False, "power_off!")
        await self.client.set_value("power", False, "power_off!")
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
        self.sim.values["power"] = "off"
        self.sim.ignored_queries.update({"freq", "speaker", "volume"})
        self.start_client()
        await wait_for(lambda: self.client.available)
        self.assertFalse({"freq", "speaker", "volume"} & self.client.state.keys())
        await self.client.step_volume(1, 40)
        await self.client.set_volume(40, 40)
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

    async def test_standby_timeout_cannot_supply_a_later_volume_step(self):
        self.sim.values["power"] = "off"
        self.sim.ignored_queries.add("volume")
        self.start_client()
        await wait_for(lambda: self.client.available)
        old = self.client._session
        self.assertTrue(old.volume_read_expired)

        self.sim.values.update(power="on", volume="11")
        self.sim.ignored_queries.clear()
        for writer in self.sim.connections:
            writer.write(b"power=on$volume=90$")
        await wait_for(lambda: self.client.state.get("power") is True)
        with self.assertRaises(protocol.CommunicationError):
            await self.client.step_volume(1, 96)
        await wait_for(
            lambda: self.client.available and self.client._session is not old
        )
        self.assertEqual(self.client.state["volume"], 11)
        self.assertFalse(any(command.endswith("!") for command in self.sim.received))

    async def test_conflicting_volume_frames_fail_closed_before_a_write(self):
        self.start_client()
        await wait_for(lambda: self.client.available)
        self.sim.ignored_queries.add("volume")
        start = len(self.sim.received)
        command = asyncio.create_task(self.client.step_volume(1, 96))
        await wait_for(lambda: self.sim.received[start:] == ["power?", "volume?"])
        self.sim.ignored_queries.clear()
        for writer in self.sim.connections:
            writer.write(b"volume=91$volume=12$")
        with self.assertRaises(protocol.CommunicationError):
            await command
        self.assertFalse(any(command.endswith("!") for command in self.sim.received))

    async def test_concurrent_volume_steps_do_not_accumulate(self):
        self.start_client()
        await wait_for(lambda: self.client.available)
        outcomes = await asyncio.gather(
            *(self.client.step_volume(1, 96) for _ in range(100)),
            return_exceptions=True,
        )
        self.assertEqual(outcomes.count(None), 1)
        self.assertTrue(
            all(
                outcome is None or isinstance(outcome, protocol.CommunicationError)
                for outcome in outcomes
            )
        )
        self.assertEqual([c for c in self.sim.received if c.endswith("!")], ["vol_01!"])

    async def test_absolute_volume_boundaries_and_recovery_from_above_limit(self):
        self.start_client()
        await wait_for(lambda: self.client.available)
        await self.client.set_volume(96, 96)
        await self.client.step_volume(1, 96)
        await self.client.step_volume(-1, 80)
        with self.assertRaises(ValueError):
            await self.client.set_volume(96, 80)
        await self.client.set_volume(0, 80)
        await self.client.step_volume(-1, 80)
        self.assertEqual(
            [c for c in self.sim.received if c.endswith("!")],
            ["vol_96!", "vol_95!", "vol_00!"],
        )

    async def test_long_outage_retries_are_bounded_and_leave_no_reader_tasks(self):
        self.sim.silent = True
        baseline = set(asyncio.all_tasks())
        sessions = []
        connected_at = []
        connect = protocol._Session.connect

        async def track_connection(*args):
            session = await connect(*args)
            sessions.append(weakref.ref(session))
            connected_at.append(asyncio.get_running_loop().time())
            return session

        with patch.object(protocol._Session, "connect", side_effect=track_connection):
            self.start_client()
            await wait_for(lambda: self.sim.received.count("power?") >= 8, timeout=5)
            self.assertFalse(self.client.available)
            self.assertEqual(self.sim.max_connections, 1)
            steady_intervals = [
                b - a for a, b in zip(connected_at[-4:], connected_at[-3:])
            ]
            self.assertTrue(
                all(interval >= protocol.MAX_RETRY for interval in steady_intervals)
            )

            self.sim.values.update(volume="96", source="usb", speaker="a_b")
            self.sim.silent = False
            await wait_for(lambda: self.client.available)
            self.assertEqual(self.client.state["volume"], 96)
            self.assertEqual(self.client.state["source"], "USB")
            self.assertEqual(self.client.state["speaker"], "a_b")
            self.assertFalse(
                any(command.endswith("!") for command in self.sim.received)
            )
            self.assertEqual(sum(ref() is not None for ref in sessions), 1)
            await self.stop_client()
            await wait_for(lambda: not self.sim.tasks)
        self.assertTrue(all(ref() is None for ref in sessions))
        self.assertEqual(set(asyncio.all_tasks()), baseline)

    async def test_external_power_change_does_not_suppress_an_absolute_request(self):
        self.start_client()
        await wait_for(lambda: self.client.available)
        self.sim.values["power"] = "off"
        self.assertIs(self.client.state["power"], True)
        await self.client.set_value("power", True, "power_on!")
        self.assertEqual(
            [c for c in self.sim.received if c.endswith("!")], ["power_on!"]
        )
        self.assertIs(self.client.state["power"], True)

    async def test_complete_overlong_frame_ends_the_session(self):
        self.start_client()
        await wait_for(lambda: self.client.available)
        old = self.client._session
        # A 4097-byte complete frame must be rejected even when the last
        # chunk contains its delimiter and would leave an empty buffer.
        for writer in self.sim.connections:
            writer.write(b"x" * (protocol.MAX_FRAME_SIZE + 1) + b"$")
        await wait_for(old.ended.is_set)
        await wait_for(
            lambda: self.client.available and self.client._session is not old
        )

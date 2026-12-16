"""A loopback-only ROTEL simulator with controllable transport failures."""

import asyncio
import re
from contextlib import suppress


async def wait_for(predicate, timeout=3):
    async with asyncio.timeout(timeout):
        while not predicate():
            await asyncio.sleep(0.01)


class RotelSimulator:
    def __init__(self, port=0):
        self.port = port
        self.server = None
        self.connections = set()
        self.tasks = set()
        self.received = []
        self.ignored_queries = set()
        self.max_connections = 0
        self.silent = False
        self.freeze_after_command = False
        self.fragment = False
        self.values = {
            "power": "on",
            "source": "opt1",
            "volume": "00",
            "mute": "off",
            "freq": "44.1k",
            "bypass": "off",
            "bass": "+02",
            "treble": "000",
            "balance": "L02",
            "speaker": "a",
            "dimmer": "3",
            "pcusb_class": "2",
            "update_mode": "auto",
        }

    async def start(self):
        self.server = await asyncio.start_server(self._handle, "127.0.0.1", self.port)
        self.port = self.server.sockets[0].getsockname()[1]
        return self

    async def stop(self):
        if self.server is not None:
            self.server.close()
            self.disconnect()
            await self.server.wait_closed()
        self.disconnect()
        if self.tasks:
            await asyncio.gather(*self.tasks)

    def disconnect(self):
        for writer in self.connections:
            writer.transport.abort()

    async def _handle(self, reader, writer):
        task = asyncio.current_task()
        self.tasks.add(task)
        self.connections.add(writer)
        self.max_connections = max(self.max_connections, len(self.connections))
        try:
            while match := re.match(
                rb"(.*?)([!?])$", await reader.readuntil((b"!", b"?"))
            ):
                command = match[0].decode()
                key, suffix = match[1].decode(), match[2]
                self.received.append(command)
                if self.silent:
                    continue
                if suffix == b"!":
                    self._apply(key)
                    if self.freeze_after_command:
                        self.silent = True
                    continue
                if key in self.ignored_queries:
                    continue
                if key == "pcusb":
                    key = "pcusb_class"
                if key not in self.values:
                    continue
                response = f"{key}={self.values[key]}$".encode()
                if self.fragment:
                    writer.write(response[:3])
                    await writer.drain()
                    await asyncio.sleep(0.005)
                    response = response[3:] + b"\n"
                writer.write(response)
                await writer.drain()
        except (OSError, asyncio.IncompleteReadError):
            pass
        finally:
            self.connections.discard(writer)
            writer.close()
            with suppress(OSError):
                await writer.wait_closed()
            self.tasks.discard(task)

    def _apply(self, key):
        if key.startswith("vol_"):
            self.values["volume"] = key.removeprefix("vol_")
        elif key.startswith(("power_", "mute_")):
            field, value = key.split("_", 1)
            self.values[field] = value
        else:
            self.values["source"] = {"cd": "analog_cd", "pcusb": "pc_usb"}.get(key, key)
            self.values["freq"] = {"coax1": "96K", "opt2": ""}.get(key, "44.1k")


if __name__ == "__main__":
    import sys

    async def main():
        simulator = await RotelSimulator(int(sys.argv[1])).start()
        try:
            await asyncio.Event().wait()
        finally:
            await simulator.stop()

    asyncio.run(main())

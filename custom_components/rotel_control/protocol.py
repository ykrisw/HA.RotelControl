"""Local Rotel ASCII protocol and supervised TCP session.

Modified from k4Mr3/Rotel-RA-1572 (Apache-2.0). See UPSTREAM.md.
"""

import asyncio
import logging
import re
from collections.abc import Callable
from contextlib import asynccontextmanager, suppress

_LOGGER = logging.getLogger(__name__)

CONNECT_TIMEOUT = 3.0
WRITE_TIMEOUT = 1.0
RESPONSE_TIMEOUT = 1.5
OPTIONAL_TIMEOUT = 0.75
CLOSE_TIMEOUT = 0.5
POLL_INTERVAL = 10.0
INITIAL_RETRY = 1.0
MAX_RETRY = 30.0
MAX_FRAME_SIZE = 4096
FRAME_END = re.compile(rb"[$\n]")

SOURCES = {
    "phono": "PHONO",
    "cd": "CD",
    "analog_cd": "CD",
    "bal_xlr": "XLR",
    "tuner": "TUNER",
    "aux": "AUX",
    "opt1": "OPT 1",
    "opt2": "OPT 2",
    "coax1": "COAX 1",
    "coax2": "COAX 2",
    "usb": "USB",
    "pc_usb": "PC-USB",
    "pcusb": "PC-USB",
    "bluetooth": "BLUETOOTH",
}
SOURCE_COMMANDS = {label: key for key, label in reversed(tuple(SOURCES.items()))}
SOURCE_COMMANDS["PC-USB"] = "pcusb"
SOURCE_LIST = list(dict.fromkeys(SOURCES.values()))

PLAYER_FIELDS = ("source", "volume", "mute", "freq")
OTHER_FIELDS = {
    "bypass": "bypass",
    "bass": "bass",
    "treble": "treble",
    "balance": "balance",
    "speaker": "speaker",
    "dimmer": "dimmer",
    "pcusb_class": "pcusb",
    "update_mode": "update_mode",
}


class CommunicationError(Exception):
    """The current TCP session or command could not be confirmed."""


class ResponseTimeout(CommunicationError):
    """The connected device did not answer a particular query."""


def _parse_value(key: str, raw: str) -> str | int | bool | None:
    """Accept only well-formed values for the fields we represent."""
    value = raw.strip().lower()
    match key:
        case "power":
            if value in ("on", "off", "standby", "stand_by", "stand-by"):
                return value == "on"
        case "mute" | "bypass":
            if value in ("on", "off"):
                return value == "on"
        case "source":
            if value in SOURCES:
                return SOURCES[value]
        case "volume":
            if re.fullmatch(r"[0-9]{1,3}", value) and int(value) <= 96:
                return int(value)
        case "bass" | "treble" | "dimmer":
            if re.fullmatch(r"[+-]?[0-9]{1,3}", value):
                return int(value)
        case "balance":
            if re.fullmatch(r"(?:[lr][0-9]{1,3}|0{1,3})", value):
                return (
                    -int(value[1:]) if value.startswith("l") else int(value.lstrip("r"))
                )
        case "speaker":
            if value in ("off", "a", "b", "a_b"):
                return value
        case "freq" | "pcusb_class" | "update_mode":
            # These devices can return an empty frequency when there is no signal.
            return value
    return None


class _Session:
    """Own a single connection and correlate framed responses with serial queries."""

    def __init__(self, reader, writer, on_update) -> None:
        self._reader = reader
        self._writer = writer
        self._on_update = on_update
        self._pending: tuple[str, asyncio.Future] | None = None
        self.ended = asyncio.Event()
        self.volume_read_expired = False

    @classmethod
    async def connect(cls, host, port, on_update):
        try:
            async with asyncio.timeout(CONNECT_TIMEOUT):
                reader, writer = await asyncio.open_connection(host, port)
        except (OSError, TimeoutError) as err:
            raise CommunicationError from err
        return cls(reader, writer, on_update)

    async def listen(self) -> None:
        buffer = bytearray()
        try:
            while chunk := await self._reader.read(1024):
                buffer.extend(chunk)
                start = 0
                for end in FRAME_END.finditer(buffer):
                    if end.start() - start > MAX_FRAME_SIZE:
                        raise CommunicationError
                    self._process_frame(buffer[start : end.start()])
                    start = end.end()
                del buffer[:start]
                if len(buffer) > MAX_FRAME_SIZE:
                    raise CommunicationError
        except (OSError, CommunicationError):
            pass
        finally:
            self.abort()

    def _process_frame(self, frame: bytearray) -> None:
        key, separator, raw = (
            frame.decode("ascii", errors="replace").strip().partition("=")
        )
        if not separator:
            return
        key = key.lower()
        if key == "pcusb":
            key = "pcusb_class"
        value = _parse_value(key, raw)
        if value is None:
            return
        self._on_update(key, value)
        if self._pending is not None:
            expected, result = self._pending
            if key == expected and not result.done():
                result.set_result(value)

    def abort(self) -> None:
        """Stop accepting responses and discard queued bytes on a failed socket."""
        if self.ended.is_set():
            return
        self.ended.set()
        self._writer.transport.abort()
        if self._pending is not None:
            result = self._pending[1]
            if not result.done():
                result.set_result(None)

    async def close(self) -> None:
        self.abort()
        with suppress(OSError, TimeoutError):
            async with asyncio.timeout(CLOSE_TIMEOUT):
                await self._writer.wait_closed()

    async def write(self, command: str) -> None:
        if self.ended.is_set():
            raise CommunicationError
        try:
            self._writer.write(command.encode("ascii"))
            async with asyncio.timeout(WRITE_TIMEOUT):
                await self._writer.drain()
        except (OSError, TimeoutError) as err:
            self.abort()
            raise CommunicationError from err

    async def query(
        self, key: str, command: str | None = None, *, timeout: float | None = None
    ):
        """Read a matching field. The caller serializes operations on this stream."""
        result = asyncio.get_running_loop().create_future()
        self._pending = (key, result)
        try:
            await self.write(f"{command or key}?")
            async with asyncio.timeout(
                RESPONSE_TIMEOUT if timeout is None else timeout
            ):
                value = await result
            if value is None or self.ended.is_set():
                raise CommunicationError
            return value
        except TimeoutError as err:
            if key == "volume":
                self.volume_read_expired = True
            raise ResponseTimeout from err
        finally:
            self._pending = None


async def probe(host: str, port: int) -> None:
    """Verify that the endpoint answers the non-mutating Rotel power query."""
    session = await _Session.connect(host, port, lambda _key, _value: None)
    listener = asyncio.create_task(session.listen())
    try:
        await session.query("power")
    finally:
        await _close_session(session, listener)


async def _close_session(session: _Session, listener: asyncio.Task) -> None:
    # Discard buffered writes before yielding, including during cancellation.
    session.abort()
    listener.cancel()
    try:
        await asyncio.gather(listener, return_exceptions=True)
    finally:
        await session.close()


class RotelClient:
    """Reconnect independently of HA setup and publish confirmed device state."""

    def __init__(self, host: str, port: int, on_change: Callable[[], None]) -> None:
        self.host = host
        self.port = port
        self.state: dict[str, str | int | bool] = {}
        self._on_change = on_change
        self._session: _Session | None = None
        self._ready = False
        self._lock = asyncio.Lock()
        self._control_pending = False

    @property
    def available(self) -> bool:
        return (
            self._ready
            and self._session is not None
            and not self._session.ended.is_set()
        )

    def _receive(self, key, value) -> None:
        if key in ("source", "power") and self.state.get(key) != value:
            self.state.pop("freq", None)
        if self.state.get(key) != value:
            self.state[key] = value
            if self.available:
                self._on_change()

    def _mark_unavailable(self) -> None:
        if self._ready:
            self._ready = False
            self._on_change()

    async def run(self) -> None:
        """Own the connection and its reader through every retry and shutdown."""
        backoff = INITIAL_RETRY
        outage_logged = False
        while True:
            session = None
            listener = None
            try:
                session = await _Session.connect(self.host, self.port, self._receive)
                self._session = session
                self.state.clear()
                listener = asyncio.create_task(session.listen())
                await self._synchronize(session, full=True)
                self._ready = True
                self._on_change()
                if outage_logged:
                    _LOGGER.info("Restored communication with ROTEL")
                    outage_logged = False
                # An endpoint that briefly answers and then drops still gets backoff.
                while True:
                    try:
                        async with asyncio.timeout(POLL_INTERVAL):
                            await session.ended.wait()
                    except TimeoutError:
                        await self._synchronize(session, full=False)
                        backoff = INITIAL_RETRY
                    else:
                        raise CommunicationError
            except CommunicationError:
                if not outage_logged:
                    _LOGGER.info("ROTEL unavailable, retrying automatically")
                    outage_logged = True
            finally:
                self._session = None
                try:
                    self._mark_unavailable()
                finally:
                    if session is not None and listener is not None:
                        await _close_session(session, listener)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, MAX_RETRY)

    async def _optional_query(self, session, key, command=None) -> None:
        try:
            await session.query(key, command, timeout=OPTIONAL_TIMEOUT)
        except ResponseTimeout:
            if key in self.state:
                del self.state[key]
                if self.available:
                    self._on_change()

    async def _synchronize(self, session: _Session, *, full: bool) -> None:
        # Yield the lock between queries so a button never queues behind a whole poll.
        async with self._lock:
            await session.query("power")
        for key in PLAYER_FIELDS:
            async with self._lock:
                if key != "volume":
                    await self._optional_query(session, key)
                elif self.state.get("power") is True:
                    await self._read_volume(session)
                elif not session.volume_read_expired:
                    await self._optional_query(session, key)
        if full:
            for key, command in OTHER_FIELDS.items():
                async with self._lock:
                    await self._optional_query(session, key, command)
        if session.ended.is_set():
            raise CommunicationError

    @asynccontextmanager
    async def _control_session(self):
        """Accept one user intent at a time without queuing further commands."""
        observed = self._session
        if observed is None or not self.available or self._control_pending:
            raise CommunicationError
        self._control_pending = True
        try:
            async with self._lock:
                if not self.available or self._session is not observed:
                    raise CommunicationError
                yield observed
        finally:
            self._control_pending = False

    async def set_value(self, key, value, command) -> None:
        """Send a single absolute command and read back the affected field."""
        async with self._control_session() as session:
            if self.state.get(key) == value:
                try:
                    if await session.query(key) == value:
                        return
                except (asyncio.CancelledError, CommunicationError):
                    session.abort()
                    self._mark_unavailable()
                    raise
            await self._apply(session, key, command, value)

    async def _read_volume(self, session: _Session) -> int:
        # The protocol has no request IDs. A reply to an expired volume read
        # could otherwise satisfy the next read on the same stream.
        if session.volume_read_expired:
            raise CommunicationError
        volume = await session.query("volume")
        if self.state.get("volume") != volume:
            raise CommunicationError
        return volume

    async def _volume_when_on(self, session: _Session) -> int | None:
        try:
            if not await session.query("power"):
                return None
            return await self._read_volume(session)
        except (asyncio.CancelledError, CommunicationError):
            session.abort()
            self._mark_unavailable()
            raise

    async def set_volume(self, level: int, maximum: int) -> None:
        """Set an absolute level after verifying the device is on."""
        if not 0 <= level <= maximum <= 96:
            raise ValueError("ROTEL volume outside the configured range")
        async with self._control_session() as session:
            volume = await self._volume_when_on(session)
            if volume is not None and volume != level:
                await self._apply(session, "volume", f"vol_{level:02d}!", level)

    async def step_volume(self, step: int, maximum: int) -> None:
        """Resolve a one-unit step from the volume reported on this session."""
        async with self._control_session() as session:
            volume = await self._volume_when_on(session)
            if volume is None:
                return
            level = volume + step
            # Allow a decrease when a physical control has set volume above the cap.
            if 0 <= level <= 96 and (level <= maximum or step < 0):
                await self._apply(session, "volume", f"vol_{level:02d}!", level)

    async def _apply(self, session, key, command, expected) -> None:
        try:
            await session.write(command)
            value = await session.query(key)
            if value != expected:
                raise CommunicationError
            if key in ("power", "source"):
                await self._optional_query(session, "freq")
            if key == "power" and value and session.volume_read_expired:
                # A standby timeout must not be carried into an active session.
                session.abort()
                self._mark_unavailable()
        except (asyncio.CancelledError, CommunicationError):
            # A command may already have taken effect. Abandon the session and
            # re-read state, with no automatic replay.
            session.abort()
            self._mark_unavailable()
            raise

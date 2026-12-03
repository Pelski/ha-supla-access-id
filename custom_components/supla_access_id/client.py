"""Authenticated push client for a shared SUPLA location."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, replace
import logging
import ssl
from struct import pack
import time

from . import protocol as srpc
from .protocol import Action, Channel, Function, ProtocolError

_LOGGER = logging.getLogger(__name__)
GATES = frozenset({Function.GATE, Function.GARAGE_DOOR})
GATE_CONTACTS = frozenset({Function.GATE_CONTACT, Function.GARAGE_CONTACT})


class SuplaError(Exception):
    """The request could not be completed."""


class RegistrationError(SuplaError):
    """SUPLA rejected registration."""

    def __init__(self, code: int) -> None:
        self.code = code
        detail = {
            5: "invalid Access ID or password",
            9: "Access ID is disabled",
            11: "this client is disabled",
            12: "client limit reached",
            17: "enable new client registration (not device registration) in SUPLA Cloud",
            18: "Access ID is not assigned or not active",
        }.get(code, "client registration rejected")
        super().__init__(f"{detail} (SUPLA result {code})")


@dataclass(frozen=True, slots=True)
class Connection:
    """Connection details; repr deliberately excludes credentials."""

    host: str
    port: int
    access_id: int
    password: str
    guid: bytes

    def __repr__(self) -> str:
        return f"Connection(host={self.host!r}, port={self.port})"


class SuplaClient:
    """One event-loop-owned SUPLA client and its latest observations."""

    def __init__(self, config: Connection, tls: ssl.SSLContext) -> None:
        self.config = config
        self._tls = tls
        self.channels: dict[int, Channel] = {}
        self._relations: dict[int, set[tuple[int, int]]] = {}
        self._relations_ready = False
        self._listeners: set[Callable[[], None]] = set()
        self._writer: asyncio.StreamWriter | None = None
        self._sequence = 0
        self._pending: tuple[Action, int, asyncio.Future[int | None]] | None = None

    def listen(self, callback: Callable[[], None]) -> Callable[[], None]:
        """Subscribe to catalog, state and availability changes."""
        self._listeners.add(callback)
        return lambda: self._listeners.discard(callback)

    def _notify(self) -> None:
        for callback in tuple(self._listeners):
            callback()

    def channel(self, channel_id: int, function: Function) -> Channel | None:
        """Return a channel only if the server still assigns it the same function."""
        channel = self.channels.get(channel_id)
        return channel if channel is not None and channel.function == function else None

    def gate_closed(self, channel: Channel) -> bool | None:
        """Use the primary contact, never the relay or the partial-open contact."""
        if not channel.value.online or not self._relations_ready:
            return None
        relations = self._relations.get(channel.id, ())
        primary = [child for child, kind in relations if kind == srpc.OPENING_SENSOR]
        if len(primary) != 1:
            return None
        if (sensor := self.channels.get(primary[0])) is not None:
            if sensor.function in GATE_CONTACTS and sensor.value.online:
                return bool(sensor.value.raw[0])
            return None
        # The primary contact can be hidden from the client. A gate subvalue is
        # unambiguous only when no partial contact shares its online flag.
        if len(relations) == 1 and channel.value.related_type == srpc.SUBVALUE_SENSOR:
            return bool(channel.value.related[0])
        return None

    async def execute(
        self, channel_id: int, function: Function, action: Action, params: bytes = b""
    ) -> None:
        """Send one action and wait for acceptance, not movement confirmation."""
        writer = self._writer
        channel = self.channel(channel_id, function)
        if writer is None or writer.is_closing() or channel is None or not channel.value.online:
            raise SuplaError("SUPLA channel unavailable")
        if function in GATES and self.gate_closed(channel) is None:
            raise SuplaError("primary gate contact is not available")
        if self._pending is not None:
            raise SuplaError("another SUPLA command is still awaiting a reply")
        result = asyncio.get_running_loop().create_future()
        self._pending = (action, channel_id, result)
        try:
            async with asyncio.timeout(10):
                await self._send(
                    writer,
                    srpc.EXECUTE_ACTION,
                    srpc.ACTION.pack(action, channel_id, srpc.SUBJECT_CHANNEL, len(params))
                    + params,
                )
                code = await asyncio.shield(result)
        except (OSError, TimeoutError) as err:
            writer.close()
            raise SuplaError("SUPLA did not confirm the command; it was not retried") from err
        except asyncio.CancelledError:
            if not result.done():
                writer.close()
            raise
        finally:
            result.cancel()
            self._pending = None
        if code is None:
            raise SuplaError("SUPLA connection lost; the command was not retried")
        if code != srpc.RESULT_OK:
            raise SuplaError(f"SUPLA rejected the command (result {code})")

    async def run(self, on_invalid_auth: Callable[[], None]) -> None:
        """Reconnect with the same GUID; wait for the registration window if needed."""
        delay = 2
        last_error: str | None = None
        while True:
            try:
                await self._session()
            except (OSError, TimeoutError, EOFError, ProtocolError, RegistrationError) as err:
                if self._writer is not None:
                    delay = 2
                    last_error = None
                if isinstance(err, RegistrationError) and err.code == 5:
                    on_invalid_auth()
                    return
                message = str(err) if not isinstance(err, TimeoutError) else "connection timed out"
                if message != last_error:
                    _LOGGER.warning("SUPLA %s: %s", self.config.host, message)
                    last_error = message
            finally:
                self._writer = None
                self.channels.clear()
                self._relations.clear()
                self._relations_ready = False
                if self._pending is not None and not self._pending[2].done():
                    self._pending[2].set_result(None)
                self._notify()
            await asyncio.sleep(delay)
            delay = min(delay * 2, 30)

    async def _send(
        self, writer: asyncio.StreamWriter, call: int, payload: bytes = b""
    ) -> None:
        self._sequence = self._sequence % 0xFFFFFFFF + 1
        writer.write(srpc.frame(self._sequence, call, payload))
        async with asyncio.timeout(10):
            await writer.drain()

    async def _session(self) -> None:
        config = self.config
        async with asyncio.timeout(12):
            reader, writer = await asyncio.open_connection(
                config.host, config.port, ssl=self._tls, server_hostname=config.host
            )
        pinger: asyncio.Task[None] | None = None
        try:
            async with asyncio.timeout(12):
                await self._send(
                    writer,
                    srpc.REGISTER_CLIENT,
                    srpc.REGISTER.pack(
                        config.access_id, config.password.encode(), config.guid,
                        b"Home Assistant (Access ID)", b"0.1.0", config.host.encode(),
                    ),
                )
                call, data = await srpc.read_packet(reader)
            if call == srpc.VERSION_ERROR:
                raise ProtocolError("server does not support SRPC v21")
            if call != srpc.REGISTER_CLIENT_RESULT or len(data) != srpc.REGISTER_RESULT.size:
                raise ProtocolError("unexpected registration reply")
            code, client_id, _, _, _, _, _, activity, _, _, _ = srpc.REGISTER_RESULT.unpack(data)
            if code != srpc.RESULT_OK:
                raise RegistrationError(code)
            self._writer = writer
            _LOGGER.info("SUPLA %s: registered as client %s", config.host, client_id)
            pinger = asyncio.create_task(self._ping(writer, max(1, min(25, activity // 2))))
            while True:
                async with asyncio.timeout(max(12, min(65, activity))):
                    call, data = await srpc.read_packet(reader)
                if self._process(call, data):
                    await self._send(writer, srpc.GET_NEXT)
        finally:
            writer.close()
            if pinger is not None:
                pinger.cancel()
                await asyncio.gather(pinger, return_exceptions=True)
            try:
                async with asyncio.timeout(2):
                    await writer.wait_closed()
            except (OSError, TimeoutError):
                pass

    async def _ping(self, writer: asyncio.StreamWriter, interval: int) -> None:
        try:
            while True:
                await asyncio.sleep(interval)
                seconds, micros = divmod(time.time_ns() // 1000, 1_000_000)
                await self._send(writer, srpc.PING, pack("<qq", seconds, micros))
        except (OSError, TimeoutError):
            writer.close()

    def _process(self, call: int, data: bytes) -> bool:
        if call == srpc.CHANNEL_PACK:
            self.channels.update((channel.id, channel) for channel in srpc.read_channels(data))
            self._notify()
        elif call in (srpc.CHANNEL_VALUE_PACK, srpc.CHANNEL_VALUE_UPDATE):
            changed = False
            for channel_id, value in srpc.read_values(data, packed=call == srpc.CHANNEL_VALUE_PACK):
                if (channel := self.channels.get(channel_id)) is not None and channel.value != value:
                    self.channels[channel_id] = replace(channel, value=value)
                    changed = True
            if changed:
                self._notify()
        elif call == srpc.CHANNEL_RELATION_PACK:
            first, final, relations = srpc.read_relations(data)
            if first:
                self._relations.clear()
            self._relations_ready = final
            for parent, child, kind in relations:
                self._relations.setdefault(parent, set()).add((child, kind))
            self._notify()
        elif call == srpc.EXECUTE_ACTION_RESULT:
            if len(data) != srpc.ACTION_RESULT.size:
                raise ProtocolError("invalid action result")
            code, action, channel_id, subject_type = srpc.ACTION_RESULT.unpack(data)
            if (
                self._pending is not None
                and self._pending[:2] == (action, channel_id)
                and subject_type == srpc.SUBJECT_CHANNEL
                and not self._pending[2].done()
            ):
                self._pending[2].set_result(code)
            return False
        else:
            return call in srpc.PAGED_CALLS
        return True

# SPDX-License-Identifier: GPL-2.0-or-later
# SRPC wire definitions are based on SUPLA Core, © AC SOFTWARE SP. Z O.O.

"""SUPLA SRPC v21 wire format (supla-core/supla-common/{proto.h,srpc.c})."""

from __future__ import annotations

from asyncio import StreamReader
from collections.abc import Iterator
from dataclasses import dataclass
from enum import IntEnum
from struct import Struct

VERSION = 21  # Channel relations and native actions; compact ChannelPack_D.
TAG = b"SUPLA"
HEADER = Struct("<5sBIII")
MAX_PAYLOAD = 10240
REGISTER = Struct("<i33s16s201s21s65s")
REGISTER_RESULT = Struct("<iihhhhiBBBI")
ACTION = Struct("<iiBH")
ACTION_RESULT = Struct("<Biii")
PACK = Struct("<ii")
RELATION = Struct("<Biih")
CHANNEL_VALUE = Struct("<BiB8s8sB")
# TSC_SuplaChannel_D, skipping unused fields without changing wire offsets.
CHANNEL = Struct("<xi8xii17xB8s8sBI")

VERSION_ERROR = 30
PING = 40
REGISTER_CLIENT = 85
REGISTER_CLIENT_RESULT = 96
CHANNEL_PACK = 362
CHANNEL_RELATION_PACK = 395
CHANNEL_VALUE_PACK = 401
CHANNEL_VALUE_UPDATE = 171
GET_NEXT = 180
EXECUTE_ACTION = 1000
EXECUTE_ACTION_RESULT = 1020
RESULT_OK = 3
SUBJECT_CHANNEL = 1
OPENING_SENSOR = 1
PARTIAL_OPENING_SENSOR = 2
SUBVALUE_SENSOR = 1
# The server waits for GET_NEXT after these paged lists even if we ignore them.
PAGED_CALLS = frozenset({130, 140, 381, 390, 405, 900, 910})


class ProtocolError(ValueError):
    """Invalid or incompatible SRPC data."""


class Function(IntEnum):
    """Supported SUPLA channel functions."""

    GATE = 20
    GARAGE_DOOR = 30
    TEMPERATURE = 40
    HUMIDITY = 42
    TEMPERATURE_HUMIDITY = 45
    GATEWAY_CONTACT = 50
    GATE_CONTACT = 60
    GARAGE_CONTACT = 70
    DOOR_CONTACT = 100
    SHUTTER = 110
    ROOF_WINDOW = 115
    SHUTTER_CONTACT = 120
    ROOF_WINDOW_CONTACT = 125
    POWER_SWITCH = 130
    LIGHT = 140
    WINDOW_CONTACT = 230
    STAIRCASE_TIMER = 300


class Action(IntEnum):
    """Directional and explicit actions, never a toggle."""

    OPEN = 10
    CLOSE = 20
    SHUT = 30
    REVEAL = 40
    REVEAL_PARTIALLY = 50
    TURN_ON = 60
    TURN_OFF = 70
    STOP = 100


@dataclass(frozen=True, slots=True)
class Value:
    """One observation published by the server."""

    online: bool
    raw: bytes
    related: bytes
    related_type: int


@dataclass(frozen=True, slots=True)
class Channel:
    """Discovered channel definition and its initial value."""

    id: int
    device_type: int
    function: Function
    caption: str
    value: Value


def frame(sequence: int, call: int, data: bytes = b"") -> bytes:
    """Encode a client packet."""
    return HEADER.pack(TAG, VERSION, sequence, call, len(data)) + data + TAG


async def read_packet(reader: StreamReader) -> tuple[int, bytes]:
    """Read one framed packet from a stream, including its trailer."""
    tag, version, _, call, size = HEADER.unpack(await reader.readexactly(HEADER.size))
    if tag != TAG or not 1 <= version <= 29 or size > MAX_PAYLOAD:
        raise ProtocolError("invalid SRPC frame header")
    data = await reader.readexactly(size)
    if await reader.readexactly(len(TAG)) != TAG:
        raise ProtocolError("invalid SRPC frame trailer")
    return call, data


def pack_header(data: bytes, max_count: int) -> tuple[int, int]:
    """Validate the common list header."""
    if len(data) < PACK.size:
        raise ProtocolError("short SRPC list")
    count, remaining = PACK.unpack_from(data)
    if not 0 <= count <= max_count or remaining < 0:
        raise ProtocolError("invalid SRPC list count")
    return count, remaining


def read_channels(data: bytes) -> Iterator[Channel]:
    """Decode the variable-length captions in TSC_SuplaChannelPack_D."""
    count, _ = pack_header(data, 20)
    offset = PACK.size
    for _ in range(count):
        if len(data) - offset < CHANNEL.size:
            raise ProtocolError("short channel record")
        channel_id, device_type, function, online, raw, subvalue, subvalue_type, size = (
            CHANNEL.unpack_from(data, offset)
        )
        offset += CHANNEL.size
        end = offset + size
        if size > 401 or end > len(data) or (size and data[end - 1] != 0):
            raise ProtocolError("invalid channel caption")
        if function in Function:
            caption = data[offset : end - 1].decode("utf-8", errors="replace") if size else ""
            yield Channel(
                channel_id, device_type, Function(function), caption.strip(),
                Value(online == 1, raw, subvalue, subvalue_type),
            )
        offset = end
    if offset != len(data):
        raise ProtocolError("unexpected data after channel list")


def read_values(data: bytes, *, packed: bool) -> Iterator[tuple[int, Value]]:
    """Decode pushed values, singly or in a channel value pack."""
    if packed:
        count, _ = pack_header(data, 20)
        data = data[PACK.size :]
    else:
        count = 1
    if len(data) != count * CHANNEL_VALUE.size:
        raise ProtocolError("invalid channel value size")
    for _, channel, online, raw, subvalue, subvalue_type in CHANNEL_VALUE.iter_unpack(data):
        yield channel, Value(online == 1, raw, subvalue, subvalue_type)


def read_relations(data: bytes) -> tuple[bool, bool, list[tuple[int, int, int]]]:
    """Decode a snapshot page of parent/child channel relations."""
    count, remaining = pack_header(data, 100)
    if len(data) != PACK.size + count * RELATION.size:
        raise ProtocolError("invalid channel relation size")
    first = count > 0 and bool(data[PACK.size] & 2)
    relations = [
        (parent, child, kind)
        for _, child, parent, kind in RELATION.iter_unpack(data[PACK.size :])
        if child > 0 and parent > 0 and kind in (OPENING_SENSOR, PARTIAL_OPENING_SENSOR)
    ]
    return first, remaining == 0, relations

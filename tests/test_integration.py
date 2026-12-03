"""Exercise the config flows and SRPC over a real local TLS connection."""

import asyncio
from datetime import UTC, datetime, timedelta
from importlib import import_module
from ipaddress import ip_address
from pathlib import Path
from secrets import token_hex
import ssl
from struct import pack, pack_into, unpack
from uuid import uuid4

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_state_change_event

DOMAIN = "supla_access_id"


@pytest.fixture(autouse=True)
def source_components(monkeypatch, enable_custom_integrations):
    """Replace the test harness's mounted fixture directory with this repo."""
    root = Path(__file__).resolve().parents[1] / "custom_components"
    monkeypatch.setattr(import_module("custom_components"), "__path__", [str(root)])


def _channel(channel_id, kind, caption, raw, *, online=1, related=0, related_type=0):
    """Use byte offsets from TSC_SuplaChannel_D, independent of the client codec."""
    fixed = bytearray(60)
    pack_into("<i", fixed, 1, channel_id)
    pack_into("<i", fixed, 5, 7)
    pack_into("<i", fixed, 17, kind)
    fixed[37:39] = bytes([21, online])
    fixed[39:47] = raw
    fixed[47] = related
    fixed[55] = related_type
    encoded = caption.encode() + b"\x00"
    pack_into("<I", fixed, 56, len(encoded))
    return fixed + encoded


def _value(channel_id, raw, *, online=1, related=0, related_type=0):
    return pack("<BiB8s8sB", 1, channel_id, online, raw, bytes([related]), related_type)


async def _read(reader):
    tag, version, _, call, size = unpack("<5sBIII", await reader.readexactly(18))
    assert tag == b"SUPLA" and version == 21
    payload = await reader.readexactly(size)
    assert await reader.readexactly(5) == b"SUPLA"
    return call, payload


def _send(writer, call, payload=b""):
    writer.write(pack("<5sBIII", b"SUPLA", 21, 1, call, len(payload)) + payload + b"SUPLA")


class Peer:
    """A deterministic local SRPC peer, no connection to real gates."""

    def __init__(self):
        self.allow_registration = True
        self.passwords = {42: token_hex(12), 43: token_hex(12)}
        self.registrations = asyncio.Queue()
        self.actions = asyncio.Queue()
        self.known_guids = set()
        self.writers = set()
        self.current = None
        self.result_code = 3

    async def serve(self, reader, writer):
        self.writers.add(writer)
        try:
            call, payload = await _read(reader)
            assert call == 85 and len(payload) == 340
            access_id, password, guid, client_name, _, host = unpack("<i33s16s201s21s65s", payload)
            assert password.rstrip(b"\0").decode() == self.passwords[access_id]
            assert client_name.startswith(b"Home Assistant") and host.rstrip(b"\0") == b"127.0.0.1"
            allowed = self.allow_registration or guid in self.known_guids
            self.registrations.put_nowait((guid, allowed))
            _send(writer, 96, pack("<iihhhhiBBBI", 3 if allowed else 17, 7, 1, 7, 0, 0, 0, 40, 29, 1, 0))
            await writer.drain()
            if not allowed:
                return
            self.known_guids.add(guid)
            self.current = writer
            definitions = [
                _channel(41, 20, "Estate Gate", bytes(8), related_type=1),
                _channel(42, 60, "Main Contact", bytes([1]) + bytes(7)),
                _channel(43, 110, "Shutter", bytes([65]) + bytes(7)),
                _channel(44, 140, "Hall Light", bytes(8)),
                _channel(45, 130, "Pump", bytes([1]) + bytes(7)),
                _channel(46, 45, "Weather", pack("<ii", 20500, 64000)),
                _channel(47, 130, "Not Selected", bytes(8)),
            ]
            initial = iter([
                (362, pack("<ii", len(definitions), 0) + b"".join(definitions)),
                # Primary and partial share the gate's subvalue availability flag.
                (395, pack("<iiBiihBiih", 2, 0, 2, 42, 41, 1, 1, 48, 41, 2)),
            ])
            _send(writer, 140, b"ignored location catalog")
            while True:
                call, payload = await _read(reader)
                if call == 180:
                    if (packet := next(initial, None)) is not None:
                        _send(writer, *packet)
                elif call == 1000:
                    action, channel_id, subject, size = unpack("<iiBH", payload[:11])
                    assert subject == 1 and len(payload[11:]) == size
                    self.actions.put_nowait((action, channel_id, payload[11:]))
                    _send(writer, 1020, pack("<Biii", self.result_code, action, channel_id, subject))
                elif call == 40:
                    _send(writer, 50, payload)
                else:
                    pytest.fail(f"Unexpected SRPC call {call}")
                await writer.drain()
        except (EOFError, ConnectionError):
            pass
        finally:
            self.writers.discard(writer)
            writer.close()
            await writer.wait_closed()

    async def push(self, channel_id, raw, **kwargs):
        assert self.current is not None
        _send(self.current, 171, _value(channel_id, raw, **kwargs))
        await self.current.drain()


@pytest.fixture
async def peer(tmp_path, monkeypatch, socket_enabled):
    host = "127.0.0.1"
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, host)])
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject).issuer_name(subject).public_key(key.public_key())
        .serial_number(1).not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ip_address(host))]), critical=False)
        .sign(key, hashes.SHA256())
    )
    cert_path = tmp_path / "cert.pem"
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path = tmp_path / "key.pem"
    key_path.write_bytes(key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ))
    monkeypatch.setenv("SSL_CERT_FILE", str(cert_path))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert_path, key_path)
    server = Peer()
    async with await asyncio.start_server(server.serve, host, ssl=context) as listener:
        port = listener.sockets[0].getsockname()[1]
        yield server, {"host": host, "port": port, "access_id": 42, "password": server.passwords[42]}
        writers = tuple(server.writers)
        for writer in writers:
            writer.close()
        await asyncio.gather(*(writer.wait_closed() for writer in writers), return_exceptions=True)


async def _wait_state(hass, entity_id, expected):
    if (state := hass.states.get(entity_id)) is not None and state.state == expected:
        return state
    result = asyncio.get_running_loop().create_future()

    @callback
    def changed(event):
        if (state := event.data["new_state"]) and state.state == expected and not result.done():
            result.set_result(state)

    unsubscribe = async_track_state_change_event(hass, entity_id, changed)
    try:
        return await asyncio.wait_for(result, 2)
    finally:
        unsubscribe()


async def _call(hass, entity, service, **data):
    await hass.services.async_call(entity.split(".")[0], service, {"entity_id": entity, **data}, blocking=True)


async def test_pairing_and_options_keep_identity_when_registration_closes(hass, peer):
    server, settings = peer
    server.allow_registration = False
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    saved = await hass.config_entries.flow.async_configure(flow["flow_id"], settings)
    entry = saved["result"]
    guid, allowed = await asyncio.wait_for(server.registrations.get(), 2)
    assert not allowed
    assert not hass.states.async_entity_ids("cover")

    server.allow_registration = True
    assert await asyncio.wait_for(server.registrations.get(), 4) == (guid, True)
    # The catalog and relation packets are pushed asynchronously after registration.
    catalog = asyncio.Event()
    unsubscribe = entry.runtime_data.listen(catalog.set)
    try:
        if not entry.runtime_data.channels:
            await asyncio.wait_for(catalog.wait(), 2)
    finally:
        unsubscribe()
    options = await hass.config_entries.options.async_init(entry.entry_id)
    server.allow_registration = False
    await hass.config_entries.options.async_configure(options["flow_id"], {"channels": ["41"]})
    assert await asyncio.wait_for(server.registrations.get(), 2) == (guid, True)
    await _wait_state(hass, "cover.estate_gate", "closed")
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert await asyncio.wait_for(server.registrations.get(), 2) == (guid, True)
    await _wait_state(hass, "cover.estate_gate", "closed")
    assert not hass.states.async_entity_ids("switch")


async def test_real_states_commands_and_disconnect(hass, peer):
    server, settings = peer
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={**settings, "guid": uuid4().hex},
        options={"channels": ["41", "42", "43", "44", "45", "46"]},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    cover = "cover.estate_gate"
    await _wait_state(hass, cover, "closed")
    assert (await _wait_state(hass, "cover.shutter", "open")).attributes["current_position"] == 35
    await _wait_state(hass, "light.hall_light", "off")
    await _wait_state(hass, "switch.pump", "on")
    await _wait_state(hass, "sensor.weather_temperature", "20.5")
    await _wait_state(hass, "sensor.weather_humidity", "64.0")
    assert len(hass.states.async_entity_ids("binary_sensor")) == 1
    assert hass.states.get("switch.not_selected") is None

    await _call(hass, cover, "open_cover")
    assert server.actions.get_nowait() == (10, 41, b"")
    assert hass.states.get(cover).state == "closed"
    await server.push(42, bytes(8))
    await _wait_state(hass, cover, "open")
    await _call(hass, cover, "close_cover")
    assert server.actions.get_nowait() == (20, 41, b"")

    await server.push(42, bytes(8), online=0)
    await _wait_state(hass, cover, "unknown")
    with pytest.raises(HomeAssistantError, match="primary gate contact"):
        await _call(hass, cover, "close_cover")
    assert server.actions.empty()
    await _call(hass, "cover.shutter", "set_cover_position", position=75)
    assert server.actions.get_nowait() == (50, 43, pack("<BBb13x", 75, 0, -1))
    await _call(hass, "light.hall_light", "turn_on")
    assert server.actions.get_nowait() == (60, 44, b"")
    assert hass.states.get("light.hall_light").state == "off"
    await server.push(44, bytes([1]))
    await _wait_state(hass, "light.hall_light", "on")
    server.result_code = 2
    with pytest.raises(HomeAssistantError, match="rejected the command"):
        await _call(hass, "switch.pump", "turn_off")
    assert server.actions.get_nowait() == (70, 45, b"")
    assert hass.states.get("switch.pump").state == "on"

    server.current.close()
    await _wait_state(hass, cover, "unavailable")
    await _wait_state(hass, "light.hall_light", "unavailable")
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_two_access_ids_on_one_server_and_duplicate_rejection(hass, peer):
    server, settings = peer

    async def add(data):
        flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        return await hass.config_entries.flow.async_configure(flow["flow_id"], data)

    first = (await add(settings))["result"]
    first_guid, first_allowed = await asyncio.wait_for(server.registrations.get(), 2)
    second = (await add({
        **settings, "access_id": 43, "password": server.passwords[43], "name": " Building B ",
    }))["result"]
    second_guid, second_allowed = await asyncio.wait_for(server.registrations.get(), 2)
    assert first_allowed and second_allowed
    assert first_guid != second_guid
    assert len(server.writers) == 2
    assert first.title == f"SUPLA ({settings['host']})"
    assert second.title == "Building B"
    assert await hass.config_entries.async_reload(second.entry_id)
    assert await asyncio.wait_for(server.registrations.get(), 2) == (second_guid, True)
    assert hass.config_entries.async_get_entry(second.entry_id).title == "Building B"
    duplicate = await add(settings)
    assert duplicate["reason"] == "already_configured"
    assert await hass.config_entries.async_unload(first.entry_id)
    assert await hass.config_entries.async_unload(second.entry_id)

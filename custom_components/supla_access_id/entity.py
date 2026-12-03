"""Common device identity and subscription for SUPLA entities."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import SuplaConfigEntry
from .client import SuplaError
from .const import CONF_CHANNELS, DOMAIN
from .protocol import Action, Channel, Function


def add_selected_channels(
    entry: SuplaConfigEntry,
    async_add_entities: AddEntitiesCallback,
    functions: Iterable[Function],
    create: Callable[[SuplaConfigEntry, Channel], Iterable[SuplaEntity]],
) -> None:
    """Add only explicitly selected channels, including after delayed pairing."""
    selected = {int(value) for value in entry.options.get(CONF_CHANNELS, ())}
    if not selected:
        return
    client = entry.runtime_data
    added: set[tuple[int, Function]] = set()

    @callback
    def discover() -> None:
        entities: list[SuplaEntity] = []
        for channel_id in selected:
            if (channel := client.channels.get(channel_id)) is None or channel.function not in functions:
                continue
            key = (channel.id, channel.function)
            if key not in added:
                added.add(key)
                entities.extend(create(entry, channel))
        if entities:
            async_add_entities(entities)

    entry.async_on_unload(client.listen(discover))
    discover()


class SuplaEntity(Entity):
    """Track one SRPC channel without polling or optimistic updates."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, entry: SuplaConfigEntry, channel: Channel, suffix: str = "") -> None:
        self.client = entry.runtime_data
        self.channel_id = channel.id
        self.function = channel.function
        channel_key = f"{entry.entry_id}:{channel.id}"
        self._attr_unique_id = f"{channel_key}:{channel.function.value}{suffix}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, channel_key)},
            name=channel.caption or f"SUPLA {channel.function.name.replace('_', ' ').title()} {channel.id}",
        )

    @property
    def channel(self) -> Channel | None:
        """Read the current observation, including after reconnects."""
        return self.client.channel(self.channel_id, self.function)

    @property
    def available(self) -> bool:
        """Do not expose cached online state after disconnect."""
        channel = self.channel
        return channel is not None and channel.value.online

    async def async_added_to_hass(self) -> None:
        """Register a push listener for the lifetime of the entity."""
        await super().async_added_to_hass()
        self.async_on_remove(self.client.listen(self.async_write_ha_state))

    async def command(self, action: Action, params: bytes = b"") -> None:
        """Surface rejected commands to Home Assistant callers."""
        try:
            await self.client.execute(self.channel_id, self.function, action, params)
        except SuplaError as err:
            raise HomeAssistantError(str(err)) from err

"""SUPLA opening contact channels."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import SuplaConfigEntry
from .entity import SuplaEntity, add_selected_channels
from .protocol import Channel, Function

_CONTACTS = {
    Function.GATEWAY_CONTACT: BinarySensorDeviceClass.OPENING,
    Function.GATE_CONTACT: BinarySensorDeviceClass.OPENING,
    Function.GARAGE_CONTACT: BinarySensorDeviceClass.GARAGE_DOOR,
    Function.DOOR_CONTACT: BinarySensorDeviceClass.DOOR,
    Function.SHUTTER_CONTACT: BinarySensorDeviceClass.OPENING,
    Function.ROOF_WINDOW_CONTACT: BinarySensorDeviceClass.WINDOW,
    Function.WINDOW_CONTACT: BinarySensorDeviceClass.WINDOW,
}


async def async_setup_entry(
    hass: HomeAssistant, entry: SuplaConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the selected contacts."""
    add_selected_channels(entry, async_add_entities, _CONTACTS, lambda e, channel: (SuplaContact(e, channel),))


class SuplaContact(SuplaEntity, BinarySensorEntity):
    """SUPLA reports high for a closed contact; HA reports on for opening."""

    def __init__(self, entry: SuplaConfigEntry, channel: Channel) -> None:
        super().__init__(entry, channel)
        self._attr_device_class = _CONTACTS[self.function]

    @property
    def is_on(self) -> bool | None:
        return not channel.value.raw[0] if (channel := self.channel) and channel.value.online else None

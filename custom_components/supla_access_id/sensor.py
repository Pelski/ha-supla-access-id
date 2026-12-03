"""SUPLA environmental measurements."""

from __future__ import annotations

from collections.abc import Iterator
from math import isfinite
from struct import unpack_from

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import SuplaConfigEntry
from .entity import SuplaEntity, add_selected_channels
from .protocol import Channel, Function

_TEMPERATURE = frozenset({Function.TEMPERATURE, Function.TEMPERATURE_HUMIDITY})
_HUMIDITY = frozenset({Function.HUMIDITY, Function.TEMPERATURE_HUMIDITY})
# Older standalone temperature channel types carry a double instead of milli-units.
_DOUBLE_THERMOMETER_TYPES = frozenset({3000, 3034})


async def async_setup_entry(
    hass: HomeAssistant, entry: SuplaConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the selected thermometers and hygrometers."""
    add_selected_channels(entry, async_add_entities, _TEMPERATURE | _HUMIDITY, _create)


def _create(entry: SuplaConfigEntry, channel: Channel) -> Iterator[SuplaMeasurement]:
    if channel.function in _TEMPERATURE:
        yield SuplaMeasurement(entry, channel, humidity=False)
    if channel.function in _HUMIDITY:
        yield SuplaMeasurement(entry, channel, humidity=True)


class SuplaMeasurement(SuplaEntity, SensorEntity):
    """One measurement; combined channels expose both under the same device."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry: SuplaConfigEntry, channel: Channel, *, humidity: bool) -> None:
        self.humidity = humidity
        super().__init__(entry, channel, ":humidity" if humidity else ":temperature")
        if humidity:
            self._attr_device_class = SensorDeviceClass.HUMIDITY
            self._attr_native_unit_of_measurement = PERCENTAGE
        else:
            self._attr_device_class = SensorDeviceClass.TEMPERATURE
            self._attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS

    @property
    def native_value(self) -> float | None:
        if not (channel := self.channel) or not channel.value.online:
            return None
        raw = channel.value.raw
        if self.humidity:
            value = unpack_from("<i", raw, 4)[0] / 1000
            return value if 0 <= value <= 100 else None
        if channel.function == Function.TEMPERATURE and channel.device_type in _DOUBLE_THERMOMETER_TYPES:
            value = unpack_from("<d", raw)[0]
        else:
            value = unpack_from("<i", raw)[0] / 1000
        return value if isfinite(value) and value > -273 else None

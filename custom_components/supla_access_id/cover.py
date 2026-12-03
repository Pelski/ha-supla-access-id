"""SUPLA gates, garage doors, shutters and roof windows."""

from __future__ import annotations

from struct import pack
from typing import Any

from homeassistant.components.cover import ATTR_POSITION, CoverDeviceClass, CoverEntity, CoverEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import SuplaConfigEntry
from .client import GATES
from .entity import SuplaEntity, add_selected_channels
from .protocol import Action, Channel, Function

_COVERS = {
    Function.GATE: CoverDeviceClass.GATE,
    Function.GARAGE_DOOR: CoverDeviceClass.GARAGE,
    Function.SHUTTER: CoverDeviceClass.SHUTTER,
    Function.ROOF_WINDOW: CoverDeviceClass.WINDOW,
}


async def async_setup_entry(
    hass: HomeAssistant, entry: SuplaConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the selected covers."""
    add_selected_channels(entry, async_add_entities, _COVERS, lambda e, channel: (SuplaCover(e, channel),))


class SuplaCover(SuplaEntity, CoverEntity):
    """Do not claim a position for gates with only a closed-end contact."""

    _attr_name = None

    def __init__(self, entry: SuplaConfigEntry, channel: Channel) -> None:
        super().__init__(entry, channel)
        self._attr_device_class = _COVERS[self.function]
        self._attr_supported_features = CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE
        if self.function not in GATES:
            self._attr_supported_features |= CoverEntityFeature.STOP | CoverEntityFeature.SET_POSITION

    @property
    def current_cover_position(self) -> int | None:
        """Convert SUPLA percentage closed to Home Assistant percentage open."""
        if self.function not in GATES and (channel := self.channel) and channel.value.online:
            closed = channel.value.raw[0]
            if closed <= 100:
                return 100 - closed
        return None

    @property
    def is_closed(self) -> bool | None:
        """Report observed state; missing contact or calibration is unknown."""
        if self.function in GATES:
            return self.client.gate_closed(channel) if (channel := self.channel) else None
        position = self.current_cover_position
        return None if position is None else position == 0

    async def async_open_cover(self, **kwargs: Any) -> None:
        await self.command(Action.OPEN if self.function in GATES else Action.REVEAL)

    async def async_close_cover(self, **kwargs: Any) -> None:
        await self.command(Action.CLOSE if self.function in GATES else Action.SHUT)

    async def async_stop_cover(self, **kwargs: Any) -> None:
        if self.function not in GATES:
            await self.command(Action.STOP)

    async def async_set_cover_position(self, **kwargs: Any) -> None:
        if self.function not in GATES:
            # TAction_ShadingSystem_Parameters: absolute reveal percentage, no tilt.
            await self.command(Action.REVEAL_PARTIALLY, pack("<BBb13x", kwargs[ATTR_POSITION], 0, -1))

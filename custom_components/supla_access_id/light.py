"""SUPLA on/off light channels."""

from __future__ import annotations

from typing import Any

from homeassistant.components.light import ColorMode, LightEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import SuplaConfigEntry
from .entity import SuplaEntity, add_selected_channels
from .protocol import Action, Function


async def async_setup_entry(
    hass: HomeAssistant, entry: SuplaConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the selected light channels."""
    add_selected_channels(entry, async_add_entities, (Function.LIGHT,), lambda e, channel: (SuplaLight(e, channel),))


class SuplaLight(SuplaEntity, LightEntity):
    """A light relay, with no assumed brightness support."""

    _attr_color_mode = ColorMode.ONOFF
    _attr_supported_color_modes = {ColorMode.ONOFF}

    @property
    def is_on(self) -> bool | None:
        return bool(channel.value.raw[0]) if (channel := self.channel) and channel.value.online else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.command(Action.TURN_ON)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.command(Action.TURN_OFF)

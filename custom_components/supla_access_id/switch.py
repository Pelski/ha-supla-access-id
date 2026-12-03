"""SUPLA power switches and staircase-timer relays."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import SuplaConfigEntry
from .entity import SuplaEntity, add_selected_channels
from .protocol import Action, Function


async def async_setup_entry(
    hass: HomeAssistant, entry: SuplaConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the selected relay switches."""
    add_selected_channels(
        entry, async_add_entities, (Function.POWER_SWITCH, Function.STAIRCASE_TIMER),
        lambda e, channel: (SuplaSwitch(e, channel),),
    )


class SuplaSwitch(SuplaEntity, SwitchEntity):
    """A relay exposes its observed state and explicit on/off actions."""

    @property
    def is_on(self) -> bool | None:
        return bool(channel.value.raw[0]) if (channel := self.channel) and channel.value.online else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.command(Action.TURN_ON)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.command(Action.TURN_OFF)

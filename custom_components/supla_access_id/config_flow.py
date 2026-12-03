"""Configure a shared SUPLA Access ID and select its published channels."""

from __future__ import annotations

import re
from typing import Any
from uuid import uuid4

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlowWithReload
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PASSWORD, CONF_PORT
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    SelectSelector,
    SelectSelectorConfig,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from . import SuplaConfigEntry
from .const import CONF_ACCESS_ID, CONF_CHANNELS, CONF_GUID, DEFAULT_PORT, DOMAIN

_PASSWORD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
_PASSWORD_SCHEMA = vol.Schema({vol.Required(CONF_PASSWORD): _PASSWORD})
_SETTINGS = vol.Schema(
    {
        vol.Optional(CONF_NAME): str,
        vol.Required(CONF_HOST): str,
        vol.Required(CONF_PORT, default=DEFAULT_PORT): vol.All(vol.Coerce(int), vol.Range(min=1, max=65535)),
        vol.Required(CONF_ACCESS_ID): vol.All(vol.Coerce(int), vol.Range(min=1, max=2**31 - 1)),
        vol.Required(CONF_PASSWORD): _PASSWORD,
    }
)


def _valid_password(password: str) -> bool:
    return 0 < len(password.encode()) <= 32 and "\0" not in password


class SuplaAccessIDFlow(ConfigFlow, domain=DOMAIN):
    """Persist the client identity before attempting registration."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Validate settings locally; pairing happens on the saved config entry."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                host = user_input[CONF_HOST].strip().rstrip(".").encode("idna").decode().lower()
            except UnicodeError:
                host = ""
            if not re.fullmatch(r"[a-z0-9](?:[a-z0-9.-]{0,62}[a-z0-9])?", host):
                errors[CONF_HOST] = "invalid_host"
            if not _valid_password(user_input[CONF_PASSWORD]):
                errors[CONF_PASSWORD] = "invalid_password"
            if not errors:
                access_id = user_input[CONF_ACCESS_ID]
                await self.async_set_unique_id(f"{host}:{user_input[CONF_PORT]}:{access_id}")
                self._abort_if_unique_id_configured()
                name = user_input.get(CONF_NAME, "").strip()
                return self.async_create_entry(
                    title=name or f"SUPLA ({host})",
                    data={
                        CONF_HOST: host,
                        CONF_PORT: user_input[CONF_PORT],
                        CONF_ACCESS_ID: access_id,
                        CONF_PASSWORD: user_input[CONF_PASSWORD],
                        CONF_GUID: uuid4().hex,
                    },
                )
        hints = {key: value for key, value in (user_input or {}).items() if key != CONF_PASSWORD}
        return self.async_show_form(
            step_id="user", data_schema=self.add_suggested_values_to_schema(_SETTINGS, hints), errors=errors
        )

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> ConfigFlowResult:
        """Start a password update after the server rejects the credentials."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Change the password without re-pairing the client."""
        return self._password_step("reauth_confirm", self._get_reauth_entry(), user_input)

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Allow a proactive password change."""
        return self._password_step("reconfigure", self._get_reconfigure_entry(), user_input)

    def _password_step(self, step: str, entry: SuplaConfigEntry, user_input: dict[str, Any] | None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            if _valid_password(user_input[CONF_PASSWORD]):
                return self.async_update_reload_and_abort(entry, data_updates=user_input)
            errors[CONF_PASSWORD] = "invalid_password"
        return self.async_show_form(step_id=step, data_schema=_PASSWORD_SCHEMA, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: SuplaConfigEntry) -> SuplaChannelOptions:
        """Offer discovery without automatically exposing controls."""
        return SuplaChannelOptions()


class SuplaChannelOptions(OptionsFlowWithReload):
    """Choose which channels to expose as HA entities."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Save the selected channel IDs from the latest authenticated catalog."""
        entry = self.config_entry
        client = getattr(entry, "runtime_data", None)
        selected = set(entry.options.get(CONF_CHANNELS, ()))
        channels = client.channels if client is not None else {}
        if not channels and not selected:
            return self.async_abort(reason="no_channels")
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        choices = []
        for channel_id in sorted(channels.keys() | {int(value) for value in selected}):
            channel = channels.get(channel_id)
            label = (channel.caption or channel.function.name.replace("_", " ").title()) if channel else "SUPLA"
            choices.append({"value": str(channel_id), "label": f"{label} (#{channel_id})"})
        schema = vol.Schema(
            {
                vol.Required(CONF_CHANNELS, default=list(sorted(selected))): SelectSelector(
                    SelectSelectorConfig(options=choices, multiple=True)
                )
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)

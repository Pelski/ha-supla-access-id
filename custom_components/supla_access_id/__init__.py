"""Native Home Assistant integration for shared SUPLA Access IDs."""

from __future__ import annotations

import ssl

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, Platform
from homeassistant.core import HomeAssistant

from .client import Connection, SuplaClient
from .const import CONF_ACCESS_ID, CONF_GUID

PLATFORMS = (Platform.BINARY_SENSOR, Platform.COVER, Platform.LIGHT, Platform.SENSOR, Platform.SWITCH)
type SuplaConfigEntry = ConfigEntry[SuplaClient]


async def async_setup_entry(hass: HomeAssistant, entry: SuplaConfigEntry) -> bool:
    """Load platforms without blocking startup on the SUPLA pairing window."""
    config = entry.data
    tls = await hass.async_add_executor_job(ssl.create_default_context)
    client = SuplaClient(
        Connection(
            config[CONF_HOST], config[CONF_PORT], config[CONF_ACCESS_ID],
            config[CONF_PASSWORD], bytes.fromhex(config[CONF_GUID]),
        ),
        tls,
    )
    entry.runtime_data = client
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_create_background_task(
        hass, client.run(lambda: entry.async_start_reauth(hass)), "SUPLA Access ID session"
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SuplaConfigEntry) -> bool:
    """Remove entities; HA then cancels the entry-owned connection task."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

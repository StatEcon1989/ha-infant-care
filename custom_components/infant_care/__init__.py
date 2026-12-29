from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_LANGUAGE
from homeassistant.core import HomeAssistant

from .const import DEFAULT_LANGUAGE, DOMAIN, PLATFORMS
from .services import async_register_services, async_unregister_services
from .store import InfantCareData, InfantCareStore
from .websocket import async_register_websocket_commands


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    async_register_websocket_commands(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    store = InfantCareStore(hass)
    initial = InfantCareData(
        language=entry.options.get(
            CONF_LANGUAGE,
            entry.data.get(CONF_LANGUAGE, DEFAULT_LANGUAGE),
        )
    )
    await store.async_load(initial)

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = store
    async_register_services(hass)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False

    async_unregister_services(hass)
    domain_data = hass.data.get(DOMAIN, {})
    domain_data.pop(entry.entry_id, None)
    if not domain_data:
        hass.data.pop(DOMAIN, None)
    return True


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)

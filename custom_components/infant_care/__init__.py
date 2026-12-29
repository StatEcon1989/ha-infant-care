from __future__ import annotations

from pathlib import Path
from typing import Any

from homeassistant import loader
from homeassistant.components.frontend import (
    add_extra_js_url,
    remove_extra_js_url,
)
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_LANGUAGE
from homeassistant.core import HomeAssistant

from .const import CARD_URL_PATH, DEFAULT_LANGUAGE, DOMAIN, PLATFORMS
from .services import async_register_services, async_unregister_services
from .store import InfantCareData, InfantCareStore
from .websocket import async_register_websocket_commands

CARD_DIR = Path(__file__).parent / "www" / "infant-care-card"


async def _async_card_script_url(hass: HomeAssistant) -> str:
    integration = await loader.async_get_integration(hass, DOMAIN)
    return f"{CARD_URL_PATH}/infant-care-card.js?v={integration.version}"


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(
                url_path=CARD_URL_PATH,
                path=str(CARD_DIR),
                cache_headers=False,
            )
        ]
    )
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
    add_extra_js_url(hass, await _async_card_script_url(hass))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False

    async_unregister_services(hass)
    domain_data = hass.data.get(DOMAIN, {})
    domain_data.pop(entry.entry_id, None)
    if not domain_data:
        hass.data.pop(DOMAIN, None)
    remove_extra_js_url(hass, await _async_card_script_url(hass))
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await InfantCareStore(hass).async_remove()


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)

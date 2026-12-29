from __future__ import annotations

from dataclasses import dataclass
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

from .alerts import async_setup_alerts, async_unload_alerts
from .const import CARD_URL_PATH, DEFAULT_LANGUAGE, DOMAIN, PLATFORMS
from .services import async_register_services, async_unregister_services
from .store import InfantCareData, InfantCareStore
from .timers import async_setup_timers, async_unload_timers
from .websocket import async_register_websocket_commands

CARD_DIR = Path(__file__).parent / "www" / "infant-care-card"
CARD_URL = f"{CARD_URL_PATH}/infant-care-card.js"
CARD_REGISTRATION_KEY = f"{DOMAIN}_card_registration"


@dataclass(slots=True)
class CardRegistration:
    resource_id: str | None = None
    extra_url: str | None = None


async def _async_card_script_url(hass: HomeAssistant) -> str:
    integration = await loader.async_get_integration(hass, DOMAIN)
    return f"{CARD_URL}?v={integration.version}"


def _card_resource_collection(hass: HomeAssistant) -> Any | None:
    lovelace_data = hass.data.get("lovelace")
    if isinstance(lovelace_data, dict):
        return lovelace_data.get("resources")
    return getattr(lovelace_data, "resources", None)


async def _async_register_card(hass: HomeAssistant) -> None:
    url = await _async_card_script_url(hass)
    resources = _card_resource_collection(hass)
    if not callable(getattr(resources, "async_create_item", None)):
        add_extra_js_url(hass, url)
        hass.data[CARD_REGISTRATION_KEY] = CardRegistration(extra_url=url)
        return

    await resources.async_get_info()
    existing = next(
        (
            item
            for item in resources.async_items() or []
            if str(item.get("url", "")).partition("?")[0] == CARD_URL
        ),
        None,
    )
    if existing is None:
        item = await resources.async_create_item(
            {"url": url, "res_type": "module"}
        )
        resource_id = str(item["id"])
    else:
        resource_id = str(existing["id"])
        if existing.get("url") != url or existing.get("type") != "module":
            await resources.async_update_item(
                resource_id,
                {"url": url, "res_type": "module"},
            )

    hass.data[CARD_REGISTRATION_KEY] = CardRegistration(
        resource_id=resource_id
    )


async def _async_unregister_card(hass: HomeAssistant) -> None:
    registration = hass.data.get(CARD_REGISTRATION_KEY)
    if registration is None:
        return

    if registration.resource_id is not None:
        resources = _card_resource_collection(hass)
        if callable(getattr(resources, "async_delete_item", None)) and any(
            str(item.get("id")) == registration.resource_id
            for item in resources.async_items() or []
        ):
            await resources.async_delete_item(registration.resource_id)

    if registration.extra_url is not None:
        remove_extra_js_url(hass, registration.extra_url)

    hass.data.pop(CARD_REGISTRATION_KEY, None)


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
    await async_setup_alerts(hass, store)
    async_register_services(hass)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    async_setup_timers(hass, store)
    await _async_register_card(hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False

    async_unregister_services(hass)
    await async_unload_timers(hass)
    await async_unload_alerts(hass)
    await _async_unregister_card(hass)
    domain_data = hass.data.get(DOMAIN, {})
    domain_data.pop(entry.entry_id, None)
    if not domain_data:
        hass.data.pop(DOMAIN, None)
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await InfantCareStore(hass).async_remove()


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)

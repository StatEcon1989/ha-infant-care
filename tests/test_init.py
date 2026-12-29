from custom_components.infant_care import (
    async_setup_entry,
    async_unload_entry,
)
from custom_components.infant_care.const import (
    CARD_URL_PATH,
    DOMAIN,
    STORAGE_KEY,
    STORAGE_VERSION,
)
from custom_components.infant_care.services import ServiceDefinition
from custom_components.infant_care.store import InfantCareStore
import custom_components.infant_care.services as services


async def test_setup_registers_services_and_unload_removes_them(
    hass, config_entry, monkeypatch
) -> None:
    async def handler(call) -> None:
        return None

    monkeypatch.setattr(
        services,
        "SERVICE_DEFINITIONS",
        (ServiceDefinition(name="test_service", handler=handler),),
    )

    assert await async_setup_entry(hass, config_entry) is True
    assert hass.services.has_service(DOMAIN, "test_service")
    assert isinstance(
        hass.data[DOMAIN][config_entry.entry_id],
        InfantCareStore,
    )
    assert (STORAGE_KEY, STORAGE_VERSION) in hass.storage_data
    assert hass.config_entries.forwarded == [
        (config_entry.entry_id, ("sensor",))
    ]
    assert hass.data["frontend_extra_module_url"] == {
        f"{CARD_URL_PATH}/infant-care-card.js?v=1.2.3"
    }

    for listener in config_entry.update_listeners:
        await listener(hass, config_entry)
    assert hass.config_entries.reloaded == [config_entry.entry_id]

    assert await async_unload_entry(hass, config_entry) is True
    assert not hass.services.has_service(DOMAIN, "test_service")
    assert hass.config_entries.unloaded == [
        (config_entry.entry_id, ("sensor",))
    ]
    assert DOMAIN not in hass.data
    assert not hass.data["frontend_extra_module_url"]

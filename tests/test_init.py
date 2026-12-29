from datetime import date, datetime, timezone

from custom_components.infant_care import (
    async_remove_entry,
    async_setup_entry,
    async_unload_entry,
)
from custom_components.infant_care.const import (
    CARD_URL_PATH,
    DOMAIN,
    EVENT_TYPE_DIAPER,
    STORAGE_KEY,
    STORAGE_VERSION,
)
from custom_components.infant_care.services import ServiceDefinition
from custom_components.infant_care.store import (
    CareEvent,
    ChildProfile,
    InfantCareStore,
)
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


async def test_unload_preserves_data_and_remove_entry_deletes_it(
    hass, config_entry
) -> None:
    await async_setup_entry(hass, config_entry)
    store = hass.data[DOMAIN][config_entry.entry_id]
    await store.async_add_child(
        ChildProfile(
            id="child-1",
            name="Ada",
            date_of_birth=date(2025, 1, 2),
        )
    )
    await store.async_add_event(
        CareEvent(
            id="event-1",
            child_id="child-1",
            event_type=EVENT_TYPE_DIAPER,
            timestamp=datetime(2025, 1, 2, 10, 0, tzinfo=timezone.utc),
            caregiver="Alex",
            fields={"state": "wet"},
        )
    )

    assert await async_unload_entry(hass, config_entry) is True
    stored = hass.storage_data[(STORAGE_KEY, STORAGE_VERSION)]
    assert len(stored["children"]) == 1
    assert len(stored["events"]) == 1

    await async_remove_entry(hass, config_entry)

    assert not any(
        key == STORAGE_KEY for key, _version in hass.storage_data
    )

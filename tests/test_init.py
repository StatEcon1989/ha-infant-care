from datetime import date, datetime, timezone
from types import SimpleNamespace

from custom_components.infant_care import (
    CARD_REGISTRATION_KEY,
    CARD_URL,
    async_remove_entry,
    async_setup_entry,
    async_unload_entry,
)
from custom_components.infant_care.const import (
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
        (config_entry.entry_id, ("sensor", "binary_sensor"))
    ]
    resources = hass.data["lovelace"].resources
    assert resources.load_calls == 1
    assert resources.items == [
        {
            "id": "resource-1",
            "url": f"{CARD_URL}?v=1.2.3",
            "type": "module",
        }
    ]
    assert hass.data[CARD_REGISTRATION_KEY].resource_id == "resource-1"
    assert not hass.data["frontend_extra_module_url"]

    for listener in config_entry.update_listeners:
        await listener(hass, config_entry)
    assert hass.config_entries.reloaded == [config_entry.entry_id]

    assert await async_unload_entry(hass, config_entry) is True
    assert not hass.services.has_service(DOMAIN, "test_service")
    assert hass.config_entries.unloaded == [
        (config_entry.entry_id, ("sensor", "binary_sensor"))
    ]
    assert DOMAIN not in hass.data
    assert not hass.data["frontend_extra_module_url"]
    assert resources.items == []
    assert CARD_REGISTRATION_KEY not in hass.data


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


async def test_existing_card_resource_is_adopted_and_updated(
    hass, config_entry
) -> None:
    resources = hass.data["lovelace"].resources
    resources.items.append(
        {"id": "manual", "url": CARD_URL, "type": "module"}
    )

    await async_setup_entry(hass, config_entry)

    assert len(resources.items) == 1
    assert resources.items[0] == {
        "id": "manual",
        "url": f"{CARD_URL}?v=1.2.3",
        "type": "module",
    }
    assert resources.create_calls == []
    assert resources.update_calls == [
        (
            "manual",
            {"url": f"{CARD_URL}?v=1.2.3", "res_type": "module"},
        )
    ]
    assert hass.data[CARD_REGISTRATION_KEY].resource_id == "manual"

    await async_unload_entry(hass, config_entry)

    assert resources.delete_calls == ["manual"]
    assert resources.items == []


async def test_yaml_resources_use_frontend_fallback(hass, config_entry) -> None:
    hass.data["lovelace"] = {"resources": SimpleNamespace()}

    await async_setup_entry(hass, config_entry)

    url = f"{CARD_URL}?v=1.2.3"
    assert hass.data["frontend_extra_module_url"] == {url}
    registration = hass.data[CARD_REGISTRATION_KEY]
    assert registration.resource_id is None
    assert registration.extra_url == url

    await async_unload_entry(hass, config_entry)

    assert not hass.data["frontend_extra_module_url"]
    assert CARD_REGISTRATION_KEY not in hass.data


async def test_dict_lovelace_data_uses_storage_collection(
    hass, config_entry
) -> None:
    resources = hass.data["lovelace"].resources
    hass.data["lovelace"] = {"resources": resources}

    await async_setup_entry(hass, config_entry)

    assert resources.items == [
        {
            "id": "resource-1",
            "url": f"{CARD_URL}?v=1.2.3",
            "type": "module",
        }
    ]

    await async_unload_entry(hass, config_entry)

    assert resources.items == []

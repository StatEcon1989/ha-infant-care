from datetime import date, datetime, timezone

import pytest

from homeassistant.exceptions import HomeAssistantError

from custom_components.infant_care import (
    async_setup_entry,
    async_unload_entry,
)
from custom_components.infant_care.const import (
    CONF_CAREGIVER,
    CONF_CHILD_ID,
    CONF_COMMENT,
    CONF_EVENT_ID,
    CONF_EVENT_TYPE,
    CONF_FIELDS,
    CONF_TIMESTAMP,
    DOMAIN,
    EVENT_CARE_EVENT_LOGGED,
    EVENT_TYPE_BREASTFEEDING,
    EVENT_TYPE_BOTTLE,
    EVENT_TYPE_DIAPER,
    EVENT_TYPE_HEIGHT,
    EVENT_TYPE_MEDICATION,
    EVENT_TYPE_SLEEP,
    EVENT_TYPE_SOLIDS,
    EVENT_TYPE_TEMPERATURE,
    EVENT_TYPE_WEIGHT,
    SERVICE_DELETE_EVENT,
    SERVICE_LOG_EVENT,
    SERVICE_UPDATE_EVENT,
)
import custom_components.infant_care.services as services
from custom_components.infant_care.store import ChildProfile, InfantCareStore


async def _setup_store(hass, config_entry) -> InfantCareStore:
    await async_setup_entry(hass, config_entry)
    store = hass.data[DOMAIN][config_entry.entry_id]
    await store.async_add_child(
        ChildProfile(
            id="child-1",
            name="Ada",
            date_of_birth=date(2025, 1, 1),
        )
    )
    return store


async def _log_event(hass, event_type: str, fields: dict, **extra) -> None:
    data = {
        CONF_CHILD_ID: "child-1",
        CONF_EVENT_TYPE: event_type,
        CONF_FIELDS: fields,
        **extra,
    }
    await hass.services.async_call(DOMAIN, SERVICE_LOG_EVENT, data)


@pytest.mark.parametrize(
    ("event_type", "fields"),
    [
        (EVENT_TYPE_DIAPER, {"state": "wet"}),
        (
            EVENT_TYPE_TEMPERATURE,
            {"value": 38.2, "site": "forehead"},
        ),
        (EVENT_TYPE_WEIGHT, {"value": 5.2}),
        (EVENT_TYPE_HEIGHT, {"value": 55.5}),
        (
            EVENT_TYPE_MEDICATION,
            {"name": "Medicine", "dosage": "1 ml"},
        ),
        (
            EVENT_TYPE_BREASTFEEDING,
            {"side": "left", "duration_minutes": 20},
        ),
        (EVENT_TYPE_BOTTLE, {"amount": 120}),
        (EVENT_TYPE_SOLIDS, {"food": "Pear"}),
        (
            EVENT_TYPE_SLEEP,
            {
                "start": "2025-01-02T10:00:00+00:00",
                "end": "2025-01-02T11:30:00+00:00",
            },
        ),
    ],
)
async def test_log_event_supports_every_event_type(
    hass, config_entry, event_type: str, fields: dict
) -> None:
    store = await _setup_store(hass, config_entry)

    await _log_event(hass, event_type, fields)

    events = store.get_events()
    assert len(events) == 1
    assert events[0].event_type == event_type
    assert events[0].caregiver == "system"
    care_events = [
        event
        for event in hass.bus.events
        if event[0] == EVENT_CARE_EVENT_LOGGED
    ]
    assert len(care_events) == 1
    assert care_events[0][1]["id"] == events[0].id
    if event_type == EVENT_TYPE_SLEEP:
        assert events[0].duration_minutes == 90
        assert events[0].to_dict()["duration_minutes"] == 90


async def test_log_event_defaults_to_now_and_ha_user(
    hass, config_entry, monkeypatch
) -> None:
    store = await _setup_store(hass, config_entry)
    now = datetime(2025, 1, 2, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(services.dt_util, "utcnow", lambda: now)
    hass.auth.add_user("user-1", "Alex")

    await hass.services.async_call(
        DOMAIN,
        SERVICE_LOG_EVENT,
        {
            CONF_CHILD_ID: "child-1",
            CONF_EVENT_TYPE: EVENT_TYPE_DIAPER,
            CONF_FIELDS: {"state": "both"},
        },
        user_id="user-1",
    )

    event = store.get_events()[0]
    assert event.timestamp == now
    assert event.caregiver == "Alex"
    assert hass.bus.events[0][1]["timestamp"] == now.isoformat()


async def test_update_and_delete_event(hass, config_entry) -> None:
    store = await _setup_store(hass, config_entry)
    timestamp = datetime(2025, 1, 2, 8, 0, tzinfo=timezone.utc)
    await _log_event(
        hass,
        EVENT_TYPE_DIAPER,
        {"state": "wet"},
        **{CONF_TIMESTAMP: timestamp, CONF_COMMENT: "Initial"},
    )
    event_id = store.get_events()[0].id

    await hass.services.async_call(
        DOMAIN,
        SERVICE_UPDATE_EVENT,
        {
            CONF_EVENT_ID: event_id,
            CONF_EVENT_TYPE: EVENT_TYPE_BOTTLE,
            CONF_FIELDS: {"amount": "125.5"},
            CONF_CAREGIVER: "Sam",
            CONF_COMMENT: None,
        },
    )

    updated = store.get_event(event_id)
    assert updated is not None
    assert updated.event_type == EVENT_TYPE_BOTTLE
    assert updated.fields == {"amount": 125.5}
    assert updated.caregiver == "Sam"
    assert updated.comment is None
    assert updated.timestamp == timestamp

    reloaded = InfantCareStore(hass)
    await reloaded.async_load()
    assert reloaded.get_event(event_id) == updated

    await hass.services.async_call(
        DOMAIN,
        SERVICE_DELETE_EVENT,
        {CONF_EVENT_ID: event_id},
    )
    assert store.get_events() == ()
    care_events = [
        event
        for event in hass.bus.events
        if event[0] == EVENT_CARE_EVENT_LOGGED
    ]
    assert len(care_events) == 1


async def test_service_validation_errors(hass, config_entry) -> None:
    await _setup_store(hass, config_entry)

    with pytest.raises(HomeAssistantError) as unknown_child:
        await hass.services.async_call(
            DOMAIN,
            SERVICE_LOG_EVENT,
            {
                CONF_CHILD_ID: "missing",
                CONF_EVENT_TYPE: EVENT_TYPE_DIAPER,
                CONF_FIELDS: {"state": "wet"},
            },
        )
    assert unknown_child.value.translation_key == "unknown_child"

    with pytest.raises(HomeAssistantError) as invalid_fields:
        await _log_event(hass, EVENT_TYPE_DIAPER, {"state": "unknown"})
    assert invalid_fields.value.translation_key == "invalid_event_fields"

    with pytest.raises(HomeAssistantError) as invalid_sleep:
        await _log_event(
            hass,
            EVENT_TYPE_SLEEP,
            {
                "start": "2025-01-02T12:00:00+00:00",
                "end": "2025-01-02T11:00:00+00:00",
            },
        )
    assert invalid_sleep.value.translation_key == "invalid_sleep_range"

    with pytest.raises(HomeAssistantError) as missing_update:
        await hass.services.async_call(
            DOMAIN,
            SERVICE_UPDATE_EVENT,
            {CONF_EVENT_ID: "missing", CONF_FIELDS: {"state": "wet"}},
        )
    assert missing_update.value.translation_key == "event_not_found"

    with pytest.raises(HomeAssistantError) as missing_delete:
        await hass.services.async_call(
            DOMAIN,
            SERVICE_DELETE_EVENT,
            {CONF_EVENT_ID: "missing"},
        )
    assert missing_delete.value.translation_key == "event_not_found"


async def test_update_sleep_can_clear_end_time(hass, config_entry) -> None:
    store = await _setup_store(hass, config_entry)
    await _log_event(
        hass,
        EVENT_TYPE_SLEEP,
        {
            "start": "2025-01-02T10:00:00+00:00",
            "end": "2025-01-02T11:00:00+00:00",
        },
    )
    event_id = store.get_events()[0].id

    await hass.services.async_call(
        DOMAIN,
        SERVICE_UPDATE_EVENT,
        {
            CONF_EVENT_ID: event_id,
            CONF_FIELDS: {
                "start": "2025-01-02T10:00:00+00:00",
                "end": None,
            },
        },
    )

    updated = store.get_event(event_id)
    assert updated is not None
    assert updated.sleep_end is None
    assert updated.duration_minutes is None


async def test_logging_services_registration_lifecycle(
    hass, config_entry
) -> None:
    await async_setup_entry(hass, config_entry)
    for service in (
        SERVICE_LOG_EVENT,
        SERVICE_UPDATE_EVENT,
        SERVICE_DELETE_EVENT,
    ):
        assert hass.services.has_service(DOMAIN, service)

    await async_unload_entry(hass, config_entry)
    for service in (
        SERVICE_LOG_EVENT,
        SERVICE_UPDATE_EVENT,
        SERVICE_DELETE_EVENT,
    ):
        assert not hass.services.has_service(DOMAIN, service)

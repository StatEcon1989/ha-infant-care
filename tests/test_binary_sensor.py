from datetime import date, datetime, timedelta, timezone

from custom_components.infant_care.const import (
    ALERT_TYPE_DEHYDRATION,
    ALERT_TYPE_FEVER,
    DOMAIN,
    EVENT_TYPE_DIAPER,
    EVENT_TYPE_TEMPERATURE,
)
import custom_components.infant_care.binary_sensor as binary_sensor
from custom_components.infant_care.binary_sensor import async_setup_entry
from custom_components.infant_care.store import (
    CareEvent,
    ChildProfile,
    InfantCareStore,
)

NOW = datetime(2025, 1, 2, 12, 0, tzinfo=timezone.utc)


def _child(child_id: str = "child-1") -> ChildProfile:
    return ChildProfile(
        id=child_id,
        name=child_id,
        date_of_birth=date(2025, 1, 1),
    )


def _event(
    event_id: str,
    event_type: str,
    timestamp: datetime,
    fields: dict,
    child_id: str = "child-1",
) -> CareEvent:
    return CareEvent(
        id=event_id,
        child_id=child_id,
        event_type=event_type,
        timestamp=timestamp,
        caregiver="Test",
        fields=fields,
    )


async def _setup(hass, config_entry, children=()):
    store = InfantCareStore(hass)
    await store.async_load()
    for child in children or (_child(),):
        await store.async_add_child(child)
    hass.data[DOMAIN] = {config_entry.entry_id: store}
    entities = []
    await async_setup_entry(hass, config_entry, entities.extend)
    return store, entities


async def test_alert_binary_sensors_follow_events_and_time(
    hass,
    config_entry,
    monkeypatch,
) -> None:
    clock = {"now": NOW}
    monkeypatch.setattr(
        binary_sensor.dt_util,
        "utcnow",
        lambda: clock["now"],
    )
    store, entities = await _setup(hass, config_entry)
    assert len(entities) == 2
    assert len({entity._attr_unique_id for entity in entities}) == 2
    by_type = {entity._alert_type: entity for entity in entities}
    fever = by_type[ALERT_TYPE_FEVER]
    dehydration = by_type[ALERT_TYPE_DEHYDRATION]
    assert fever.is_on is False
    assert dehydration.is_on is False
    await fever.async_added_to_hass()

    await store.async_add_event(
        _event(
            "hot",
            EVENT_TYPE_TEMPERATURE,
            NOW,
            {"value": 38.0, "site": "forehead"},
        )
    )
    assert fever.is_on is True
    assert fever.state_writes == 1
    assert fever.extra_state_attributes["threshold"] == 38.0
    assert fever.extra_state_attributes["event_id"] == "hot"

    await store.async_add_event(
        _event(
            "normal",
            EVENT_TYPE_TEMPERATURE,
            NOW + timedelta(minutes=1),
            {"value": 37.5, "site": "forehead"},
        )
    )
    assert fever.is_on is False

    clock["now"] = NOW + timedelta(hours=6)
    assert dehydration.is_on is True
    assert dehydration.extra_state_attributes["since"] == NOW.isoformat()
    assert dehydration.extra_state_attributes["window_hours"] == 6

    await store.async_add_event(
        _event(
            "wet",
            EVENT_TYPE_DIAPER,
            NOW + timedelta(hours=5),
            {"state": "wet"},
        )
    )
    assert dehydration.is_on is False
    assert dehydration.extra_state_attributes[
        "last_reset_event_id"
    ] == "wet"

    await store.async_add_event(
        _event(
            "dirty",
            EVENT_TYPE_DIAPER,
            NOW + timedelta(hours=5, minutes=30),
            {"state": "dirty"},
        )
    )
    assert dehydration.is_on is False
    assert dehydration.extra_state_attributes[
        "last_reset_event_id"
    ] == "wet"

    clock["now"] = NOW + timedelta(hours=11)
    assert dehydration.is_on is True


async def test_alert_binary_sensors_are_scoped_per_child(
    hass,
    config_entry,
    monkeypatch,
) -> None:
    monkeypatch.setattr(binary_sensor.dt_util, "utcnow", lambda: NOW)
    store, entities = await _setup(
        hass,
        config_entry,
        children=(_child("child-1"), _child("child-2")),
    )
    assert len(entities) == 4
    await store.async_add_event(
        _event(
            "hot",
            EVENT_TYPE_TEMPERATURE,
            NOW,
            {"value": 38.5, "site": "ear"},
        )
    )

    fever_sensors = {
        entity._child_id: entity
        for entity in entities
        if entity._alert_type == ALERT_TYPE_FEVER
    }
    assert fever_sensors["child-1"].is_on is True
    assert fever_sensors["child-2"].is_on is False

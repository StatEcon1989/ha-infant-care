import asyncio
from datetime import date, datetime, timedelta, timezone

from custom_components.infant_care.const import (
    DOMAIN,
    EVENT_TYPE_BREASTFEEDING,
    EVENT_TYPE_BOTTLE,
    EVENT_TYPE_DIAPER,
    EVENT_TYPE_HEIGHT,
    EVENT_TYPE_MEDICATION,
    EVENT_TYPE_SLEEP,
    EVENT_TYPE_SOLIDS,
    EVENT_TYPE_TEMPERATURE,
    EVENT_TYPE_WEIGHT,
)
from custom_components.infant_care.sensors import async_setup_entry
import custom_components.infant_care.sensors as sensors
from custom_components.infant_care.store import (
    CareEvent,
    CareTimer,
    ChildProfile,
    InfantCareStore,
    TimerStatus,
)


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


async def _setup_sensors(hass, config_entry, children=()):
    store = InfantCareStore(hass)
    await store.async_load()
    for child in children or (_child(),):
        await store.async_add_child(child)
    hass.data[DOMAIN] = {config_entry.entry_id: store}
    entities = []
    await async_setup_entry(hass, config_entry, entities.extend)
    return store, entities


async def test_sensor_values_and_units(hass, config_entry, monkeypatch) -> None:
    now = datetime(2025, 1, 2, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(sensors.dt_util, "utcnow", lambda: now)
    store, entities = await _setup_sensors(hass, config_entry)
    events = (
        _event(
            "diaper",
            EVENT_TYPE_DIAPER,
            datetime(2025, 1, 2, 8, 0, tzinfo=timezone.utc),
            {"state": "wet"},
        ),
        _event(
            "breastfeeding",
            EVENT_TYPE_BREASTFEEDING,
            datetime(2025, 1, 2, 9, 0, tzinfo=timezone.utc),
            {"side": "left", "duration_minutes": 20},
        ),
        _event(
            "bottle",
            EVENT_TYPE_BOTTLE,
            datetime(2025, 1, 2, 10, 0, tzinfo=timezone.utc),
            {"amount": 120.0},
        ),
        _event(
            "medication",
            EVENT_TYPE_MEDICATION,
            datetime(2025, 1, 2, 7, 0, tzinfo=timezone.utc),
            {"name": "Medicine", "dosage": "1 ml"},
        ),
        _event(
            "temperature",
            EVENT_TYPE_TEMPERATURE,
            datetime(2025, 1, 2, 11, 0, tzinfo=timezone.utc),
            {"value": 38.2, "site": "forehead"},
        ),
        _event(
            "weight",
            EVENT_TYPE_WEIGHT,
            datetime(2025, 1, 2, 6, 0, tzinfo=timezone.utc),
            {"value": 5.2},
        ),
        _event(
            "height",
            EVENT_TYPE_HEIGHT,
            datetime(2025, 1, 2, 6, 0, tzinfo=timezone.utc),
            {"value": 55.5},
        ),
        _event(
            "sleep",
            EVENT_TYPE_SLEEP,
            datetime(2025, 1, 2, 11, 30, tzinfo=timezone.utc),
            {"start": "2025-01-02T11:30:00+00:00"},
        ),
    )
    for event in events:
        await store.async_add_event(event)

    by_key = {entity.description.key: entity for entity in entities}
    assert len(entities) == 8
    assert len({entity._attr_unique_id for entity in entities}) == 8
    assert by_key["last_diaper"].native_value == events[0].timestamp
    assert by_key["last_feeding"].native_value == events[2].timestamp
    assert by_key["last_feeding"].extra_state_attributes["amount"] == 120.0
    assert by_key["last_medication"].native_value == events[3].timestamp
    assert by_key["last_temperature"].native_value == 38.2
    assert by_key["last_temperature"].extra_state_attributes["site"] == "forehead"
    assert by_key["last_temperature"]._attr_native_unit_of_measurement == "°C"
    assert by_key["current_sleep_state"].native_value == "sleeping"
    assert by_key["current_sleep_state"].extra_state_attributes[
        "duration_minutes"
    ] == 30
    assert by_key["active_timer_count"].native_value == 0
    assert by_key["last_weight"].native_value == 5.2
    assert by_key["last_weight"]._attr_native_unit_of_measurement == "kg"
    assert by_key["last_height"].native_value == 55.5
    assert by_key["last_height"]._attr_native_unit_of_measurement == "cm"


async def test_sleep_transitions_and_store_listeners(
    hass, config_entry, monkeypatch
) -> None:
    now = datetime(2025, 1, 2, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(sensors.dt_util, "utcnow", lambda: now)
    store, entities = await _setup_sensors(hass, config_entry)
    by_key = {entity.description.key: entity for entity in entities}
    diaper_sensor = by_key["last_diaper"]
    sleep_sensor = by_key["current_sleep_state"]
    assert diaper_sensor._attr_should_poll is False
    assert sleep_sensor._attr_should_poll is True
    await diaper_sensor.async_added_to_hass()

    assert diaper_sensor.native_value is None
    assert sleep_sensor.native_value == "awake"

    diaper = _event(
        "diaper",
        EVENT_TYPE_DIAPER,
        datetime(2025, 1, 2, 8, 0, tzinfo=timezone.utc),
        {"state": "wet"},
    )
    await store.async_add_event(diaper)
    assert diaper_sensor.state_writes == 1
    assert diaper_sensor.native_value == diaper.timestamp

    sleep = _event(
        "sleep",
        EVENT_TYPE_SLEEP,
        datetime(2025, 1, 2, 11, 0, tzinfo=timezone.utc),
        {"start": "2025-01-02T11:00:00+00:00"},
    )
    await store.async_add_event(sleep)
    assert sleep_sensor.native_value == "sleeping"

    ended_sleep = _event(
        "sleep",
        EVENT_TYPE_SLEEP,
        sleep.timestamp,
        {
            "start": "2025-01-02T11:00:00+00:00",
            "end": "2025-01-02T11:45:00+00:00",
        },
    )
    await store.async_update_event(ended_sleep)
    assert sleep_sensor.native_value == "awake"
    assert sleep_sensor.extra_state_attributes["duration_minutes"] == 45

    await store.async_delete_event(diaper.id)
    assert diaper_sensor.state_writes == 4
    assert diaper_sensor.native_value is None


async def test_sensors_are_scoped_per_child(hass, config_entry) -> None:
    store, entities = await _setup_sensors(
        hass,
        config_entry,
        children=(_child("child-1"), _child("child-2")),
    )
    timestamp = datetime(2025, 1, 2, 8, 0, tzinfo=timezone.utc)
    await store.async_add_event(
        _event("diaper", EVENT_TYPE_DIAPER, timestamp, {"state": "wet"})
    )

    assert len(entities) == 16
    diaper_sensors = {
        entity._child_id: entity
        for entity in entities
        if entity.description.key == "last_diaper"
    }
    assert diaper_sensors["child-1"].native_value == timestamp
    assert diaper_sensors["child-2"].native_value is None


async def test_last_feeding_includes_solids(hass, config_entry) -> None:
    store, entities = await _setup_sensors(hass, config_entry)
    timestamp = datetime(2025, 1, 2, 10, 0, tzinfo=timezone.utc)
    await store.async_add_event(
        _event("solids", EVENT_TYPE_SOLIDS, timestamp, {"food": "Pear"})
    )

    feeding_sensor = next(
        entity
        for entity in entities
        if entity.description.key == "last_feeding"
    )
    assert feeding_sensor.native_value == timestamp
    assert feeding_sensor.extra_state_attributes["food"] == "Pear"


async def test_timer_entities_and_active_count_follow_store(
    hass, config_entry, monkeypatch
) -> None:
    now = datetime(2025, 1, 2, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(sensors.dt_util, "utcnow", lambda: now)
    store, entities = await _setup_sensors(
        hass,
        config_entry,
        children=(_child("child-1"), _child("child-2")),
    )
    end_time = now + timedelta(seconds=300)
    timer = CareTimer(
        id="timer-1",
        child_id="child-1",
        label="Feeding",
        duration_seconds=300,
        status=TimerStatus.RUNNING,
        end_time=end_time,
        target=("notify.mobile",),
        escalation_window_seconds=60,
        escalation_target=("notify.desktop",),
    )

    await store.async_add_timer(timer)

    timer_entities = [
        entity
        for entity in entities
        if isinstance(entity, sensors.InfantCareTimerSensor)
    ]
    assert len(timer_entities) == 3
    by_key = {entity.description.key: entity for entity in timer_entities}
    assert by_key["timer_remaining"].native_value == 300
    assert by_key["timer_end"].native_value == end_time
    assert by_key["timer_status"].native_value == "running"
    assert by_key["timer_remaining"]._attr_translation_placeholders == {
        "label": "Feeding"
    }
    active_counts = {
        entity._child_id: entity.native_value
        for entity in entities
        if entity.description.key == "active_timer_count"
    }
    assert active_counts == {"child-1": 1, "child-2": 0}

    monkeypatch.setattr(
        sensors.dt_util,
        "utcnow",
        lambda: now + timedelta(seconds=60),
    )
    assert by_key["timer_remaining"].native_value == 240

    timer.status = TimerStatus.FIRED
    timer.escalation_end = now + timedelta(seconds=360)
    await store.async_update_timer(timer)
    assert by_key["timer_remaining"].native_value == 0
    assert by_key["timer_status"].native_value == "fired"
    assert by_key["timer_status"].extra_state_attributes[
        "escalation_end"
    ] == (now + timedelta(seconds=360)).isoformat()

    await store.async_delete_timer(timer.id)
    await asyncio.sleep(0)

    assert all(entity.removed for entity in timer_entities)
    assert all(not entity.available for entity in timer_entities)
    active_counts = {
        entity._child_id: entity.native_value
        for entity in entities
        if entity.description.key == "active_timer_count"
    }
    assert active_counts == {"child-1": 0, "child-2": 0}

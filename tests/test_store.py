from datetime import date, datetime, timedelta, timezone

import pytest

from custom_components.infant_care.const import (
    DEFAULT_DEHYDRATION_WINDOW,
    DEFAULT_FEVER_THRESHOLD,
    EVENT_TYPE_BOTTLE,
    EVENT_TYPE_DIAPER,
    STORAGE_KEY,
    STORAGE_VERSION,
)
import custom_components.infant_care.store as store_module
from custom_components.infant_care.store import (
    CareEvent,
    CareTimer,
    ChildProfile,
    EventNotFoundError,
    InfantCareStore,
    TimerNotFoundError,
    TimerStatus,
)


def _child(child_id: str = "child-1", name: str = "Ada") -> ChildProfile:
    return ChildProfile(
        id=child_id,
        name=name,
        date_of_birth=date(2025, 1, 2),
    )


def _event(
    event_id: str,
    child_id: str,
    event_type: str,
    hour: int,
) -> CareEvent:
    return CareEvent(
        id=event_id,
        child_id=child_id,
        event_type=event_type,
        timestamp=datetime(2025, 1, 2, hour, 0, tzinfo=timezone.utc),
        caregiver="Test",
        fields={"state": "wet"} if event_type == EVENT_TYPE_DIAPER else {"amount": 100},
    )


async def test_store_persists_versioned_child_profiles(hass) -> None:
    store = InfantCareStore(hass)

    assert await store.async_load() is False
    assert store.language == "de"
    assert store.children == ()

    child = _child()
    await store.async_add_child(child)

    reloaded = InfantCareStore(hass)
    assert await reloaded.async_load() is True
    assert reloaded.children == (child,)
    assert reloaded.children[0].fever_threshold == DEFAULT_FEVER_THRESHOLD
    assert (
        reloaded.children[0].dehydration_window
        == DEFAULT_DEHYDRATION_WINDOW
    )
    state = reloaded.get_alert_state(child.id)
    assert state is not None
    assert state.dehydration_active is False
    assert state.origin == state.dehydration_since

    stored = hass.storage_data[(STORAGE_KEY, STORAGE_VERSION)]
    assert stored["children"][0]["date_of_birth"] == "2025-01-02"
    assert stored["language"] == "de"
    assert stored["events"] == []
    assert stored["alerts"][0]["child_id"] == child.id


async def test_version_one_storage_migrates_without_losing_children(hass) -> None:
    child = _child()
    hass.storage_data[(STORAGE_KEY, 1)] = {
        "language": "de",
        "children": [child.to_dict()],
    }
    store = InfantCareStore(hass)

    assert await store.async_load() is True
    assert store.children == (child,)
    assert store.get_events() == ()
    assert (STORAGE_KEY, 1) not in hass.storage_data
    assert (STORAGE_KEY, STORAGE_VERSION) in hass.storage_data


async def test_store_updates_child_and_language(hass) -> None:
    store = InfantCareStore(hass)
    await store.async_add_child(_child())
    updated = ChildProfile(
        id="child-1",
        name="Ada Lovelace",
        date_of_birth=date(2025, 1, 3),
        fever_threshold=38.5,
        dehydration_window=8,
    )

    await store.async_update_child(updated)
    await store.async_set_language("de")

    reloaded = InfantCareStore(hass)
    await reloaded.async_load()
    assert reloaded.children == (updated,)
    assert reloaded.language == "de"


async def test_store_rejects_duplicate_ids_and_unknown_languages(hass) -> None:
    store = InfantCareStore(hass)
    await store.async_add_child(_child())

    with pytest.raises(ValueError):
        await store.async_add_child(_child())

    with pytest.raises(ValueError):
        await store.async_set_language("en")

    with pytest.raises(ValueError):
        await store.async_update_child(_child("missing"))

    with pytest.raises(EventNotFoundError):
        await store.async_delete_event("missing")


async def test_event_queries_filter_and_sort(hass) -> None:
    store = InfantCareStore(hass)
    await store.async_add_child(_child("child-1"))
    await store.async_add_child(_child("child-2"))
    first_diaper = _event("first", "child-1", EVENT_TYPE_DIAPER, 10)
    bottle = _event("bottle", "child-1", EVENT_TYPE_BOTTLE, 9)
    other_child = _event("other", "child-2", EVENT_TYPE_DIAPER, 11)
    last_diaper = _event("last", "child-1", EVENT_TYPE_DIAPER, 12)
    for event in (first_diaper, bottle, other_child, last_diaper):
        await store.async_add_event(event)

    assert store.get_events("child-1") == (bottle, first_diaper, last_diaper)
    assert store.get_events(
        "child-1",
        EVENT_TYPE_DIAPER,
        start=datetime(2025, 1, 2, 9, 30, tzinfo=timezone.utc),
        end=datetime(2025, 1, 2, 11, 30, tzinfo=timezone.utc),
    ) == (first_diaper,)
    assert store.latest_event("child-1", (EVENT_TYPE_DIAPER,)) == last_diaper


def _timer(
    timer_id: str,
    child_id: str,
    status: TimerStatus = TimerStatus.RUNNING,
) -> CareTimer:
    now = datetime(2025, 1, 2, 10, 0, tzinfo=timezone.utc)
    return CareTimer(
        id=timer_id,
        child_id=child_id,
        label="Feeding",
        duration_seconds=300,
        status=status,
        end_time=None if status is TimerStatus.PAUSED else now + timedelta(seconds=300),
        target=("notify.mobile",),
        escalation_window_seconds=60,
        escalation_target=("notify.desktop",),
        paused_remaining_seconds=120 if status is TimerStatus.PAUSED else 0,
        paused_status=(
            TimerStatus.RUNNING if status is TimerStatus.PAUSED else None
        ),
        escalation_end=(
            now + timedelta(seconds=360)
            if status is TimerStatus.FIRED
            else None
        ),
    )


async def test_version_two_storage_migrates_without_losing_events(hass) -> None:
    child = _child()
    event = _event("event-1", "child-1", EVENT_TYPE_DIAPER, 10)
    hass.storage_data[(STORAGE_KEY, 2)] = {
        "language": "de",
        "children": [child.to_dict()],
        "events": [event.to_dict()],
    }

    store = InfantCareStore(hass)

    assert await store.async_load() is True
    assert store.children == (child,)
    assert store.get_events("child-1") == (event,)
    assert store.timers == ()
    assert (STORAGE_KEY, 2) not in hass.storage_data
    assert (STORAGE_KEY, STORAGE_VERSION) in hass.storage_data


async def test_version_three_storage_migrates_alert_state(
    hass, monkeypatch
) -> None:
    now = datetime(2025, 1, 2, 10, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(store_module.dt_util, "utcnow", lambda: now)
    child = _child()
    child_data = child.to_dict()
    child_data.pop("alert_targets")
    event = _event("event-1", child.id, EVENT_TYPE_DIAPER, 10)
    timer = _timer("timer-1", child.id)
    hass.storage_data[(STORAGE_KEY, 3)] = {
        "language": "de",
        "children": [child_data],
        "events": [event.to_dict()],
        "timers": [timer.to_dict()],
    }

    store = InfantCareStore(hass)

    assert await store.async_load() is True
    assert store.children == (child,)
    assert store.get_events() == (event,)
    assert store.get_timer(timer.id) == timer
    state = store.get_alert_state(child.id)
    assert state is not None
    assert state.origin == now
    assert state.dehydration_since == now
    assert state.dehydration_active is False

    state.dehydration_since = now + timedelta(hours=1)
    state.dehydration_active = True
    await store.async_update_alert_state(state)
    reloaded = InfantCareStore(hass)
    await reloaded.async_load()
    assert reloaded.get_alert_state(child.id) == state
    assert (STORAGE_KEY, 3) not in hass.storage_data
    assert (STORAGE_KEY, STORAGE_VERSION) in hass.storage_data


async def test_timer_round_trip_countdown_filter_and_delete(hass) -> None:
    store = InfantCareStore(hass)
    await store.async_add_child(_child("child-1"))
    await store.async_add_child(_child("child-2"))
    running = _timer("running", "child-1")
    paused = _timer("paused", "child-2", TimerStatus.PAUSED)
    await store.async_add_timer(running)
    await store.async_add_timer(paused)

    assert CareTimer.from_dict(running.to_dict()) == running
    assert running.remaining_seconds(
        datetime(2025, 1, 2, 10, 1, tzinfo=timezone.utc)
    ) == 240
    assert paused.remaining_seconds(
        datetime(2025, 1, 2, 10, 1, tzinfo=timezone.utc)
    ) == 120
    assert store.get_timers("child-2") == (paused,)

    reloaded = InfantCareStore(hass)
    await reloaded.async_load()
    assert reloaded.timers == (running, paused)

    await reloaded.async_delete_timer(running.id)
    assert reloaded.get_timer(running.id) is None
    with pytest.raises(TimerNotFoundError):
        await reloaded.async_delete_timer(running.id)

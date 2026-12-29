from datetime import date, datetime, timedelta, timezone

import pytest
import pytest_asyncio

from homeassistant.exceptions import HomeAssistantError

from custom_components.infant_care import (
    async_setup_entry,
    async_unload_entry,
)
from custom_components.infant_care.const import (
    ALERT_MANAGER_KEY,
    ALERT_TYPE_DEHYDRATION,
    ALERT_TYPE_FEVER,
    DOMAIN,
    EVENT_ALERT_TRIGGERED,
    EVENT_TYPE_BREASTFEEDING,
    EVENT_TYPE_BOTTLE,
    EVENT_TYPE_DIAPER,
    EVENT_TYPE_SOLIDS,
    EVENT_TYPE_TEMPERATURE,
    SERVICE_DELETE_EVENT,
    SERVICE_LOG_EVENT,
    SERVICE_UPDATE_EVENT,
)
import custom_components.infant_care.alerts as alerts
from custom_components.infant_care.alerts import (
    AlertManager,
    is_dehydration_reset,
)
from custom_components.infant_care.store import (
    CareEvent,
    ChildProfile,
    InfantCareStore,
)

NOW = datetime(2025, 1, 2, 12, 0, tzinfo=timezone.utc)


def _register_notify(hass):
    calls = []

    for service in ("mobile", "desktop"):
        async def handler(call, service=service) -> None:
            calls.append((service, call.data))

        hass.services.async_register("notify", service, handler)
    return calls


@pytest_asyncio.fixture
async def alert_env(hass, config_entry, monkeypatch):
    clock = {"now": NOW}
    monkeypatch.setattr(
        alerts.dt_util,
        "utcnow",
        lambda: clock["now"],
    )
    initial = InfantCareStore(hass)
    await initial.async_load()
    await initial.async_add_child(
        ChildProfile(
            id="child-1",
            name="Ada",
            date_of_birth=date(2025, 1, 1),
            alert_targets=("mobile",),
        )
    )
    await async_setup_entry(hass, config_entry)
    store = hass.data[DOMAIN][config_entry.entry_id]
    manager = hass.data[ALERT_MANAGER_KEY]
    calls = _register_notify(hass)
    yield hass, store, manager, calls, clock
    await async_unload_entry(hass, config_entry)


async def _log(
    hass,
    event_type: str,
    fields: dict,
    timestamp: datetime,
    child_id: str = "child-1",
) -> None:
    await hass.services.async_call(
        DOMAIN,
        SERVICE_LOG_EVENT,
        {
            "child_id": child_id,
            "type": event_type,
            "fields": fields,
            "timestamp": timestamp,
        },
    )


def _alert_events(hass, alert_type: str | None = None) -> list[dict]:
    return [
        data
        for event_type, data in hass.bus.events
        if event_type == EVENT_ALERT_TRIGGERED
        and (alert_type is None or data["alert_type"] == alert_type)
    ]


async def test_fever_threshold_notifications_and_no_history_replay(
    alert_env,
) -> None:
    hass, store, _manager, calls, clock = alert_env
    await _log(
        hass,
        EVENT_TYPE_TEMPERATURE,
        {"value": 37.9, "site": "forehead"},
        NOW,
    )
    assert _alert_events(hass) == []

    await _log(
        hass,
        EVENT_TYPE_TEMPERATURE,
        {"value": 38.0, "site": "forehead"},
        NOW + timedelta(minutes=1),
    )
    events = _alert_events(hass, ALERT_TYPE_FEVER)
    assert len(events) == 1
    assert events[0]["child_id"] == "child-1"
    assert events[0]["value"] == 38.0
    assert events[0]["threshold"] == 38.0
    assert len(calls) == 1
    assert calls[0][0] == "mobile"
    assert calls[0][1]["title"] == "Infant Care – Ada"
    assert "38 °C" in calls[0][1]["message"]

    await _log(
        hass,
        EVENT_TYPE_TEMPERATURE,
        {"value": 38.2, "site": "ear"},
        NOW + timedelta(minutes=2),
    )
    assert len(_alert_events(hass, ALERT_TYPE_FEVER)) == 2
    assert len(calls) == 2

    clock["now"] = NOW + timedelta(minutes=2)
    event_id = store.get_events(
        "child-1",
        EVENT_TYPE_TEMPERATURE,
    )[-1].id
    await hass.services.async_call(
        DOMAIN,
        SERVICE_UPDATE_EVENT,
        {
            "event_id": event_id,
            "fields": {"value": 39.0, "site": "ear"},
        },
    )
    assert len(_alert_events(hass, ALERT_TYPE_FEVER)) == 2

    await hass.services.async_call(
        DOMAIN,
        SERVICE_DELETE_EVENT,
        {"event_id": event_id},
    )
    assert len(_alert_events(hass, ALERT_TYPE_FEVER)) == 2
    assert len(calls) == 2


async def test_alert_event_without_notification_targets(alert_env) -> None:
    hass, store, _manager, calls, _clock = alert_env
    await store.async_add_child(
        ChildProfile(
            id="child-2",
            name="Ben",
            date_of_birth=date(2025, 1, 1),
        )
    )

    await _log(
        hass,
        EVENT_TYPE_TEMPERATURE,
        {"value": 39.0, "site": "forehead"},
        NOW,
        child_id="child-2",
    )

    events = _alert_events(hass, ALERT_TYPE_FEVER)
    assert len(events) == 1
    assert events[0]["child_id"] == "child-2"
    assert calls == []


async def test_full_notify_target_is_supported(alert_env) -> None:
    hass, store, _manager, calls, _clock = alert_env
    child = await store.async_get_child("child-1")
    child.alert_targets = ("notify.desktop",)
    await store.async_update_child(child)

    await _log(
        hass,
        EVENT_TYPE_TEMPERATURE,
        {"value": 38.5, "site": "forehead"},
        NOW,
    )

    assert len(calls) == 1
    assert calls[0][0] == "desktop"


async def test_notification_failures_do_not_block_logging(alert_env) -> None:
    hass, store, _manager, calls, _clock = alert_env
    child = await store.async_get_child("child-1")
    child.alert_targets = ("light.invalid",)
    await store.async_update_child(child)

    await _log(
        hass,
        EVENT_TYPE_TEMPERATURE,
        {"value": 38.5, "site": "forehead"},
        NOW,
    )
    assert len(_alert_events(hass, ALERT_TYPE_FEVER)) == 1
    assert len(store.get_events()) == 1
    assert calls == []

    async def failing_notify(call) -> None:
        raise HomeAssistantError("Unavailable")

    child.alert_targets = ("mobile",)
    await store.async_update_child(child)
    hass.services.async_register("notify", "mobile", failing_notify)
    await _log(
        hass,
        EVENT_TYPE_TEMPERATURE,
        {"value": 38.6, "site": "forehead"},
        NOW + timedelta(minutes=1),
    )
    assert len(_alert_events(hass, ALERT_TYPE_FEVER)) == 2
    assert len(store.get_events()) == 2


async def test_dehydration_boundary_reset_and_no_repeat(alert_env) -> None:
    hass, store, manager, calls, clock = alert_env
    await manager.async_tick(NOW + timedelta(hours=6) - timedelta(seconds=1))
    assert _alert_events(hass) == []

    await manager.async_tick(NOW + timedelta(hours=6))
    assert len(_alert_events(hass, ALERT_TYPE_DEHYDRATION)) == 1
    await manager.async_tick(NOW + timedelta(hours=7))
    assert len(_alert_events(hass, ALERT_TYPE_DEHYDRATION)) == 1

    clock["now"] = NOW + timedelta(hours=7)
    await _log(
        hass,
        EVENT_TYPE_DIAPER,
        {"state": "dirty"},
        NOW + timedelta(hours=7),
    )
    await _log(
        hass,
        EVENT_TYPE_SOLIDS,
        {"food": "Pear"},
        NOW + timedelta(hours=7),
    )
    assert len(_alert_events(hass, ALERT_TYPE_DEHYDRATION)) == 1

    await _log(
        hass,
        EVENT_TYPE_DIAPER,
        {"state": "wet"},
        NOW + timedelta(hours=7),
    )
    state = store.get_alert_state("child-1")
    assert state.dehydration_active is False
    assert state.dehydration_since == NOW + timedelta(hours=7)

    await manager.async_tick(NOW + timedelta(hours=13) - timedelta(seconds=1))
    assert len(_alert_events(hass, ALERT_TYPE_DEHYDRATION)) == 1
    await manager.async_tick(NOW + timedelta(hours=13))
    events = _alert_events(hass, ALERT_TYPE_DEHYDRATION)
    assert len(events) == 2
    assert events[1]["since"] == (NOW + timedelta(hours=7)).isoformat()
    assert len(calls) == 2


@pytest.mark.parametrize(
    ("event_type", "fields"),
    [
        (
            EVENT_TYPE_BREASTFEEDING,
            {"side": "left", "duration_minutes": 20},
        ),
        (EVENT_TYPE_BOTTLE, {"amount": 120}),
    ],
)
async def test_feeding_resets_dehydration_window(
    alert_env,
    event_type,
    fields,
) -> None:
    hass, store, manager, _calls, clock = alert_env
    await manager.async_tick(NOW + timedelta(hours=6))
    assert len(_alert_events(hass, ALERT_TYPE_DEHYDRATION)) == 1

    clock["now"] = NOW + timedelta(hours=6)
    await _log(hass, event_type, fields, NOW + timedelta(hours=6))
    state = store.get_alert_state("child-1")
    assert state.dehydration_active is False
    assert state.dehydration_since == NOW + timedelta(hours=6)
    assert len(_alert_events(hass, ALERT_TYPE_DEHYDRATION)) == 1

    await manager.async_tick(NOW + timedelta(hours=12))
    assert len(_alert_events(hass, ALERT_TYPE_DEHYDRATION)) == 2


async def test_edit_and_delete_recalculate_dehydration(alert_env) -> None:
    hass, store, _manager, _calls, clock = alert_env
    await _log(hass, EVENT_TYPE_DIAPER, {"state": "wet"}, NOW)
    event_id = store.get_events()[0].id

    clock["now"] = NOW + timedelta(hours=1)
    await hass.services.async_call(
        DOMAIN,
        SERVICE_UPDATE_EVENT,
        {
            "event_id": event_id,
            "timestamp": NOW + timedelta(hours=1),
        },
    )
    state = store.get_alert_state("child-1")
    assert state.dehydration_since == NOW + timedelta(hours=1)
    assert state.dehydration_active is False

    clock["now"] = NOW + timedelta(hours=6)
    await hass.services.async_call(
        DOMAIN,
        SERVICE_DELETE_EVENT,
        {"event_id": event_id},
    )
    state = store.get_alert_state("child-1")
    assert state.dehydration_since == NOW
    assert state.dehydration_active is True
    events = _alert_events(hass, ALERT_TYPE_DEHYDRATION)
    assert len(events) == 1
    assert events[0]["since"] == NOW.isoformat()


async def test_restart_recovers_overdue_window_only_once(alert_env) -> None:
    hass, _store, manager, calls, _clock = alert_env
    await manager.async_stop()

    reloaded = InfantCareStore(hass)
    await reloaded.async_load()
    recovered = AlertManager(hass, reloaded)
    await recovered.async_evaluate(NOW + timedelta(hours=6))
    assert len(_alert_events(hass, ALERT_TYPE_DEHYDRATION)) == 1
    await recovered.async_evaluate(NOW + timedelta(hours=7))
    assert len(_alert_events(hass, ALERT_TYPE_DEHYDRATION)) == 1

    reloaded_again = InfantCareStore(hass)
    await reloaded_again.async_load()
    recovered_again = AlertManager(hass, reloaded_again)
    await recovered_again.async_evaluate(NOW + timedelta(hours=8))
    assert len(_alert_events(hass, ALERT_TYPE_DEHYDRATION)) == 1
    assert len(calls) == 1


async def test_idle_tick_does_not_write_storage(
    alert_env,
    monkeypatch,
) -> None:
    _hass, store, manager, _calls, _clock = alert_env
    writes = 0
    original_save = store.async_save

    async def counted_save() -> None:
        nonlocal writes
        writes += 1
        await original_save()

    monkeypatch.setattr(store, "async_save", counted_save)
    await manager.async_tick(NOW + timedelta(hours=1))
    assert writes == 0


@pytest.mark.parametrize(
    ("event_type", "fields", "expected"),
    [
        (EVENT_TYPE_DIAPER, {"state": "wet"}, True),
        (EVENT_TYPE_DIAPER, {"state": "both"}, True),
        (EVENT_TYPE_DIAPER, {"state": "dirty"}, False),
        (
            EVENT_TYPE_BREASTFEEDING,
            {"side": "both", "duration_minutes": 20},
            True,
        ),
        (EVENT_TYPE_BOTTLE, {"amount": 120}, True),
        (EVENT_TYPE_SOLIDS, {"food": "Pear"}, False),
        (
            EVENT_TYPE_TEMPERATURE,
            {"value": 38.0, "site": "forehead"},
            False,
        ),
    ],
)
def test_dehydration_reset_event_filter(
    event_type,
    fields,
    expected,
) -> None:
    event = CareEvent(
        id="event-1",
        child_id="child-1",
        event_type=event_type,
        timestamp=NOW,
        caregiver="Test",
        fields=fields,
    )
    assert is_dehydration_reset(event) is expected

from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio

from homeassistant.exceptions import HomeAssistantError

from custom_components.infant_care import async_setup_entry
from custom_components.infant_care.const import (
    DOMAIN,
    EVENT_TIMER_FIRED,
    SERVICE_ACKNOWLEDGE_TIMER,
    SERVICE_CANCEL_TIMER,
    SERVICE_PAUSE_TIMER,
    SERVICE_RESUME_TIMER,
    SERVICE_SNOOZE_TIMER,
    SERVICE_START_TIMER,
    TIMER_MANAGER_KEY,
)
import custom_components.infant_care.timers as timers
from custom_components.infant_care.store import (
    CareTimer,
    ChildProfile,
    InfantCareStore,
    TimerStatus,
)
from custom_components.infant_care.timers import TimerManager

NOW = datetime(2025, 1, 2, 12, 0, tzinfo=timezone.utc)


@pytest_asyncio.fixture
async def timer_env(hass, config_entry):
    await async_setup_entry(hass, config_entry)
    store = hass.data[DOMAIN][config_entry.entry_id]
    await store.async_add_child(
        ChildProfile(
            id="child-1",
            name="Ada",
            date_of_birth=datetime(2025, 1, 1).date(),
        )
    )
    manager = hass.data[TIMER_MANAGER_KEY]
    yield hass, store, manager
    await manager.async_stop()


def _set_now(monkeypatch, value=NOW) -> None:
    monkeypatch.setattr(timers.dt_util, "utcnow", lambda: value)


async def _start(hass, **overrides):
    data = {
        "child_id": "child-1",
        "label": "Feeding",
        "duration": 300,
        "target": ["mobile"],
        "escalation_window": 60,
        "escalation_target": ["desktop"],
    }
    data.update(overrides)
    return await hass.services.async_call(
        DOMAIN,
        SERVICE_START_TIMER,
        data,
    )


def _register_notify(hass):
    calls = []

    for service in ("mobile", "desktop"):
        async def handler(call, service=service) -> None:
            calls.append((service, call.data))

        hass.services.async_register("notify", service, handler)
    return calls


def _timer(
    timer_id: str,
    status: TimerStatus,
    **overrides,
) -> CareTimer:
    values = {
        "id": timer_id,
        "child_id": "child-1",
        "label": timer_id,
        "duration_seconds": 60,
        "status": status,
        "end_time": NOW + timedelta(seconds=60),
        "target": ("notify.mobile",),
        "escalation_window_seconds": 30,
        "escalation_target": ("notify.desktop",),
    }
    values.update(overrides)
    return CareTimer(**values)


async def test_start_parallel_timers_and_persist(timer_env, monkeypatch) -> None:
    hass, store, _manager = timer_env
    _set_now(monkeypatch)

    first = await _start(hass)
    second = await _start(
        hass,
        label="Medication",
        duration=600,
        target=["notify.desktop"],
    )

    assert first["timer_id"] != second["timer_id"]
    assert len(store.timers) == 2
    first_timer = store.get_timer(first["timer_id"])
    assert first_timer.status is TimerStatus.RUNNING
    assert first_timer.end_time == NOW + timedelta(seconds=300)
    assert first_timer.target == ("notify.mobile",)
    assert first_timer.escalation_target == ("notify.desktop",)
    assert store.get_timer(second["timer_id"]).target == ("notify.desktop",)

    reloaded = InfantCareStore(hass)
    await reloaded.async_load()
    assert reloaded.timers == store.timers

    with pytest.raises(HomeAssistantError) as unknown_child:
        await _start(hass, child_id="missing")
    assert unknown_child.value.translation_key == "unknown_child"

    with pytest.raises(HomeAssistantError) as invalid_target:
        await _start(hass, target=["light.invalid"])
    assert invalid_target.value.translation_key == "invalid_timer_target"


async def test_defaults_and_countdown_do_not_write_storage(
    timer_env, monkeypatch
) -> None:
    hass, store, manager = timer_env
    _set_now(monkeypatch)
    result = await hass.services.async_call(
        DOMAIN,
        SERVICE_START_TIMER,
        {
            "child_id": "child-1",
            "label": "Feeding",
            "duration": 300,
            "target": ["mobile"],
        },
    )
    timer = store.get_timer(result["timer_id"])
    assert timer.escalation_window_seconds == 300
    assert timer.escalation_target == ()

    writes = 0
    original_save = store.async_save

    async def counted_save() -> None:
        nonlocal writes
        writes += 1
        await original_save()

    monkeypatch.setattr(store, "async_save", counted_save)
    await manager.async_tick(NOW + timedelta(seconds=1))
    assert writes == 0

    await hass.services.async_call(
        DOMAIN,
        SERVICE_SNOOZE_TIMER,
        {"timer_id": timer.id},
    )
    assert timer.status is TimerStatus.SNOOZED
    assert timer.end_time == NOW + timedelta(seconds=60)


async def test_pause_resume_snooze_and_cancel(timer_env, monkeypatch) -> None:
    hass, store, _manager = timer_env
    _set_now(monkeypatch)
    result = await _start(hass)
    timer_id = result["timer_id"]

    _set_now(monkeypatch, NOW + timedelta(seconds=60))
    await hass.services.async_call(
        DOMAIN,
        SERVICE_PAUSE_TIMER,
        {"timer_id": timer_id},
    )
    timer = store.get_timer(timer_id)
    assert timer.status is TimerStatus.PAUSED
    assert timer.paused_remaining_seconds == 240
    assert timer.paused_status is TimerStatus.RUNNING
    assert timer.end_time is None

    _set_now(monkeypatch, NOW + timedelta(seconds=120))
    await hass.services.async_call(
        DOMAIN,
        SERVICE_RESUME_TIMER,
        {"timer_id": timer_id},
    )
    assert timer.status is TimerStatus.RUNNING
    assert timer.end_time == NOW + timedelta(seconds=360)

    _set_now(monkeypatch, NOW + timedelta(seconds=180))
    await hass.services.async_call(
        DOMAIN,
        SERVICE_SNOOZE_TIMER,
        {"timer_id": timer_id, "duration": 90},
    )
    assert timer.status is TimerStatus.SNOOZED
    assert timer.end_time == NOW + timedelta(seconds=270)

    _set_now(monkeypatch, NOW + timedelta(seconds=190))
    await hass.services.async_call(
        DOMAIN,
        SERVICE_PAUSE_TIMER,
        {"timer_id": timer_id},
    )
    assert timer.paused_remaining_seconds == 80
    assert timer.paused_status is TimerStatus.SNOOZED

    _set_now(monkeypatch, NOW + timedelta(seconds=200))
    await hass.services.async_call(
        DOMAIN,
        SERVICE_RESUME_TIMER,
        {"timer_id": timer_id},
    )
    assert timer.status is TimerStatus.SNOOZED
    assert timer.end_time == NOW + timedelta(seconds=280)

    with pytest.raises(HomeAssistantError) as invalid_state:
        await hass.services.async_call(
            DOMAIN,
            SERVICE_ACKNOWLEDGE_TIMER,
            {"timer_id": timer_id},
        )
    assert invalid_state.value.translation_key == "invalid_timer_state"

    await hass.services.async_call(
        DOMAIN,
        SERVICE_CANCEL_TIMER,
        {"timer_id": timer_id},
    )
    assert store.timers == ()

    with pytest.raises(HomeAssistantError) as unknown_timer:
        await hass.services.async_call(
            DOMAIN,
            SERVICE_CANCEL_TIMER,
            {"timer_id": timer_id},
        )
    assert unknown_timer.value.translation_key == "unknown_timer"


async def test_fire_escalate_and_acknowledge(timer_env, monkeypatch) -> None:
    hass, store, manager = timer_env
    calls = _register_notify(hass)
    _set_now(monkeypatch)
    result = await _start(
        hass,
        duration=60,
        escalation_window=30,
    )
    timer_id = result["timer_id"]

    await manager.async_tick(NOW + timedelta(seconds=30))
    assert calls == []

    await manager.async_tick(NOW + timedelta(seconds=60))
    timer = store.get_timer(timer_id)
    assert timer.status is TimerStatus.FIRED
    assert timer.escalation_end == NOW + timedelta(seconds=90)
    assert len(calls) == 1
    assert calls[0][0] == "mobile"
    assert calls[0][1]["message"] == "Timer „Feeding“ ist abgelaufen."
    fired_events = [
        event
        for event in hass.bus.events
        if event[0] == EVENT_TIMER_FIRED
    ]
    assert len(fired_events) == 1
    assert fired_events[0][1]["escalation"] is False

    await manager.async_tick(NOW + timedelta(seconds=90))
    assert [call[0] for call in calls] == ["mobile", "mobile", "desktop"]
    assert calls[-1][1]["message"] == (
        "Timer „Feeding“ ist immer noch nicht bestätigt. "
        "Bitte prüfe den Eintrag."
    )
    assert timer.escalation_end == NOW + timedelta(seconds=120)
    fired_events = [
        event
        for event in hass.bus.events
        if event[0] == EVENT_TIMER_FIRED
    ]
    assert fired_events[-1][1]["escalation"] is True

    _set_now(monkeypatch, NOW + timedelta(seconds=90))
    await hass.services.async_call(
        DOMAIN,
        SERVICE_ACKNOWLEDGE_TIMER,
        {"timer_id": timer_id},
    )
    assert store.timers == ()

    await manager.async_tick(NOW + timedelta(seconds=120))
    assert len(calls) == 3


async def test_snooze_fired_timer_stops_escalation(timer_env, monkeypatch) -> None:
    hass, store, manager = timer_env
    calls = _register_notify(hass)
    _set_now(monkeypatch)
    result = await _start(hass, duration=30, escalation_window=30)
    timer_id = result["timer_id"]

    await manager.async_tick(NOW + timedelta(seconds=30))
    assert len(calls) == 1

    _set_now(monkeypatch, NOW + timedelta(seconds=30))
    await hass.services.async_call(
        DOMAIN,
        SERVICE_SNOOZE_TIMER,
        {"timer_id": timer_id, "duration": 45},
    )
    timer = store.get_timer(timer_id)
    assert timer.status is TimerStatus.SNOOZED
    assert timer.end_time == NOW + timedelta(seconds=75)
    assert timer.escalation_end is None

    await manager.async_tick(NOW + timedelta(seconds=60))
    assert len(calls) == 1

    await manager.async_tick(NOW + timedelta(seconds=75))
    assert len(calls) == 2
    assert timer.status is TimerStatus.FIRED


async def test_tick_recovers_persisted_timer_states(timer_env) -> None:
    hass, store, _manager = timer_env
    calls = _register_notify(hass)
    running = _timer(
        "running",
        TimerStatus.RUNNING,
        end_time=NOW - timedelta(seconds=1),
    )
    paused = _timer(
        "paused",
        TimerStatus.PAUSED,
        end_time=None,
        paused_remaining_seconds=120,
        paused_status=TimerStatus.RUNNING,
    )
    fired = _timer(
        "fired",
        TimerStatus.FIRED,
        end_time=NOW - timedelta(seconds=60),
        escalation_end=NOW - timedelta(seconds=1),
    )
    for timer in (running, paused, fired):
        await store.async_add_timer(timer)

    reloaded = InfantCareStore(hass)
    await reloaded.async_load()
    manager = TimerManager(hass, reloaded)
    await manager.async_tick(NOW)

    assert reloaded.get_timer("running").status is TimerStatus.FIRED
    assert reloaded.get_timer("paused").status is TimerStatus.PAUSED
    assert reloaded.get_timer("paused").paused_remaining_seconds == 120
    assert reloaded.get_timer("fired").escalation_end == NOW + timedelta(seconds=30)
    assert [call[0] for call in calls] == ["mobile", "mobile", "desktop"]

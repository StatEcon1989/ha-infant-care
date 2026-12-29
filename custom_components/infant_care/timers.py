from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime, timedelta
import json
import logging
from pathlib import Path
from typing import Any
from uuid import uuid4

import voluptuous as vol

from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util

from .const import (
    CONF_CHILD_ID,
    CONF_DURATION,
    CONF_ESCALATION_TARGET,
    CONF_ESCALATION_WINDOW,
    CONF_LABEL,
    CONF_TARGET,
    CONF_TIMER_ID,
    DEFAULT_ESCALATION_WINDOW,
    DEFAULT_SNOOZE_DURATION,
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
from .store import (
    CareTimer,
    ChildNotFoundError,
    InfantCareStore,
    TimerNotFoundError,
    TimerStatus,
)

LOGGER = logging.getLogger(__name__)

_NON_EMPTY_STRING = vol.All(cv.string, vol.Length(min=1))
_POSITIVE_INT = vol.All(vol.Coerce(int), vol.Range(min=1))
_TARGET_LIST = vol.All([_NON_EMPTY_STRING], vol.Length(min=1))

START_TIMER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_CHILD_ID): cv.string,
        vol.Required(CONF_LABEL): _NON_EMPTY_STRING,
        vol.Required(CONF_DURATION): _POSITIVE_INT,
        vol.Required(CONF_TARGET): _TARGET_LIST,
        vol.Optional(
            CONF_ESCALATION_WINDOW,
            default=DEFAULT_ESCALATION_WINDOW,
        ): _POSITIVE_INT,
        vol.Optional(CONF_ESCALATION_TARGET, default=[]): [
            _NON_EMPTY_STRING
        ],
    }
)
SNOOZE_TIMER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_TIMER_ID): cv.string,
        vol.Optional(
            CONF_DURATION,
            default=DEFAULT_SNOOZE_DURATION,
        ): _POSITIVE_INT,
    }
)
TIMER_ID_SCHEMA = vol.Schema({vol.Required(CONF_TIMER_ID): cv.string})

TimerServiceHandler = Callable[
    [ServiceCall], Awaitable[dict[str, Any] | None]
]


@dataclass(frozen=True, slots=True)
class TimerServiceDefinition:
    name: str
    handler: TimerServiceHandler
    schema: vol.Schema
    supports_response: SupportsResponse = SupportsResponse.NONE


def _timer_error(translation_key: str) -> HomeAssistantError:
    return HomeAssistantError(
        translation_domain=DOMAIN,
        translation_key=translation_key,
    )


def _normalize_targets(values: list[str]) -> tuple[str, ...]:
    normalized: list[str] = []
    for value in values:
        target = str(value)
        if target.startswith("notify.") and len(target) > len("notify."):
            normalized.append(target)
        elif target and "." not in target:
            normalized.append(f"notify.{target}")
        else:
            raise _timer_error("invalid_timer_target")
    return tuple(dict.fromkeys(normalized))


class TimerManager:
    def __init__(self, hass: HomeAssistant, store: InfantCareStore) -> None:
        self.hass = hass
        self.store = store
        self._task: asyncio.Task[None] | None = None

    @callback
    def async_start(self) -> None:
        if self._task is not None and not self._task.done():
            return
        if not self.store.timers:
            return
        self._task = self.hass.async_create_task(self._async_run())

    async def async_stop(self) -> None:
        task = self._task
        self._task = None
        if task is None:
            return
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

    async def _async_run(self) -> None:
        while self.store.timers:
            try:
                await self.async_tick(dt_util.utcnow())
            except asyncio.CancelledError:
                raise
            except Exception:
                LOGGER.exception("Infant Care timer tick failed")
            await asyncio.sleep(1)

    async def async_tick(self, now: datetime) -> None:
        for timer in self.store.get_timers():
            if (
                timer.status in (TimerStatus.RUNNING, TimerStatus.SNOOZED)
                and timer.end_time is not None
                and timer.end_time <= now
            ):
                timer.status = TimerStatus.FIRED
                timer.paused_status = None
                timer.paused_remaining_seconds = 0
                timer.escalation_end = timer.end_time + timedelta(
                    seconds=timer.escalation_window_seconds
                )
                await self.store.async_update_timer(timer)
                await self._async_fire(timer, escalation=False)
            elif (
                timer.status is TimerStatus.FIRED
                and timer.escalation_end is not None
                and timer.escalation_end <= now
            ):
                timer.escalation_end = now + timedelta(
                    seconds=timer.escalation_window_seconds
                )
                await self.store.async_update_timer(timer)
                await self._async_fire(timer, escalation=True)

        self.store.async_notify_listeners()

    def _notification_templates(self) -> dict[str, str]:
        path = (
            Path(__file__).parent
            / "translations"
            / f"{self.store.language}.json"
        )
        data = json.loads(path.read_text(encoding="utf-8"))
        return data["common"]

    async def _async_fire(
        self,
        timer: CareTimer,
        *,
        escalation: bool,
    ) -> None:
        templates = self._notification_templates()
        title = templates["timer_title"].format(label=timer.label)
        message_key = "timer_escalated" if escalation else "timer_fired"
        message = templates[message_key].format(label=timer.label)
        targets = timer.target
        if escalation:
            targets = tuple(
                dict.fromkeys((*timer.target, *timer.escalation_target))
            )

        self.hass.bus.async_fire(
            EVENT_TIMER_FIRED,
            {**timer.to_dict(), "escalation": escalation},
        )
        for target in targets:
            domain, _, service = target.partition(".")
            try:
                await self.hass.services.async_call(
                    domain,
                    service,
                    {"title": title, "message": message},
                )
            except HomeAssistantError:
                LOGGER.exception(
                    "Infant Care notification to %s failed",
                    target,
                )


def get_timer_manager(hass: HomeAssistant) -> TimerManager:
    manager = hass.data.get(TIMER_MANAGER_KEY)
    if not isinstance(manager, TimerManager):
        raise _timer_error("not_loaded")
    return manager


def _get_timer(manager: TimerManager, timer_id: str) -> CareTimer:
    timer = manager.store.get_timer(timer_id)
    if timer is None:
        raise _timer_error("unknown_timer")
    return timer


async def async_handle_start_timer(
    call: ServiceCall,
) -> dict[str, Any]:
    manager = get_timer_manager(call.hass)
    store = manager.store
    child_id = str(call.data[CONF_CHILD_ID])
    if await store.async_get_child(child_id) is None:
        raise _timer_error("unknown_child")

    duration = int(call.data[CONF_DURATION])
    timer = CareTimer(
        id=uuid4().hex,
        child_id=child_id,
        label=str(call.data[CONF_LABEL]),
        duration_seconds=duration,
        status=TimerStatus.RUNNING,
        end_time=dt_util.utcnow() + timedelta(seconds=duration),
        target=_normalize_targets(call.data[CONF_TARGET]),
        escalation_window_seconds=int(
            call.data[CONF_ESCALATION_WINDOW]
        ),
        escalation_target=_normalize_targets(
            call.data[CONF_ESCALATION_TARGET]
        ),
    )
    try:
        await store.async_add_timer(timer)
    except ChildNotFoundError as error:
        raise _timer_error("unknown_child") from error
    manager.async_start()
    return {"timer_id": timer.id}


async def async_handle_snooze_timer(call: ServiceCall) -> None:
    manager = get_timer_manager(call.hass)
    timer = _get_timer(manager, str(call.data[CONF_TIMER_ID]))
    timer.status = TimerStatus.SNOOZED
    timer.end_time = dt_util.utcnow() + timedelta(
        seconds=int(call.data[CONF_DURATION])
    )
    timer.paused_remaining_seconds = 0
    timer.paused_status = None
    timer.escalation_end = None
    await manager.store.async_update_timer(timer)


async def async_handle_pause_timer(call: ServiceCall) -> None:
    manager = get_timer_manager(call.hass)
    timer = _get_timer(manager, str(call.data[CONF_TIMER_ID]))
    if timer.status is TimerStatus.PAUSED:
        return
    if timer.status not in (TimerStatus.RUNNING, TimerStatus.SNOOZED):
        raise _timer_error("invalid_timer_state")

    timer.paused_remaining_seconds = timer.remaining_seconds(
        dt_util.utcnow()
    )
    timer.paused_status = timer.status
    timer.status = TimerStatus.PAUSED
    timer.end_time = None
    timer.escalation_end = None
    await manager.store.async_update_timer(timer)


async def async_handle_resume_timer(call: ServiceCall) -> None:
    manager = get_timer_manager(call.hass)
    timer = _get_timer(manager, str(call.data[CONF_TIMER_ID]))
    if timer.status is not TimerStatus.PAUSED:
        raise _timer_error("invalid_timer_state")

    remaining = timer.paused_remaining_seconds
    timer.status = timer.paused_status or TimerStatus.RUNNING
    timer.end_time = dt_util.utcnow() + timedelta(seconds=remaining)
    timer.paused_remaining_seconds = 0
    timer.paused_status = None
    timer.escalation_end = None
    await manager.store.async_update_timer(timer)


async def async_handle_cancel_timer(call: ServiceCall) -> None:
    manager = get_timer_manager(call.hass)
    try:
        await manager.store.async_delete_timer(
            str(call.data[CONF_TIMER_ID])
        )
    except TimerNotFoundError as error:
        raise _timer_error("unknown_timer") from error


async def async_handle_acknowledge_timer(call: ServiceCall) -> None:
    manager = get_timer_manager(call.hass)
    timer = _get_timer(manager, str(call.data[CONF_TIMER_ID]))
    if timer.status is not TimerStatus.FIRED:
        raise _timer_error("invalid_timer_state")
    await manager.store.async_delete_timer(timer.id)


TIMER_SERVICE_DEFINITIONS: tuple[TimerServiceDefinition, ...] = (
    TimerServiceDefinition(
        SERVICE_START_TIMER,
        async_handle_start_timer,
        START_TIMER_SCHEMA,
        SupportsResponse.OPTIONAL,
    ),
    TimerServiceDefinition(
        SERVICE_SNOOZE_TIMER,
        async_handle_snooze_timer,
        SNOOZE_TIMER_SCHEMA,
    ),
    TimerServiceDefinition(
        SERVICE_CANCEL_TIMER,
        async_handle_cancel_timer,
        TIMER_ID_SCHEMA,
    ),
    TimerServiceDefinition(
        SERVICE_PAUSE_TIMER,
        async_handle_pause_timer,
        TIMER_ID_SCHEMA,
    ),
    TimerServiceDefinition(
        SERVICE_RESUME_TIMER,
        async_handle_resume_timer,
        TIMER_ID_SCHEMA,
    ),
    TimerServiceDefinition(
        SERVICE_ACKNOWLEDGE_TIMER,
        async_handle_acknowledge_timer,
        TIMER_ID_SCHEMA,
    ),
)


@callback
def async_register_timer_services(hass: HomeAssistant) -> None:
    for definition in TIMER_SERVICE_DEFINITIONS:
        hass.services.async_register(
            DOMAIN,
            definition.name,
            definition.handler,
            schema=definition.schema,
            supports_response=definition.supports_response,
        )


@callback
def async_unregister_timer_services(hass: HomeAssistant) -> None:
    for definition in TIMER_SERVICE_DEFINITIONS:
        if hass.services.has_service(DOMAIN, definition.name):
            hass.services.async_remove(DOMAIN, definition.name)


@callback
def async_setup_timers(
    hass: HomeAssistant,
    store: InfantCareStore,
) -> TimerManager:
    manager = TimerManager(hass, store)
    hass.data[TIMER_MANAGER_KEY] = manager
    async_register_timer_services(hass)
    manager.async_start()
    return manager


async def async_unload_timers(hass: HomeAssistant) -> None:
    manager = hass.data.pop(TIMER_MANAGER_KEY, None)
    async_unregister_timer_services(hass)
    if isinstance(manager, TimerManager):
        await manager.async_stop()

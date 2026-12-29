from __future__ import annotations

import asyncio
from contextlib import suppress
from datetime import datetime, timedelta
import json
import logging
from pathlib import Path
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .const import (
    ALERT_MANAGER_KEY,
    ALERT_TYPE_DEHYDRATION,
    ALERT_TYPE_FEVER,
    DOMAIN,
    EVENT_ALERT_TRIGGERED,
    EVENT_TYPE_BREASTFEEDING,
    EVENT_TYPE_BOTTLE,
    EVENT_TYPE_DIAPER,
    EVENT_TYPE_TEMPERATURE,
)
from .store import (
    CareEvent,
    ChildAlertState,
    ChildProfile,
    InfantCareStore,
)

LOGGER = logging.getLogger(__name__)


def is_dehydration_reset(event: CareEvent) -> bool:
    if event.event_type in (
        EVENT_TYPE_BREASTFEEDING,
        EVENT_TYPE_BOTTLE,
    ):
        return True
    return (
        event.event_type == EVENT_TYPE_DIAPER
        and event.fields.get("state") in ("wet", "both")
    )


def latest_dehydration_reset(
    store: InfantCareStore, child_id: str
) -> CareEvent | None:
    return max(
        (
            event
            for event in store.get_events(child_id)
            if is_dehydration_reset(event)
        ),
        key=lambda event: event.timestamp,
        default=None,
    )


def dehydration_since(
    store: InfantCareStore, state: ChildAlertState
) -> datetime:
    event = latest_dehydration_reset(store, state.child_id)
    return event.timestamp if event is not None else state.origin


def _normalize_targets(values: tuple[str, ...]) -> tuple[str, ...]:
    normalized: list[str] = []
    for value in values:
        target = str(value)
        if target.startswith("notify.") and len(target) > len("notify."):
            normalized.append(target)
        elif target and "." not in target:
            normalized.append(f"notify.{target}")
        else:
            raise ValueError("Invalid notify target")
    return tuple(dict.fromkeys(normalized))


def _alert_error(translation_key: str) -> HomeAssistantError:
    return HomeAssistantError(
        translation_domain=DOMAIN,
        translation_key=translation_key,
    )


class AlertManager:
    def __init__(self, hass: HomeAssistant, store: InfantCareStore) -> None:
        self.hass = hass
        self.store = store
        self._task: asyncio.Task[None] | None = None
        self._lock = asyncio.Lock()

    @callback
    def async_start(self) -> None:
        if self._task is not None and not self._task.done():
            return
        if not self.store.children:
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
        while self.store.children:
            try:
                await self.async_tick(dt_util.utcnow())
            except asyncio.CancelledError:
                raise
            except Exception:
                LOGGER.exception("Infant Care alert tick failed")
            await asyncio.sleep(1)

    async def async_tick(self, now: datetime) -> None:
        async with self._lock:
            await self._async_evaluate(now, recalculate=False)

    async def async_evaluate(
        self,
        now: datetime,
        *,
        fever_event: CareEvent | None = None,
    ) -> None:
        async with self._lock:
            await self._async_evaluate(
                now,
                recalculate=True,
                fever_event=fever_event,
            )

    async def _async_evaluate(
        self,
        now: datetime,
        *,
        recalculate: bool,
        fever_event: CareEvent | None = None,
    ) -> None:
        for child in self.store.children:
            state = self.store.get_alert_state(child.id)
            if state is None:
                state = ChildAlertState(
                    child_id=child.id,
                    origin=now,
                    dehydration_since=now,
                )
                await self.store.async_add_alert_state(state)

            latest_reset = (
                latest_dehydration_reset(self.store, child.id)
                if recalculate
                else None
            )
            if recalculate:
                since = (
                    latest_reset.timestamp
                    if latest_reset is not None
                    else state.origin
                )
            else:
                since = state.dehydration_since

            active = now >= since + timedelta(
                hours=child.dehydration_window
            )
            transition = active and not state.dehydration_active
            if (
                since != state.dehydration_since
                or active != state.dehydration_active
            ):
                state.dehydration_since = since
                state.dehydration_active = active
                await self.store.async_update_alert_state(state)

            if transition:
                if latest_reset is None:
                    latest_reset = latest_dehydration_reset(
                        self.store, child.id
                    )
                await self._async_trigger_dehydration(
                    child,
                    state,
                    latest_reset,
                    now,
                )

            if (
                fever_event is not None
                and fever_event.child_id == child.id
                and fever_event.event_type == EVENT_TYPE_TEMPERATURE
                and float(fever_event.fields["value"])
                >= child.fever_threshold
            ):
                await self._async_trigger_fever(child, fever_event, now)

    def _notification_templates(self) -> dict[str, str]:
        path = (
            Path(__file__).parent
            / "translations"
            / f"{self.store.language}.json"
        )
        data = json.loads(path.read_text(encoding="utf-8"))
        return data["common"]

    async def _async_trigger_fever(
        self,
        child: ChildProfile,
        event: CareEvent,
        now: datetime,
    ) -> None:
        value = float(event.fields["value"])
        await self._async_publish(
            child,
            "fever_alert",
            {
                "alert_type": ALERT_TYPE_FEVER,
                "child_id": child.id,
                "child_name": child.name,
                "timestamp": now.isoformat(),
                "event": event.to_dict(),
                "value": value,
                "threshold": child.fever_threshold,
            },
            {
                "name": child.name,
                "value": f"{value:g}",
                "threshold": f"{child.fever_threshold:g}",
            },
        )

    async def _async_trigger_dehydration(
        self,
        child: ChildProfile,
        state: ChildAlertState,
        latest_reset: CareEvent | None,
        now: datetime,
    ) -> None:
        await self._async_publish(
            child,
            "dehydration_alert",
            {
                "alert_type": ALERT_TYPE_DEHYDRATION,
                "child_id": child.id,
                "child_name": child.name,
                "timestamp": now.isoformat(),
                "since": state.dehydration_since.isoformat(),
                "window_hours": child.dehydration_window,
                "last_reset_event": (
                    latest_reset.to_dict() if latest_reset else None
                ),
            },
            {
                "name": child.name,
                "hours": child.dehydration_window,
            },
        )

    async def _async_publish(
        self,
        child: ChildProfile,
        template_key: str,
        payload: dict[str, Any],
        placeholders: dict[str, Any],
    ) -> None:
        self.hass.bus.async_fire(EVENT_ALERT_TRIGGERED, payload)
        templates = self._notification_templates()
        title = templates["alert_title"].format(name=child.name)
        message = templates[template_key].format(**placeholders)
        try:
            targets = _normalize_targets(child.alert_targets)
        except ValueError:
            LOGGER.exception(
                "Invalid Infant Care alert target for %s",
                child.id,
            )
            return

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
                    "Infant Care alert notification to %s failed",
                    target,
                )


def get_alert_manager(hass: HomeAssistant) -> AlertManager:
    manager = hass.data.get(ALERT_MANAGER_KEY)
    if not isinstance(manager, AlertManager):
        raise _alert_error("not_loaded")
    return manager


async def async_setup_alerts(
    hass: HomeAssistant,
    store: InfantCareStore,
) -> AlertManager:
    manager = AlertManager(hass, store)
    hass.data[ALERT_MANAGER_KEY] = manager
    await manager.async_evaluate(dt_util.utcnow())
    manager.async_start()
    return manager


async def async_unload_alerts(hass: HomeAssistant) -> None:
    manager = hass.data.pop(ALERT_MANAGER_KEY, None)
    if isinstance(manager, AlertManager):
        await manager.async_stop()

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from enum import StrEnum
import math
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CONF_ALERT_TARGETS,
    DEFAULT_CAREGIVER,
    DEFAULT_DEHYDRATION_WINDOW,
    DEFAULT_ESCALATION_WINDOW,
    DEFAULT_FEVER_THRESHOLD,
    DEFAULT_LANGUAGE,
    EVENT_TYPE_SLEEP,
    STORAGE_KEY,
    STORAGE_VERSION,
    SUPPORTED_LANGUAGES,
    TIMER_STATUS_FIRED,
    TIMER_STATUS_PAUSED,
    TIMER_STATUS_RUNNING,
    TIMER_STATUS_SNOOZED,
)


class ChildNotFoundError(ValueError):
    pass


class EventNotFoundError(ValueError):
    pass


class TimerNotFoundError(ValueError):
    pass


def _parse_datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


@dataclass(slots=True)
class ChildProfile:
    id: str
    name: str
    date_of_birth: date
    fever_threshold: float = DEFAULT_FEVER_THRESHOLD
    dehydration_window: int = DEFAULT_DEHYDRATION_WINDOW
    alert_targets: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "date_of_birth": self.date_of_birth.isoformat(),
            "fever_threshold": self.fever_threshold,
            "dehydration_window": self.dehydration_window,
            CONF_ALERT_TARGETS: list(self.alert_targets),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ChildProfile:
        return cls(
            id=str(data["id"]),
            name=str(data["name"]),
            date_of_birth=date.fromisoformat(str(data["date_of_birth"])),
            fever_threshold=float(data["fever_threshold"]),
            dehydration_window=int(data["dehydration_window"]),
            alert_targets=tuple(
                str(target)
                for target in data.get(CONF_ALERT_TARGETS, [])
            ),
        )


@dataclass(slots=True)
class ChildAlertState:
    child_id: str
    origin: datetime
    dehydration_since: datetime
    dehydration_active: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "child_id": self.child_id,
            "origin": self.origin.isoformat(),
            "dehydration_since": self.dehydration_since.isoformat(),
            "dehydration_active": self.dehydration_active,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ChildAlertState:
        return cls(
            child_id=str(data["child_id"]),
            origin=_parse_datetime(str(data["origin"])),
            dehydration_since=_parse_datetime(
                str(data["dehydration_since"])
            ),
            dehydration_active=bool(data["dehydration_active"]),
        )


@dataclass(slots=True)
class CareEvent:
    id: str
    child_id: str
    event_type: str
    timestamp: datetime
    caregiver: str
    fields: dict[str, Any] = field(default_factory=dict)
    comment: str | None = None

    @property
    def sleep_start(self) -> datetime | None:
        if self.event_type != EVENT_TYPE_SLEEP or "start" not in self.fields:
            return None
        return _parse_datetime(str(self.fields["start"]))

    @property
    def sleep_end(self) -> datetime | None:
        if self.event_type != EVENT_TYPE_SLEEP or not self.fields.get("end"):
            return None
        return _parse_datetime(str(self.fields["end"]))

    @property
    def duration_minutes(self) -> int | None:
        start = self.sleep_start
        end = self.sleep_end
        if start is None or end is None:
            return None
        return int((end - start).total_seconds() // 60)

    def is_sleeping_at(self, now: datetime) -> bool:
        start = self.sleep_start
        if start is None:
            return False
        end = self.sleep_end
        return start <= now and (end is None or now < end)

    def to_dict(self) -> dict[str, Any]:
        data = {
            "id": self.id,
            "child_id": self.child_id,
            "type": self.event_type,
            "timestamp": self.timestamp.isoformat(),
            "caregiver": self.caregiver,
            "fields": dict(self.fields),
            "comment": self.comment,
        }
        duration_minutes = self.duration_minutes
        if duration_minutes is not None:
            data["duration_minutes"] = duration_minutes
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CareEvent:
        comment = data.get("comment")
        return cls(
            id=str(data["id"]),
            child_id=str(data["child_id"]),
            event_type=str(data["type"]),
            timestamp=_parse_datetime(str(data["timestamp"])),
            caregiver=str(data.get("caregiver", DEFAULT_CAREGIVER)),
            fields=dict(data.get("fields", {})),
            comment=str(comment) if comment is not None else None,
        )


class TimerStatus(StrEnum):
    RUNNING = TIMER_STATUS_RUNNING
    PAUSED = TIMER_STATUS_PAUSED
    FIRED = TIMER_STATUS_FIRED
    SNOOZED = TIMER_STATUS_SNOOZED


@dataclass(slots=True)
class CareTimer:
    id: str
    child_id: str
    label: str
    duration_seconds: int
    status: TimerStatus
    end_time: datetime | None
    target: tuple[str, ...]
    escalation_window_seconds: int
    escalation_target: tuple[str, ...]
    paused_remaining_seconds: int = 0
    paused_status: TimerStatus | None = None
    escalation_end: datetime | None = None

    def remaining_seconds(self, now: datetime) -> int:
        if self.status is TimerStatus.PAUSED:
            return self.paused_remaining_seconds
        if self.status is TimerStatus.FIRED or self.end_time is None:
            return 0
        return max(0, math.ceil((self.end_time - now).total_seconds()))

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "child_id": self.child_id,
            "label": self.label,
            "duration_seconds": self.duration_seconds,
            "status": self.status.value,
            "end_time": self.end_time.isoformat() if self.end_time else None,
            "target": list(self.target),
            "escalation_window_seconds": self.escalation_window_seconds,
            "escalation_target": list(self.escalation_target),
            "paused_remaining_seconds": self.paused_remaining_seconds,
            "paused_status": (
                self.paused_status.value if self.paused_status else None
            ),
            "escalation_end": (
                self.escalation_end.isoformat() if self.escalation_end else None
            ),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CareTimer:
        paused_status = data.get("paused_status")
        return cls(
            id=str(data["id"]),
            child_id=str(data["child_id"]),
            label=str(data["label"]),
            duration_seconds=int(data["duration_seconds"]),
            status=TimerStatus(data["status"]),
            end_time=(
                _parse_datetime(str(data["end_time"]))
                if data.get("end_time")
                else None
            ),
            target=tuple(str(target) for target in data.get("target", [])),
            escalation_window_seconds=int(
                data.get(
                    "escalation_window_seconds",
                    DEFAULT_ESCALATION_WINDOW,
                )
            ),
            escalation_target=tuple(
                str(target) for target in data.get("escalation_target", [])
            ),
            paused_remaining_seconds=int(
                data.get("paused_remaining_seconds", 0)
            ),
            paused_status=(
                TimerStatus(paused_status) if paused_status else None
            ),
            escalation_end=(
                _parse_datetime(str(data["escalation_end"]))
                if data.get("escalation_end")
                else None
            ),
        )


@dataclass(slots=True)
class InfantCareData:
    language: str = DEFAULT_LANGUAGE
    children: list[ChildProfile] = field(default_factory=list)
    events: list[CareEvent] = field(default_factory=list)
    timers: list[CareTimer] = field(default_factory=list)
    alert_states: list[ChildAlertState] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "language": self.language,
            "children": [child.to_dict() for child in self.children],
            "events": [event.to_dict() for event in self.events],
            "timers": [timer.to_dict() for timer in self.timers],
            "alerts": [state.to_dict() for state in self.alert_states],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> InfantCareData:
        return cls(
            language=str(data.get("language", DEFAULT_LANGUAGE)),
            children=[
                ChildProfile.from_dict(child)
                for child in data.get("children", [])
            ],
            events=[
                CareEvent.from_dict(event)
                for event in data.get("events", [])
            ],
            timers=[
                CareTimer.from_dict(timer)
                for timer in data.get("timers", [])
            ],
            alert_states=[
                ChildAlertState.from_dict(state)
                for state in data.get("alerts", [])
            ],
        )


class InfantCareStorage(Store):
    async def _async_migrate_func(
        self,
        old_major_version: int,
        old_minor_version: int,
        old_data: dict[str, Any],
    ) -> dict[str, Any]:
        if old_major_version in (1, 2, 3):
            migrated = dict(old_data)
            if old_major_version == 1:
                migrated.setdefault("events", [])
            if old_major_version in (1, 2):
                migrated.setdefault("timers", [])
            migrated.setdefault("alerts", [])
            return migrated
        raise NotImplementedError


class InfantCareStore:
    def __init__(self, hass: HomeAssistant) -> None:
        self._store = InfantCareStorage(hass, STORAGE_VERSION, STORAGE_KEY)
        self._data: InfantCareData | None = None
        self._listeners: set[Callable[[], None]] = set()

    @property
    def language(self) -> str:
        return self._require_data().language

    @property
    def children(self) -> tuple[ChildProfile, ...]:
        return tuple(self._require_data().children)

    @property
    def timers(self) -> tuple[CareTimer, ...]:
        return tuple(self._require_data().timers)

    @property
    def alert_states(self) -> tuple[ChildAlertState, ...]:
        return tuple(self._require_data().alert_states)

    async def async_load(
        self, initial: InfantCareData | None = None
    ) -> bool:
        if self._data is not None:
            return True

        stored = await self._store.async_load()
        if stored is None:
            self._data = initial or InfantCareData()
            self._ensure_alert_states(dt_util.utcnow())
            await self.async_save()
            return False

        self._data = InfantCareData.from_dict(stored)
        if self._ensure_alert_states(dt_util.utcnow()):
            await self.async_save()
        return True

    async def async_save(self) -> None:
        await self._store.async_save(self._require_data().to_dict())
        self.async_notify_listeners()

    @callback
    def async_notify_listeners(self) -> None:
        for listener in tuple(self._listeners):
            listener()

    async def async_remove(self) -> None:
        await self._store.async_remove()
        self._data = None
        self._listeners.clear()

    @callback
    def async_add_listener(
        self, listener: Callable[[], None]
    ) -> Callable[[], None]:
        self._listeners.add(listener)

        def remove_listener() -> None:
            self._listeners.discard(listener)

        return remove_listener

    async def async_add_child(self, child: ChildProfile) -> None:
        data = await self._async_get_data()
        if any(existing.id == child.id for existing in data.children):
            raise ValueError
        data.children.append(child)
        self._ensure_alert_states(dt_util.utcnow())
        await self.async_save()

    async def async_update_child(self, child: ChildProfile) -> None:
        data = await self._async_get_data()
        for index, existing in enumerate(data.children):
            if existing.id == child.id:
                data.children[index] = child
                await self.async_save()
                return
        raise ChildNotFoundError

    async def async_add_alert_state(self, state: ChildAlertState) -> None:
        data = await self._async_get_data()
        if not any(child.id == state.child_id for child in data.children):
            raise ChildNotFoundError
        if any(
            existing.child_id == state.child_id
            for existing in data.alert_states
        ):
            raise ValueError
        data.alert_states.append(state)
        await self.async_save()

    async def async_update_alert_state(self, state: ChildAlertState) -> None:
        data = await self._async_get_data()
        for index, existing in enumerate(data.alert_states):
            if existing.child_id == state.child_id:
                data.alert_states[index] = state
                await self.async_save()
                return
        raise ChildNotFoundError

    async def async_get_child(self, child_id: str) -> ChildProfile | None:
        data = await self._async_get_data()
        return next(
            (child for child in data.children if child.id == child_id),
            None,
        )

    async def async_set_language(self, language: str) -> None:
        if language not in SUPPORTED_LANGUAGES:
            raise ValueError
        data = await self._async_get_data()
        data.language = language
        await self.async_save()

    async def async_add_event(self, event: CareEvent) -> None:
        data = await self._async_get_data()
        if not any(child.id == event.child_id for child in data.children):
            raise ChildNotFoundError
        if any(existing.id == event.id for existing in data.events):
            raise ValueError
        data.events.append(event)
        await self.async_save()

    async def async_update_event(self, event: CareEvent) -> None:
        data = await self._async_get_data()
        if not any(child.id == event.child_id for child in data.children):
            raise ChildNotFoundError
        for index, existing in enumerate(data.events):
            if existing.id == event.id:
                data.events[index] = event
                await self.async_save()
                return
        raise EventNotFoundError

    async def async_delete_event(self, event_id: str) -> CareEvent:
        data = await self._async_get_data()
        for index, existing in enumerate(data.events):
            if existing.id == event_id:
                event = data.events.pop(index)
                await self.async_save()
                return event
        raise EventNotFoundError

    async def async_add_timer(self, timer: CareTimer) -> None:
        data = await self._async_get_data()
        if not any(child.id == timer.child_id for child in data.children):
            raise ChildNotFoundError
        if any(existing.id == timer.id for existing in data.timers):
            raise ValueError
        data.timers.append(timer)
        await self.async_save()

    async def async_update_timer(self, timer: CareTimer) -> None:
        data = await self._async_get_data()
        if not any(child.id == timer.child_id for child in data.children):
            raise ChildNotFoundError
        for index, existing in enumerate(data.timers):
            if existing.id == timer.id:
                data.timers[index] = timer
                await self.async_save()
                return
        raise TimerNotFoundError

    async def async_delete_timer(self, timer_id: str) -> CareTimer:
        data = await self._async_get_data()
        for index, existing in enumerate(data.timers):
            if existing.id == timer_id:
                timer = data.timers.pop(index)
                await self.async_save()
                return timer
        raise TimerNotFoundError

    def get_alert_state(self, child_id: str) -> ChildAlertState | None:
        return next(
            (
                state
                for state in self._require_data().alert_states
                if state.child_id == child_id
            ),
            None,
        )

    def get_timer(self, timer_id: str) -> CareTimer | None:
        return next(
            (
                timer
                for timer in self._require_data().timers
                if timer.id == timer_id
            ),
            None,
        )

    def get_timers(self, child_id: str | None = None) -> tuple[CareTimer, ...]:
        return tuple(
            timer
            for timer in self._require_data().timers
            if child_id is None or timer.child_id == child_id
        )

    def get_event(self, event_id: str) -> CareEvent | None:
        return next(
            (
                event
                for event in self._require_data().events
                if event.id == event_id
            ),
            None,
        )

    def get_events(
        self,
        child_id: str | None = None,
        event_type: str | None = None,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> tuple[CareEvent, ...]:
        events = [
            event
            for event in self._require_data().events
            if (child_id is None or event.child_id == child_id)
            and (event_type is None or event.event_type == event_type)
            and (start is None or event.timestamp >= start)
            and (end is None or event.timestamp <= end)
        ]
        return tuple(sorted(events, key=lambda event: event.timestamp))

    def latest_event(
        self, child_id: str, event_types: tuple[str, ...]
    ) -> CareEvent | None:
        events = [
            event
            for event in self._require_data().events
            if event.child_id == child_id and event.event_type in event_types
        ]
        return max(events, key=lambda event: event.timestamp, default=None)

    def _ensure_alert_states(self, now: datetime) -> bool:
        data = self._require_data()
        child_ids = {child.id for child in data.children}
        existing_ids = {
            state.child_id for state in data.alert_states
        }
        changed = False

        for state in tuple(data.alert_states):
            if state.child_id not in child_ids:
                data.alert_states.remove(state)
                changed = True

        for child in data.children:
            if child.id in existing_ids:
                continue
            data.alert_states.append(
                ChildAlertState(
                    child_id=child.id,
                    origin=now,
                    dehydration_since=now,
                )
            )
            changed = True

        return changed

    async def _async_get_data(self) -> InfantCareData:
        if self._data is None:
            await self.async_load()
        return self._require_data()

    def _require_data(self) -> InfantCareData:
        if self._data is None:
            raise RuntimeError
        return self._data

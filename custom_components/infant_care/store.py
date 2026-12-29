from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store

from .const import (
    DEFAULT_CAREGIVER,
    DEFAULT_DEHYDRATION_WINDOW,
    DEFAULT_FEVER_THRESHOLD,
    DEFAULT_LANGUAGE,
    EVENT_TYPE_SLEEP,
    STORAGE_KEY,
    STORAGE_VERSION,
    SUPPORTED_LANGUAGES,
)


class ChildNotFoundError(ValueError):
    pass


class EventNotFoundError(ValueError):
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

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "date_of_birth": self.date_of_birth.isoformat(),
            "fever_threshold": self.fever_threshold,
            "dehydration_window": self.dehydration_window,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ChildProfile:
        return cls(
            id=str(data["id"]),
            name=str(data["name"]),
            date_of_birth=date.fromisoformat(str(data["date_of_birth"])),
            fever_threshold=float(data["fever_threshold"]),
            dehydration_window=int(data["dehydration_window"]),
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


@dataclass(slots=True)
class InfantCareData:
    language: str = DEFAULT_LANGUAGE
    children: list[ChildProfile] = field(default_factory=list)
    events: list[CareEvent] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "language": self.language,
            "children": [child.to_dict() for child in self.children],
            "events": [event.to_dict() for event in self.events],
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
        )


class InfantCareStorage(Store):
    async def _async_migrate_func(
        self,
        old_major_version: int,
        old_minor_version: int,
        old_data: dict[str, Any],
    ) -> dict[str, Any]:
        if old_major_version == 1:
            migrated = dict(old_data)
            migrated.setdefault("events", [])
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

    async def async_load(
        self, initial: InfantCareData | None = None
    ) -> bool:
        if self._data is not None:
            return True

        stored = await self._store.async_load()
        if stored is None:
            self._data = initial or InfantCareData()
            await self.async_save()
            return False

        self._data = InfantCareData.from_dict(stored)
        return True

    async def async_save(self) -> None:
        await self._store.async_save(self._require_data().to_dict())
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
        await self.async_save()

    async def async_update_child(self, child: ChildProfile) -> None:
        data = await self._async_get_data()
        for index, existing in enumerate(data.children):
            if existing.id == child.id:
                data.children[index] = child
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

    async def _async_get_data(self) -> InfantCareData:
        if self._data is None:
            await self.async_load()
        return self._require_data()

    def _require_data(self) -> InfantCareData:
        if self._data is None:
            raise RuntimeError
        return self._data

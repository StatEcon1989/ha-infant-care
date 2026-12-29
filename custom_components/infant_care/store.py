from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import (
    DEFAULT_DEHYDRATION_WINDOW,
    DEFAULT_FEVER_THRESHOLD,
    DEFAULT_LANGUAGE,
    STORAGE_KEY,
    STORAGE_VERSION,
    SUPPORTED_LANGUAGES,
)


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
class InfantCareData:
    language: str = DEFAULT_LANGUAGE
    children: list[ChildProfile] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "language": self.language,
            "children": [child.to_dict() for child in self.children],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> InfantCareData:
        return cls(
            language=str(data.get("language", DEFAULT_LANGUAGE)),
            children=[
                ChildProfile.from_dict(child)
                for child in data.get("children", [])
            ],
        )


class InfantCareStore:
    def __init__(self, hass: HomeAssistant) -> None:
        self._store = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._data: InfantCareData | None = None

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
        raise ValueError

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

    async def _async_get_data(self) -> InfantCareData:
        if self._data is None:
            await self.async_load()
        return self._require_data()

    def _require_data(self) -> InfantCareData:
        if self._data is None:
            raise RuntimeError
        return self._data

from datetime import date, datetime, timezone

import pytest

from custom_components.infant_care.const import (
    DEFAULT_DEHYDRATION_WINDOW,
    DEFAULT_FEVER_THRESHOLD,
    EVENT_TYPE_BOTTLE,
    EVENT_TYPE_DIAPER,
    STORAGE_KEY,
    STORAGE_VERSION,
)
from custom_components.infant_care.store import (
    CareEvent,
    ChildProfile,
    EventNotFoundError,
    InfantCareStore,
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

    stored = hass.storage_data[(STORAGE_KEY, STORAGE_VERSION)]
    assert stored["children"][0]["date_of_birth"] == "2025-01-02"
    assert stored["language"] == "de"
    assert stored["events"] == []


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

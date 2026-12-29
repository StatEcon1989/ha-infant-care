from datetime import date

import pytest

from custom_components.infant_care.const import (
    DEFAULT_DEHYDRATION_WINDOW,
    DEFAULT_FEVER_THRESHOLD,
    STORAGE_KEY,
    STORAGE_VERSION,
)
from custom_components.infant_care.store import ChildProfile, InfantCareStore


def _child(child_id: str = "child-1", name: str = "Ada") -> ChildProfile:
    return ChildProfile(
        id=child_id,
        name=name,
        date_of_birth=date(2025, 1, 2),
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

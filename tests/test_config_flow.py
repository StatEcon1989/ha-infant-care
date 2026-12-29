from datetime import date

import pytest
import voluptuous as vol
from probatio import to_field_list

from homeassistant.helpers import config_validation as cv

from custom_components.infant_care.config_flow import (
    InfantCareConfigFlow,
    InfantCareOptionsFlow,
)
from custom_components.infant_care.const import CONF_CHILD_ID
from custom_components.infant_care.store import ChildProfile, InfantCareStore


def _assert_serializable(schema):
    fields = to_field_list(schema, custom_serializer=cv.custom_serializer)
    assert fields
    return fields


async def test_config_flow_creates_single_german_entry(hass) -> None:
    flow = InfantCareConfigFlow()
    flow.hass = hass

    form = await flow.async_step_user()
    assert form["type"] == "form"
    assert form["step_id"] == "user"
    _assert_serializable(form["data_schema"])

    result = await flow.async_step_user({"language": "de"})
    assert result == {
        "type": "create_entry",
        "title": "Infant Care",
        "data": {"language": "de"},
    }

    hass.config_entries.entries.append(object())
    aborted = await flow.async_step_user({"language": "de"})
    assert aborted == {
        "type": "abort",
        "reason": "single_instance_allowed",
    }


async def test_options_flow_adds_child_with_metric_defaults(
    hass, config_entry
) -> None:
    flow = InfantCareOptionsFlow(config_entry)
    flow.hass = hass

    menu = await flow.async_step_init()
    assert menu["menu_options"] == ["add_child", "language"]

    form = await flow.async_step_add_child()
    fields = _assert_serializable(form["data_schema"])
    date_field = next(
        field for field in fields if field["name"] == "date_of_birth"
    )
    assert date_field["selector"] == {"date": {}}
    user_input = form["data_schema"](
        {"name": " Ada ", "date_of_birth": "2025-01-02"}
    )
    assert user_input["date_of_birth"] == "2025-01-02"
    assert user_input["fever_threshold"] == 38.0
    assert user_input["dehydration_window"] == 6
    assert user_input["alert_targets"] == []

    result = await flow.async_step_add_child(user_input)
    assert result["type"] == "create_entry"
    assert result["data"] == {"language": "de"}

    store = InfantCareStore(hass)
    await store.async_load()
    assert len(store.children) == 1
    assert store.children[0].name == "Ada"
    assert store.children[0].date_of_birth == date(2025, 1, 2)
    assert store.children[0].alert_targets == ()
    assert store.children[0].id


async def test_options_flow_edits_selected_child(hass, config_entry) -> None:
    store = InfantCareStore(hass)
    child = ChildProfile(
        id="child-1",
        name="Ada",
        date_of_birth=date(2025, 1, 2),
    )
    await store.async_add_child(child)
    flow = InfantCareOptionsFlow(config_entry)
    flow.hass = hass

    menu = await flow.async_step_init()
    assert menu["menu_options"] == ["add_child", "edit_child", "language"]

    selection = await flow.async_step_edit_child()
    assert selection["step_id"] == "edit_child"
    _assert_serializable(selection["data_schema"])
    details = await flow.async_step_edit_child({CONF_CHILD_ID: child.id})
    assert details["step_id"] == "edit_child_details"
    _assert_serializable(details["data_schema"])

    user_input = details["data_schema"](
        {
            "name": "Ada Lovelace",
            "date_of_birth": "2025-01-03",
            "fever_threshold": "38.5",
            "dehydration_window": "8",
            "alert_targets": ["mobile_app_pixel"],
        }
    )
    result = await flow.async_step_edit_child_details(user_input)

    assert result["type"] == "create_entry"
    reloaded = InfantCareStore(hass)
    await reloaded.async_load()
    updated = await reloaded.async_get_child(child.id)
    assert updated == ChildProfile(
        id="child-1",
        name="Ada Lovelace",
        date_of_birth=date(2025, 1, 3),
        fever_threshold=38.5,
        dehydration_window=8,
        alert_targets=("mobile_app_pixel",),
    )


async def test_options_flow_validates_names_and_language(
    hass, config_entry
) -> None:
    flow = InfantCareOptionsFlow(config_entry)
    flow.hass = hass

    form = await flow.async_step_add_child()
    user_input = form["data_schema"](
        {"name": "   ", "date_of_birth": "2025-01-02"}
    )
    result = await flow.async_step_add_child(user_input)
    assert result["type"] == "form"
    assert result["errors"] == {"base": "invalid_name"}

    language_form = await flow.async_step_language()
    _assert_serializable(language_form["data_schema"])
    with pytest.raises(vol.Invalid):
        language_form["data_schema"]({"language": "en"})

    result = await flow.async_step_language({"language": "de"})
    assert result["data"] == {"language": "de"}


async def test_options_flow_rejects_blank_name_when_editing(
    hass, config_entry
) -> None:
    store = InfantCareStore(hass)
    child = ChildProfile(
        id="child-1",
        name="Ada",
        date_of_birth=date(2025, 1, 2),
    )
    await store.async_add_child(child)
    flow = InfantCareOptionsFlow(config_entry)
    flow.hass = hass
    details = await flow.async_step_edit_child({CONF_CHILD_ID: child.id})
    user_input = details["data_schema"](
        {"name": "   ", "date_of_birth": "2025-01-02"}
    )

    result = await flow.async_step_edit_child_details(user_input)

    assert result["type"] == "form"
    assert result["errors"] == {"base": "invalid_name"}
    assert (await store.async_get_child(child.id)).name == "Ada"


async def test_options_flow_aborts_edit_without_children(
    hass, config_entry
) -> None:
    flow = InfantCareOptionsFlow(config_entry)
    flow.hass = hass

    result = await flow.async_step_edit_child()

    assert result == {"type": "abort", "reason": "no_children"}


async def test_options_flow_reloads_when_options_are_unchanged(
    hass, config_entry
) -> None:
    config_entry.options = {"language": "de"}
    flow = InfantCareOptionsFlow(config_entry)
    flow.hass = hass
    form = await flow.async_step_add_child()
    user_input = form["data_schema"](
        {"name": "Ada", "date_of_birth": "2025-01-02"}
    )

    await flow.async_step_add_child(user_input)

    assert hass.config_entries.reloaded == [config_entry.entry_id]

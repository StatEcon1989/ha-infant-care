from __future__ import annotations

from datetime import date
from typing import Any
from uuid import uuid4

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.const import CONF_LANGUAGE, CONF_NAME
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import selector

from .const import (
    CONF_ALERT_TARGETS,
    CONF_CHILD_ID,
    CONF_DATE_OF_BIRTH,
    CONF_DEHYDRATION_WINDOW,
    CONF_FEVER_THRESHOLD,
    DEFAULT_DEHYDRATION_WINDOW,
    DEFAULT_FEVER_THRESHOLD,
    DEFAULT_LANGUAGE,
    DOMAIN,
    SUPPORTED_LANGUAGES,
    TITLE,
)
from .store import ChildProfile, InfantCareStore


def _language_schema(default: str = DEFAULT_LANGUAGE) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_LANGUAGE, default=default): vol.In(
                SUPPORTED_LANGUAGES
            )
        }
    )


def _child_schema(defaults: ChildProfile | None = None) -> vol.Schema:
    if defaults is None:
        name_key = vol.Required(CONF_NAME)
        date_of_birth_key = vol.Required(CONF_DATE_OF_BIRTH)
        fever_threshold = DEFAULT_FEVER_THRESHOLD
        dehydration_window = DEFAULT_DEHYDRATION_WINDOW
        alert_targets: tuple[str, ...] = ()
    else:
        name_key = vol.Required(CONF_NAME, default=defaults.name)
        date_of_birth_key = vol.Required(
            CONF_DATE_OF_BIRTH,
            default=defaults.date_of_birth.isoformat(),
        )
        fever_threshold = defaults.fever_threshold
        dehydration_window = defaults.dehydration_window
        alert_targets = defaults.alert_targets

    return vol.Schema(
        {
            name_key: cv.string,
            date_of_birth_key: selector.DateSelector(),
            vol.Required(
                CONF_FEVER_THRESHOLD,
                default=fever_threshold,
            ): vol.All(vol.Coerce(float), vol.Range(min=0)),
            vol.Required(
                CONF_DEHYDRATION_WINDOW,
                default=dehydration_window,
            ): vol.All(vol.Coerce(int), vol.Range(min=1)),
            vol.Optional(
                CONF_ALERT_TARGETS,
                default=list(alert_targets),
            ): selector.TextSelector({"multiple": True}),
        }
    )


def _child_from_input(
    child_id: str, user_input: dict[str, Any]
) -> ChildProfile:
    date_of_birth = user_input[CONF_DATE_OF_BIRTH]
    if not isinstance(date_of_birth, date):
        date_of_birth = date.fromisoformat(str(date_of_birth))

    return ChildProfile(
        id=child_id,
        name=str(user_input[CONF_NAME]).strip(),
        date_of_birth=date_of_birth,
        fever_threshold=float(user_input[CONF_FEVER_THRESHOLD]),
        dehydration_window=int(user_input[CONF_DEHYDRATION_WINDOW]),
        alert_targets=tuple(
            str(target).strip()
            for target in user_input.get(CONF_ALERT_TARGETS, [])
            if str(target).strip()
        ),
    )


class InfantCareConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")

        if user_input is None:
            return self.async_show_form(
                step_id="user",
                data_schema=_language_schema(),
            )

        language = str(user_input[CONF_LANGUAGE])
        return self.async_create_entry(
            title=TITLE,
            data={CONF_LANGUAGE: language},
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> InfantCareOptionsFlow:
        return InfantCareOptionsFlow(config_entry)


class InfantCareOptionsFlow(config_entries.OptionsFlow):
    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        self._config_entry = config_entry
        self._child_id: str | None = None

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        store = InfantCareStore(self.hass)
        await store.async_load()
        menu_options = ["add_child"]
        if store.children:
            menu_options.append("edit_child")
        menu_options.append("language")
        return self.async_show_menu(
            step_id="init",
            menu_options=menu_options,
        )

    async def async_step_add_child(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        if user_input is None:
            return self.async_show_form(
                step_id="add_child",
                data_schema=_child_schema(),
            )

        if not str(user_input[CONF_NAME]).strip():
            return self.async_show_form(
                step_id="add_child",
                data_schema=_child_schema(),
                errors={"base": "invalid_name"},
            )

        store = InfantCareStore(self.hass)
        await store.async_load()
        child = _child_from_input(uuid4().hex, user_input)
        await store.async_add_child(child)
        return await self._options_result(store.language)

    async def async_step_edit_child(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        store = InfantCareStore(self.hass)
        await store.async_load()
        if not store.children:
            return self.async_abort(reason="no_children")

        if user_input is None:
            return self.async_show_form(
                step_id="edit_child",
                data_schema=vol.Schema(
                    {
                        vol.Required(CONF_CHILD_ID): vol.In(
                            {
                                child.id: child.name
                                for child in store.children
                            }
                        )
                    }
                ),
            )

        self._child_id = str(user_input[CONF_CHILD_ID])
        return await self.async_step_edit_child_details()

    async def async_step_edit_child_details(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        store = InfantCareStore(self.hass)
        await store.async_load()
        child = (
            await store.async_get_child(self._child_id)
            if self._child_id is not None
            else None
        )
        if child is None:
            return self.async_abort(reason="unknown_child")

        if user_input is None:
            return self.async_show_form(
                step_id="edit_child_details",
                data_schema=_child_schema(child),
            )

        if not str(user_input[CONF_NAME]).strip():
            return self.async_show_form(
                step_id="edit_child_details",
                data_schema=_child_schema(child),
                errors={"base": "invalid_name"},
            )

        await store.async_update_child(
            _child_from_input(child.id, user_input)
        )
        return await self._options_result(store.language)

    async def async_step_language(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        store = InfantCareStore(self.hass)
        await store.async_load()
        if user_input is None:
            return self.async_show_form(
                step_id="language",
                data_schema=_language_schema(store.language),
            )

        language = str(user_input[CONF_LANGUAGE])
        await store.async_set_language(language)
        return await self._options_result(language)

    async def _options_result(self, language: str) -> FlowResult:
        if self._config_entry.options.get(CONF_LANGUAGE) == language:
            await self.hass.config_entries.async_reload(
                self._config_entry.entry_id
            )
        return self.async_create_entry(
            title="",
            data={CONF_LANGUAGE: language},
        )

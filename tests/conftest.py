from __future__ import annotations

from copy import deepcopy
from datetime import date as date_type
import sys
from types import ModuleType
from typing import Any

import pytest


def _module(name: str) -> ModuleType:
    module = ModuleType(name)
    module.__path__ = []
    sys.modules[name] = module
    return module


def _install_homeassistant_stubs() -> None:
    homeassistant = _module("homeassistant")
    config_entries = _module("homeassistant.config_entries")
    const = _module("homeassistant.const")
    core = _module("homeassistant.core")
    data_entry_flow = _module("homeassistant.data_entry_flow")
    helpers = _module("homeassistant.helpers")
    config_validation = _module("homeassistant.helpers.config_validation")
    storage = _module("homeassistant.helpers.storage")

    class FlowHandler:
        hass: FakeHass

        def async_show_form(
            self,
            *,
            step_id: str,
            data_schema: Any = None,
            errors: dict[str, str] | None = None,
        ) -> dict[str, Any]:
            return {
                "type": "form",
                "step_id": step_id,
                "data_schema": data_schema,
                "errors": errors or {},
            }

        def async_create_entry(
            self, *, title: str, data: dict[str, Any]
        ) -> dict[str, Any]:
            return {"type": "create_entry", "title": title, "data": data}

        def async_abort(self, *, reason: str) -> dict[str, Any]:
            return {"type": "abort", "reason": reason}

        def async_show_menu(
            self, *, step_id: str, menu_options: list[str]
        ) -> dict[str, Any]:
            return {
                "type": "menu",
                "step_id": step_id,
                "menu_options": menu_options,
            }

    class ConfigFlow(FlowHandler):
        def __init_subclass__(cls, domain: str | None = None, **kwargs: Any):
            super().__init_subclass__(**kwargs)
            cls.domain = domain

        def _async_current_entries(self) -> list[FakeConfigEntry]:
            return self.hass.config_entries.entries

    class OptionsFlow(FlowHandler):
        pass

    class ConfigEntry:
        pass

    class HomeAssistant:
        pass

    class ServiceCall:
        pass

    class Store:
        def __init__(self, hass: FakeHass, version: int, key: str) -> None:
            self.hass = hass
            self.version = version
            self.key = key

        async def async_load(self) -> dict[str, Any] | None:
            value = self.hass.storage_data.get((self.key, self.version))
            return deepcopy(value)

        async def async_save(self, data: dict[str, Any]) -> None:
            self.hass.storage_data[(self.key, self.version)] = deepcopy(data)

    def callback(function: Any) -> Any:
        return function

    def parse_date(value: Any) -> date_type:
        if isinstance(value, date_type):
            return value
        return date_type.fromisoformat(str(value))

    config_entries.ConfigFlow = ConfigFlow
    config_entries.OptionsFlow = OptionsFlow
    config_entries.ConfigEntry = ConfigEntry
    const.CONF_LANGUAGE = "language"
    const.CONF_NAME = "name"
    core.HomeAssistant = HomeAssistant
    core.ServiceCall = ServiceCall
    core.callback = callback
    data_entry_flow.FlowResult = dict[str, Any]
    config_validation.date = parse_date
    config_validation.string = str
    storage.Store = Store
    homeassistant.config_entries = config_entries
    helpers.config_validation = config_validation


class FakeServiceRegistry:
    def __init__(self) -> None:
        self._services: dict[tuple[str, str], dict[str, Any]] = {}

    def async_register(
        self,
        domain: str,
        service: str,
        handler: Any,
        schema: Any = None,
    ) -> None:
        self._services[(domain, service)] = {
            "handler": handler,
            "schema": schema,
        }

    def async_remove(self, domain: str, service: str) -> None:
        self._services.pop((domain, service), None)

    def has_service(self, domain: str, service: str) -> bool:
        return (domain, service) in self._services


class FakeConfigEntries:
    def __init__(self) -> None:
        self.entries: list[FakeConfigEntry] = []
        self.reloaded: list[str] = []

    async def async_reload(self, entry_id: str) -> None:
        self.reloaded.append(entry_id)


class FakeConfigEntry:
    def __init__(
        self,
        entry_id: str = "test-entry",
        data: dict[str, Any] | None = None,
        options: dict[str, Any] | None = None,
    ) -> None:
        self.entry_id = entry_id
        self.data = data or {"language": "de"}
        self.options = options or {}
        self.update_listeners: list[Any] = []
        self.unload_callbacks: list[Any] = []

    def add_update_listener(self, listener: Any) -> Any:
        self.update_listeners.append(listener)

        def remove_listener() -> None:
            self.update_listeners.remove(listener)

        return remove_listener

    def async_on_unload(self, function: Any) -> None:
        self.unload_callbacks.append(function)


class FakeHass:
    def __init__(self) -> None:
        self.data: dict[str, Any] = {}
        self.storage_data: dict[tuple[str, int], dict[str, Any]] = {}
        self.services = FakeServiceRegistry()
        self.config_entries = FakeConfigEntries()


_install_homeassistant_stubs()


@pytest.fixture
def hass() -> FakeHass:
    return FakeHass()


@pytest.fixture
def config_entry() -> FakeConfigEntry:
    return FakeConfigEntry()

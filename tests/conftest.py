from __future__ import annotations

import asyncio
from copy import deepcopy
from datetime import date as date_type, datetime, timezone
from enum import StrEnum
import sys
from types import ModuleType, SimpleNamespace
from typing import Any

import probatio
import pytest

sys.modules["voluptuous"] = probatio
vol = probatio


def _module(name: str) -> ModuleType:
    module = ModuleType(name)
    module.__path__ = []
    sys.modules[name] = module
    return module


class FakeContext:
    def __init__(self, user_id: str | None = None) -> None:
        self.user_id = user_id


class FakeServiceCall:
    def __init__(
        self,
        hass: FakeHass,
        domain: str,
        service: str,
        data: dict[str, Any] | None = None,
        context: FakeContext | None = None,
        user_id: str | None = None,
    ) -> None:
        self.hass = hass
        self.domain = domain
        self.service = service
        self.data = data or {}
        self.context = context or FakeContext(user_id=user_id)


def _install_homeassistant_stubs() -> None:
    homeassistant = _module("homeassistant")
    components = _module("homeassistant.components")
    frontend = _module("homeassistant.components.frontend")
    http = _module("homeassistant.components.http")
    sensor = _module("homeassistant.components.sensor")
    binary_sensor = _module("homeassistant.components.binary_sensor")
    websocket_api = _module("homeassistant.components.websocket_api")
    config_entries = _module("homeassistant.config_entries")
    const = _module("homeassistant.const")
    core = _module("homeassistant.core")
    data_entry_flow = _module("homeassistant.data_entry_flow")
    exceptions = _module("homeassistant.exceptions")
    helpers = _module("homeassistant.helpers")
    loader = _module("homeassistant.loader")
    config_validation = _module("homeassistant.helpers.config_validation")
    selector = _module("homeassistant.helpers.selector")
    device_registry = _module("homeassistant.helpers.device_registry")
    entity = _module("homeassistant.helpers.entity")
    storage = _module("homeassistant.helpers.storage")
    util = _module("homeassistant.util")
    dt = _module("homeassistant.util.dt")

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

    class SupportsResponse(StrEnum):
        NONE = "none"
        OPTIONAL = "optional"
        ONLY = "only"

    class HomeAssistantError(Exception):
        def __init__(
            self,
            *args: object,
            translation_domain: str | None = None,
            translation_key: str | None = None,
            translation_placeholders: dict[str, str] | None = None,
        ) -> None:
            super().__init__(*args)
            self.translation_domain = translation_domain
            self.translation_key = translation_key
            self.translation_placeholders = translation_placeholders

    class Store:
        def __init__(self, hass: FakeHass, version: int, key: str) -> None:
            self.hass = hass
            self.version = version
            self.key = key

        async def async_load(self) -> dict[str, Any] | None:
            current_key = (self.key, self.version)
            if current_key in self.hass.storage_data:
                return deepcopy(self.hass.storage_data[current_key])

            older_versions = [
                (version, data)
                for (key, version), data in self.hass.storage_data.items()
                if key == self.key and version < self.version
            ]
            if not older_versions:
                return None

            old_version, old_data = max(
                older_versions, key=lambda item: item[0]
            )
            migrated = await self._async_migrate_func(
                old_version,
                1,
                deepcopy(old_data),
            )
            await self.async_save(migrated)
            return deepcopy(migrated)

        async def async_save(self, data: dict[str, Any]) -> None:
            for key in list(self.hass.storage_data):
                if key[0] == self.key and key[1] != self.version:
                    del self.hass.storage_data[key]
            self.hass.storage_data[(self.key, self.version)] = deepcopy(data)

        async def async_remove(self) -> None:
            for key in list(self.hass.storage_data):
                if key[0] == self.key:
                    del self.hass.storage_data[key]

        async def _async_migrate_func(
            self,
            old_major_version: int,
            old_minor_version: int,
            old_data: dict[str, Any],
        ) -> dict[str, Any]:
            raise NotImplementedError

    class StaticPathConfig:
        def __init__(
            self,
            url_path: str,
            path: str,
            cache_headers: bool = True,
        ) -> None:
            self.url_path = url_path
            self.path = path
            self.cache_headers = cache_headers

    class DeviceInfo(dict):
        def __init__(self, **kwargs: Any) -> None:
            super().__init__(**kwargs)

    class Entity:
        def async_on_remove(self, function: Any) -> None:
            if not hasattr(self, "_remove_callbacks"):
                self._remove_callbacks = []
            self._remove_callbacks.append(function)

        async def async_remove(self) -> None:
            self.removed = True
            for function in getattr(self, "_remove_callbacks", []):
                function()

        def async_write_ha_state(self) -> None:
            self.state_writes = getattr(self, "state_writes", 0) + 1

    class SensorEntity(Entity):
        pass

    class BinarySensorEntity(Entity):
        pass

    class SensorDeviceClass(StrEnum):
        TIMESTAMP = "timestamp"
        TEMPERATURE = "temperature"
        WEIGHT = "weight"
        ENUM = "enum"

    class SensorStateClass(StrEnum):
        MEASUREMENT = "measurement"

    class UnitOfTemperature(StrEnum):
        CELSIUS = "°C"

    class UnitOfMass(StrEnum):
        KILOGRAMS = "kg"

    class UnitOfLength(StrEnum):
        CENTIMETERS = "cm"

    async def async_get_integration(
        hass: FakeHass, domain: str
    ) -> SimpleNamespace:
        return SimpleNamespace(version="1.2.3")

    def add_extra_js_url(hass: FakeHass, url: str) -> None:
        hass.data["frontend_extra_module_url"].add(url)

    def remove_extra_js_url(hass: FakeHass, url: str) -> None:
        hass.data["frontend_extra_module_url"].remove(url)

    def callback(function: Any) -> Any:
        return function

    def parse_date(value: Any) -> date_type:
        if isinstance(value, date_type):
            return value
        return date_type.fromisoformat(str(value))

    def parse_datetime(value: Any) -> datetime:
        if isinstance(value, datetime):
            return value
        try:
            return datetime.fromisoformat(
                str(value).replace("Z", "+00:00")
            )
        except ValueError as error:
            raise vol.Invalid("invalid_datetime") from error

    class Selector:
        selector_type = ""

        def __init__(self, config: dict[str, Any] | None = None) -> None:
            self.config = config or {}

        def serialize(self) -> dict[str, Any]:
            return {"selector": {self.selector_type: self.config}}

    class DateSelector(Selector):
        selector_type = "date"

        def __call__(self, value: Any) -> Any:
            parse_date(value)
            return value

    class TextSelector(Selector):
        selector_type = "text"

        def __call__(self, value: Any) -> Any:
            if self.config.get("multiple"):
                if not isinstance(value, list):
                    raise vol.Invalid("invalid_list")
                return [str(item) for item in value]
            return str(value)

    def custom_serializer(value: Any) -> Any:
        if value is str:
            return {"type": "string"}
        if isinstance(value, Selector):
            return value.serialize()
        return probatio.UNSUPPORTED

    def utcnow() -> datetime:
        return datetime.now(timezone.utc)

    def as_utc(value: datetime) -> datetime:
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    def get_default_time_zone() -> timezone:
        return timezone.utc

    def websocket_command(schema: dict[Any, Any]) -> Any:
        def decorator(handler: Any) -> Any:
            handler._ws_schema = vol.Schema(
                {vol.Required("id"): int, **schema}
            )
            handler._ws_command = next(
                value
                for key, value in schema.items()
                if key.schema == "type"
            )
            return handler

        return decorator

    def async_register_command(hass: FakeHass, handler: Any) -> None:
        hass.websocket_commands[handler._ws_command] = (
            handler,
            handler._ws_schema,
        )

    config_entries.ConfigFlow = ConfigFlow
    config_entries.OptionsFlow = OptionsFlow
    config_entries.ConfigEntry = ConfigEntry
    frontend.add_extra_js_url = add_extra_js_url
    frontend.remove_extra_js_url = remove_extra_js_url
    loader.async_get_integration = async_get_integration
    const.CONF_LANGUAGE = "language"
    const.CONF_NAME = "name"
    const.UnitOfTemperature = UnitOfTemperature
    const.UnitOfMass = UnitOfMass
    const.UnitOfLength = UnitOfLength
    core.HomeAssistant = HomeAssistant
    core.SupportsResponse = SupportsResponse
    core.ServiceCall = FakeServiceCall
    core.Context = FakeContext
    core.callback = callback
    data_entry_flow.FlowResult = dict[str, Any]
    exceptions.HomeAssistantError = HomeAssistantError
    config_validation.date = parse_date
    config_validation.datetime = parse_datetime
    config_validation.string = str
    config_validation.custom_serializer = custom_serializer
    selector.Selector = Selector
    selector.DateSelector = DateSelector
    selector.TextSelector = TextSelector
    device_registry.DeviceInfo = DeviceInfo
    http.StaticPathConfig = StaticPathConfig
    entity.Entity = Entity
    storage.Store = Store
    sensor.SensorEntity = SensorEntity
    sensor.SensorDeviceClass = SensorDeviceClass
    sensor.SensorStateClass = SensorStateClass
    binary_sensor.BinarySensorEntity = BinarySensorEntity
    websocket_api.websocket_command = websocket_command
    websocket_api.async_register_command = async_register_command
    dt.utcnow = utcnow
    dt.as_utc = as_utc
    dt.get_default_time_zone = get_default_time_zone
    homeassistant.config_entries = config_entries
    homeassistant.loader = loader
    homeassistant.components = components
    components.frontend = frontend
    components.http = http
    components.sensor = sensor
    components.binary_sensor = binary_sensor
    components.websocket_api = websocket_api
    helpers.config_validation = config_validation
    helpers.selector = selector
    helpers.device_registry = device_registry
    helpers.entity = entity
    util.dt = dt


class FakeServiceRegistry:
    def __init__(self, hass: FakeHass) -> None:
        self._hass = hass
        self._services: dict[tuple[str, str], dict[str, Any]] = {}

    def async_register(
        self,
        domain: str,
        service: str,
        handler: Any,
        schema: Any = None,
        supports_response: Any = None,
    ) -> None:
        self._services[(domain, service)] = {
            "handler": handler,
            "schema": schema,
            "supports_response": supports_response,
        }

    def async_remove(self, domain: str, service: str) -> None:
        self._services.pop((domain, service), None)

    def has_service(self, domain: str, service: str) -> bool:
        return (domain, service) in self._services

    async def async_call(
        self,
        domain: str,
        service: str,
        data: dict[str, Any] | None = None,
        user_id: str | None = None,
    ) -> Any:
        definition = self._services[(domain, service)]
        raw_data = data or {}
        validated = (
            definition["schema"](raw_data)
            if definition["schema"] is not None
            else raw_data
        )
        call = FakeServiceCall(
            self._hass,
            domain,
            service,
            validated,
            user_id=user_id,
        )
        return await definition["handler"](call)


class FakeBus:
    def __init__(self) -> None:
        self.events: list[tuple[str, dict[str, Any]]] = []

    def async_fire(
        self, event_type: str, event_data: dict[str, Any] | None = None
    ) -> None:
        self.events.append((event_type, deepcopy(event_data or {})))


class FakeAuth:
    def __init__(self) -> None:
        self.users: dict[str, SimpleNamespace] = {}

    def add_user(self, user_id: str, name: str) -> None:
        self.users[user_id] = SimpleNamespace(id=user_id, name=name)

    async def async_get_user(self, user_id: str) -> SimpleNamespace | None:
        return self.users.get(user_id)


class FakeConfigEntries:
    def __init__(self) -> None:
        self.entries: list[FakeConfigEntry] = []
        self.reloaded: list[str] = []
        self.forwarded: list[tuple[str, tuple[str, ...]]] = []
        self.unloaded: list[tuple[str, tuple[str, ...]]] = []

    async def async_reload(self, entry_id: str) -> None:
        self.reloaded.append(entry_id)

    async def async_forward_entry_setups(
        self, entry: FakeConfigEntry, platforms: tuple[str, ...]
    ) -> None:
        self.forwarded.append((entry.entry_id, tuple(platforms)))

    async def async_unload_platforms(
        self, entry: FakeConfigEntry, platforms: tuple[str, ...]
    ) -> bool:
        self.unloaded.append((entry.entry_id, tuple(platforms)))
        return True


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


class FakeHttp:
    def __init__(self) -> None:
        self.static_paths = []

    async def async_register_static_paths(self, configs) -> None:
        self.static_paths.extend(configs)


class FakeResourceCollection:
    def __init__(self, items: list[dict[str, Any]] | None = None) -> None:
        self.items = deepcopy(items or [])
        self.load_calls = 0
        self.create_calls: list[dict[str, Any]] = []
        self.update_calls: list[tuple[str, dict[str, Any]]] = []
        self.delete_calls: list[str] = []
        self._next_id = 1

    async def async_get_info(self) -> dict[str, int]:
        self.load_calls += 1
        return {"resources": len(self.items)}

    def async_items(self) -> list[dict[str, Any]]:
        return self.items

    async def async_create_item(self, data: dict[str, Any]) -> dict[str, Any]:
        self.create_calls.append(deepcopy(data))
        item = {
            "id": f"resource-{self._next_id}",
            "url": data["url"],
            "type": data["res_type"],
        }
        self._next_id += 1
        self.items.append(item)
        return deepcopy(item)

    async def async_update_item(
        self, item_id: str, updates: dict[str, Any]
    ) -> dict[str, Any]:
        self.update_calls.append((item_id, deepcopy(updates)))
        item = next(item for item in self.items if item["id"] == item_id)
        if "url" in updates:
            item["url"] = updates["url"]
        if "res_type" in updates:
            item["type"] = updates["res_type"]
        return deepcopy(item)

    async def async_delete_item(self, item_id: str) -> None:
        self.delete_calls.append(item_id)
        self.items[:] = [
            item for item in self.items if item["id"] != item_id
        ]


class FakeHass:
    def __init__(self) -> None:
        self.data: dict[str, Any] = {
            "frontend_extra_module_url": set(),
            "lovelace": SimpleNamespace(resources=FakeResourceCollection()),
        }
        self.storage_data: dict[tuple[str, int], dict[str, Any]] = {}
        self.services = FakeServiceRegistry(self)
        self.config_entries = FakeConfigEntries()
        self.bus = FakeBus()
        self.auth = FakeAuth()
        self.http = FakeHttp()
        self.websocket_commands: dict[str, Any] = {}

    def async_create_task(self, coroutine: Any) -> asyncio.Task:
        return asyncio.create_task(coroutine)


_install_homeassistant_stubs()


@pytest.fixture
def hass() -> FakeHass:
    return FakeHass()


@pytest.fixture
def config_entry() -> FakeConfigEntry:
    return FakeConfigEntry()

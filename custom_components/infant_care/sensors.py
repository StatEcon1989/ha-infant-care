from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    UnitOfLength,
    UnitOfMass,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.util import dt as dt_util

from .const import (
    DOMAIN,
    EVENT_TYPE_BREASTFEEDING,
    EVENT_TYPE_BOTTLE,
    EVENT_TYPE_DIAPER,
    EVENT_TYPE_HEIGHT,
    EVENT_TYPE_MEDICATION,
    EVENT_TYPE_SLEEP,
    EVENT_TYPE_SOLIDS,
    EVENT_TYPE_TEMPERATURE,
    EVENT_TYPE_WEIGHT,
    TIMER_STATUSES,
)
from .store import CareEvent, CareTimer, ChildProfile, InfantCareStore

ValueFunction = Callable[[InfantCareStore, str, datetime], Any]
AttributesFunction = Callable[
    [InfantCareStore, str, datetime], dict[str, Any]
]


@dataclass(frozen=True, slots=True)
class CareSensorDescription:
    key: str
    value_fn: ValueFunction
    attributes_fn: AttributesFunction
    device_class: SensorDeviceClass | None = None
    state_class: SensorStateClass | None = None
    native_unit_of_measurement: str | None = None
    options: tuple[str, ...] = ()
    should_poll: bool = False


def _event_attributes(event: CareEvent) -> dict[str, Any]:
    attributes = {
        "event_id": event.id,
        "event_type": event.event_type,
        "timestamp": event.timestamp.isoformat(),
    }
    attributes.update(event.fields)
    return attributes


def _event_description(
    key: str,
    event_types: tuple[str, ...],
    *,
    value_field: str | None = None,
    device_class: SensorDeviceClass | None = None,
    state_class: SensorStateClass | None = None,
    native_unit_of_measurement: str | None = None,
) -> CareSensorDescription:
    def value_fn(
        store: InfantCareStore, child_id: str, _now: datetime
    ) -> Any:
        event = store.latest_event(child_id, event_types)
        if event is None:
            return None
        if value_field is None:
            return event.timestamp
        return event.fields.get(value_field)

    def attributes_fn(
        store: InfantCareStore, child_id: str, _now: datetime
    ) -> dict[str, Any]:
        event = store.latest_event(child_id, event_types)
        return _event_attributes(event) if event is not None else {}

    return CareSensorDescription(
        key=key,
        value_fn=value_fn,
        attributes_fn=attributes_fn,
        device_class=device_class,
        state_class=state_class,
        native_unit_of_measurement=native_unit_of_measurement,
    )


def _latest_sleep_event(
    store: InfantCareStore, child_id: str
) -> CareEvent | None:
    events = [
        event
        for event in store.get_events(child_id, EVENT_TYPE_SLEEP)
        if event.sleep_start is not None
    ]
    return max(
        events,
        key=lambda event: event.sleep_start or event.timestamp,
        default=None,
    )


def _sleep_state_value(
    store: InfantCareStore, child_id: str, now: datetime
) -> str:
    event = _latest_sleep_event(store, child_id)
    if event is not None and event.is_sleeping_at(now):
        return "sleeping"
    return "awake"


def _sleep_state_attributes(
    store: InfantCareStore, child_id: str, now: datetime
) -> dict[str, Any]:
    event = _latest_sleep_event(store, child_id)
    if event is None:
        return {}
    attributes = _event_attributes(event)
    duration_minutes = event.duration_minutes
    start = event.sleep_start
    if (
        duration_minutes is None
        and start is not None
        and event.is_sleeping_at(now)
    ):
        duration_minutes = int((now - start).total_seconds() // 60)
    if duration_minutes is not None:
        attributes["duration_minutes"] = duration_minutes
    return attributes


def _active_timer_count_value(
    store: InfantCareStore, child_id: str, now: datetime
) -> int:
    return len(store.get_timers(child_id))


def _empty_attributes(
    store: InfantCareStore, child_id: str, now: datetime
) -> dict[str, Any]:
    return {}


SENSOR_DESCRIPTIONS = (
    _event_description(
        "last_diaper",
        (EVENT_TYPE_DIAPER,),
        device_class=SensorDeviceClass.TIMESTAMP,
    ),
    _event_description(
        "last_feeding",
        (
            EVENT_TYPE_BREASTFEEDING,
            EVENT_TYPE_BOTTLE,
            EVENT_TYPE_SOLIDS,
        ),
        device_class=SensorDeviceClass.TIMESTAMP,
    ),
    _event_description(
        "last_medication",
        (EVENT_TYPE_MEDICATION,),
        device_class=SensorDeviceClass.TIMESTAMP,
    ),
    _event_description(
        "last_temperature",
        (EVENT_TYPE_TEMPERATURE,),
        value_field="value",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
    ),
    CareSensorDescription(
        key="current_sleep_state",
        value_fn=_sleep_state_value,
        attributes_fn=_sleep_state_attributes,
        device_class=SensorDeviceClass.ENUM,
        options=("awake", "sleeping"),
        should_poll=True,
    ),
    CareSensorDescription(
        key="active_timer_count",
        value_fn=_active_timer_count_value,
        attributes_fn=_empty_attributes,
    ),
    _event_description(
        "last_weight",
        (EVENT_TYPE_WEIGHT,),
        value_field="value",
        device_class=SensorDeviceClass.WEIGHT,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfMass.KILOGRAMS,
    ),
    _event_description(
        "last_height",
        (EVENT_TYPE_HEIGHT,),
        value_field="value",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfLength.CENTIMETERS,
    ),
)


class InfantCareSensor(SensorEntity):
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(
        self,
        store: InfantCareStore,
        child: ChildProfile,
        description: CareSensorDescription,
    ) -> None:
        self._store = store
        self._child_id = child.id
        self.description = description
        self._attr_should_poll = description.should_poll
        self._attr_unique_id = f"{child.id}_{description.key}"
        self._attr_translation_key = description.key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, child.id)},
            name=child.name,
        )
        self._attr_device_class = description.device_class
        self._attr_state_class = description.state_class
        self._attr_native_unit_of_measurement = (
            description.native_unit_of_measurement
        )
        self._attr_options = (
            list(description.options) if description.options else None
        )

    @property
    def native_value(self) -> Any:
        return self.description.value_fn(
            self._store,
            self._child_id,
            dt_util.utcnow(),
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self.description.attributes_fn(
            self._store,
            self._child_id,
            dt_util.utcnow(),
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            self._store.async_add_listener(self._handle_store_update)
        )

    @callback
    def _handle_store_update(self) -> None:
        self.async_write_ha_state()


@dataclass(frozen=True, slots=True)
class TimerSensorDescription:
    key: str
    device_class: SensorDeviceClass | None = None
    state_class: SensorStateClass | None = None
    native_unit_of_measurement: str | None = None
    options: tuple[str, ...] = ()


TIMER_SENSOR_DESCRIPTIONS = (
    TimerSensorDescription(
        "timer_remaining",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement="s",
    ),
    TimerSensorDescription(
        "timer_end",
        device_class=SensorDeviceClass.TIMESTAMP,
    ),
    TimerSensorDescription(
        "timer_status",
        device_class=SensorDeviceClass.ENUM,
        options=TIMER_STATUSES,
    ),
)


class InfantCareTimerSensor(SensorEntity):
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(
        self,
        store: InfantCareStore,
        timer: CareTimer,
        description: TimerSensorDescription,
    ) -> None:
        self._store = store
        self._timer_id = timer.id
        self._child_id = timer.child_id
        self.description = description
        self._attr_unique_id = f"{timer.id}_{description.key}"
        self._attr_translation_key = description.key
        self._attr_translation_placeholders = {"label": timer.label}
        child = next(
            (
                child
                for child in store.children
                if child.id == timer.child_id
            ),
            None,
        )
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, timer.child_id)},
            name=child.name if child else timer.child_id,
        )
        self._attr_device_class = description.device_class
        self._attr_state_class = description.state_class
        self._attr_native_unit_of_measurement = (
            description.native_unit_of_measurement
        )
        self._attr_options = (
            list(description.options) if description.options else None
        )

    @property
    def _timer(self) -> CareTimer | None:
        return self._store.get_timer(self._timer_id)

    @property
    def available(self) -> bool:
        return self._timer is not None

    @property
    def native_value(self) -> Any:
        timer = self._timer
        if timer is None:
            return None
        if self.description.key == "timer_remaining":
            return timer.remaining_seconds(dt_util.utcnow())
        if self.description.key == "timer_end":
            return timer.end_time
        return timer.status.value

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        timer = self._timer
        if timer is None:
            return {}
        return {
            "child_id": timer.child_id,
            "label": timer.label,
            "duration_seconds": timer.duration_seconds,
            "target": list(timer.target),
            "escalation_target": list(timer.escalation_target),
            "escalation_window_seconds": timer.escalation_window_seconds,
            "escalation_end": (
                timer.escalation_end.isoformat()
                if timer.escalation_end
                else None
            ),
            "paused_remaining_seconds": timer.paused_remaining_seconds,
        }

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            self._store.async_add_listener(self._handle_store_update)
        )

    @callback
    def _handle_store_update(self) -> None:
        self.async_write_ha_state()


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: Callable[[list[Any]], None],
) -> None:
    store = hass.data[DOMAIN][entry.entry_id]
    entities = [
        InfantCareSensor(store, child, description)
        for child in store.children
        for description in SENSOR_DESCRIPTIONS
    ]
    async_add_entities(entities)
    timer_entities: dict[str, list[InfantCareTimerSensor]] = {}

    @callback
    def reconcile_timer_entities() -> None:
        current = {timer.id: timer for timer in store.get_timers()}
        for timer_id, timer in current.items():
            if timer_id not in timer_entities:
                created = [
                    InfantCareTimerSensor(store, timer, description)
                    for description in TIMER_SENSOR_DESCRIPTIONS
                ]
                timer_entities[timer_id] = created
                async_add_entities(created)

        for timer_id in set(timer_entities) - set(current):
            for entity in timer_entities.pop(timer_id):
                hass.async_create_task(entity.async_remove())

    entry.async_on_unload(
        store.async_add_listener(reconcile_timer_entities)
    )
    reconcile_timer_entities()

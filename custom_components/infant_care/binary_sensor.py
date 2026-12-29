from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.util import dt as dt_util

from .alerts import dehydration_since, latest_dehydration_reset
from .const import (
    ALERT_TYPE_DEHYDRATION,
    ALERT_TYPE_FEVER,
    DOMAIN,
    EVENT_TYPE_TEMPERATURE,
)
from .store import ChildProfile, InfantCareStore


class InfantCareAlertBinarySensor(BinarySensorEntity):
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(
        self,
        store: InfantCareStore,
        child: ChildProfile,
        alert_type: str,
    ) -> None:
        self._store = store
        self._child_id = child.id
        self._alert_type = alert_type
        self._attr_unique_id = f"{child.id}_{alert_type}_alert"
        self._attr_translation_key = f"{alert_type}_alert"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, child.id)},
            name=child.name,
        )

    @property
    def _child(self) -> ChildProfile | None:
        return next(
            (
                child
                for child in self._store.children
                if child.id == self._child_id
            ),
            None,
        )

    @property
    def available(self) -> bool:
        if self._child is None:
            return False
        return (
            self._alert_type == ALERT_TYPE_FEVER
            or self._store.get_alert_state(self._child_id) is not None
        )

    @property
    def is_on(self) -> bool:
        child = self._child
        if child is None:
            return False
        if self._alert_type == ALERT_TYPE_FEVER:
            event = self._store.latest_event(
                child.id,
                (EVENT_TYPE_TEMPERATURE,),
            )
            return event is not None and float(
                event.fields["value"]
            ) >= child.fever_threshold

        state = self._store.get_alert_state(child.id)
        if state is None:
            return False
        since = dehydration_since(self._store, state)
        return dt_util.utcnow() >= since + timedelta(
            hours=child.dehydration_window
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        child = self._child
        if child is None:
            return {}
        if self._alert_type == ALERT_TYPE_FEVER:
            event = self._store.latest_event(
                child.id,
                (EVENT_TYPE_TEMPERATURE,),
            )
            attributes: dict[str, Any] = {
                "threshold": child.fever_threshold,
                "alert_targets": list(child.alert_targets),
            }
            if event is not None:
                attributes.update(
                    {
                        "event_id": event.id,
                        "value": event.fields.get("value"),
                        "site": event.fields.get("site"),
                        "timestamp": event.timestamp.isoformat(),
                    }
                )
            return attributes

        state = self._store.get_alert_state(child.id)
        if state is None:
            return {}
        since = dehydration_since(self._store, state)
        latest_reset = latest_dehydration_reset(self._store, child.id)
        return {
            "window_hours": child.dehydration_window,
            "since": since.isoformat(),
            "origin": state.origin.isoformat(),
            "last_reset_event_id": (
                latest_reset.id if latest_reset else None
            ),
            "alert_targets": list(child.alert_targets),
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
    async_add_entities([
        InfantCareAlertBinarySensor(store, child, alert_type)
        for child in store.children
        for alert_type in (ALERT_TYPE_FEVER, ALERT_TYPE_DEHYDRATION)
    ])

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import uuid4

import voluptuous as vol

from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util

from .alerts import get_alert_manager
from .const import (
    BREASTFEEDING_SIDES,
    CONF_CAREGIVER,
    CONF_CHILD_ID,
    CONF_COMMENT,
    CONF_EVENT_ID,
    CONF_EVENT_TYPE,
    CONF_FIELDS,
    CONF_TIMESTAMP,
    DEFAULT_CAREGIVER,
    DIAPER_STATES,
    DOMAIN,
    EVENT_CARE_EVENT_LOGGED,
    EVENT_TYPE_BREASTFEEDING,
    EVENT_TYPE_BOTTLE,
    EVENT_TYPE_DIAPER,
    EVENT_TYPE_HEIGHT,
    EVENT_TYPE_MEDICATION,
    EVENT_TYPE_SLEEP,
    EVENT_TYPE_SOLIDS,
    EVENT_TYPE_TEMPERATURE,
    EVENT_TYPE_WEIGHT,
    EVENT_TYPES,
    SERVICE_DELETE_EVENT,
    SERVICE_LOG_EVENT,
    SERVICE_UPDATE_EVENT,
    TEMPERATURE_SITES,
)
from .store import (
    CareEvent,
    ChildNotFoundError,
    EventNotFoundError,
    InfantCareStore,
)

ServiceHandler = Callable[[ServiceCall], Awaitable[None]]

_NON_EMPTY_STRING = vol.All(cv.string, vol.Length(min=1))
_NON_NEGATIVE_FLOAT = vol.All(vol.Coerce(float), vol.Range(min=0))
_POSITIVE_INT = vol.All(vol.Coerce(int), vol.Range(min=1))

EVENT_FIELD_SCHEMAS = {
    EVENT_TYPE_DIAPER: vol.Schema(
        {vol.Required("state"): vol.In(DIAPER_STATES)}
    ),
    EVENT_TYPE_TEMPERATURE: vol.Schema(
        {
            vol.Required("value"): vol.Coerce(float),
            vol.Required("site"): vol.In(TEMPERATURE_SITES),
        }
    ),
    EVENT_TYPE_WEIGHT: vol.Schema(
        {vol.Required("value"): _NON_NEGATIVE_FLOAT}
    ),
    EVENT_TYPE_HEIGHT: vol.Schema(
        {vol.Required("value"): _NON_NEGATIVE_FLOAT}
    ),
    EVENT_TYPE_MEDICATION: vol.Schema(
        {
            vol.Required("name"): _NON_EMPTY_STRING,
            vol.Required("dosage"): _NON_EMPTY_STRING,
        }
    ),
    EVENT_TYPE_BREASTFEEDING: vol.Schema(
        {
            vol.Required("side"): vol.In(BREASTFEEDING_SIDES),
            vol.Required("duration_minutes"): _POSITIVE_INT,
        }
    ),
    EVENT_TYPE_BOTTLE: vol.Schema(
        {vol.Required("amount"): _NON_NEGATIVE_FLOAT}
    ),
    EVENT_TYPE_SOLIDS: vol.Schema(
        {vol.Required("food"): _NON_EMPTY_STRING}
    ),
    EVENT_TYPE_SLEEP: vol.Schema(
        {
            vol.Required("start"): cv.datetime,
            vol.Optional("end"): vol.Any(None, cv.datetime),
        }
    ),
}

LOG_EVENT_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_CHILD_ID): cv.string,
        vol.Required(CONF_EVENT_TYPE): vol.In(EVENT_TYPES),
        vol.Required(CONF_FIELDS): dict,
        vol.Optional(CONF_CAREGIVER): cv.string,
        vol.Optional(CONF_COMMENT): vol.Any(None, cv.string),
        vol.Optional(CONF_TIMESTAMP): cv.datetime,
    }
)

UPDATE_EVENT_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_EVENT_ID): cv.string,
        vol.Optional(CONF_CHILD_ID): cv.string,
        vol.Optional(CONF_EVENT_TYPE): vol.In(EVENT_TYPES),
        vol.Optional(CONF_FIELDS): dict,
        vol.Optional(CONF_CAREGIVER): cv.string,
        vol.Optional(CONF_COMMENT): vol.Any(None, cv.string),
        vol.Optional(CONF_TIMESTAMP): cv.datetime,
    }
)

DELETE_EVENT_SCHEMA = vol.Schema(
    {vol.Required(CONF_EVENT_ID): cv.string}
)


@dataclass(frozen=True, slots=True)
class ServiceDefinition:
    name: str
    handler: ServiceHandler
    schema: vol.Schema | None = None


def _service_error(translation_key: str) -> HomeAssistantError:
    return HomeAssistantError(
        translation_domain=DOMAIN,
        translation_key=translation_key,
    )


def get_store(hass: HomeAssistant) -> InfantCareStore:
    domain_data = hass.data.get(DOMAIN, {})
    if not domain_data:
        raise _service_error("not_loaded")
    return next(iter(domain_data.values()))


def as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        value = value.replace(tzinfo=dt_util.get_default_time_zone())
    return dt_util.as_utc(value)


def _validate_fields(
    event_type: str, fields: dict[str, Any]
) -> dict[str, Any]:
    try:
        validated = EVENT_FIELD_SCHEMAS[event_type](dict(fields))
    except (KeyError, vol.Invalid) as error:
        raise _service_error("invalid_event_fields") from error

    if event_type == EVENT_TYPE_SLEEP:
        start = as_utc(validated["start"])
        end_value = validated.get("end")
        end = as_utc(end_value) if end_value is not None else None
        if end is not None and end <= start:
            raise _service_error("invalid_sleep_range")
        validated["start"] = start.isoformat()
        if end is not None:
            validated["end"] = end.isoformat()

    return validated


async def _default_caregiver(call: ServiceCall) -> str:
    user_id = call.context.user_id
    if user_id is None:
        return DEFAULT_CAREGIVER
    user = await call.hass.auth.async_get_user(user_id)
    if user is not None and user.name:
        return user.name
    return user_id


async def async_handle_log_event(call: ServiceCall) -> None:
    store = get_store(call.hass)
    child_id = str(call.data[CONF_CHILD_ID])
    if await store.async_get_child(child_id) is None:
        raise _service_error("unknown_child")

    event_type = str(call.data[CONF_EVENT_TYPE])
    fields = _validate_fields(event_type, call.data[CONF_FIELDS])
    timestamp_value = call.data.get(CONF_TIMESTAMP)
    timestamp = as_utc(
        timestamp_value if timestamp_value is not None else dt_util.utcnow()
    )
    comment = call.data.get(CONF_COMMENT)
    caregiver = call.data.get(CONF_CAREGIVER)
    if not caregiver:
        caregiver = await _default_caregiver(call)
    event = CareEvent(
        id=uuid4().hex,
        child_id=child_id,
        event_type=event_type,
        timestamp=timestamp,
        caregiver=str(caregiver),
        fields=fields,
        comment=str(comment) if comment is not None else None,
    )
    try:
        await store.async_add_event(event)
    except ChildNotFoundError as error:
        raise _service_error("unknown_child") from error

    call.hass.bus.async_fire(EVENT_CARE_EVENT_LOGGED, event.to_dict())
    await get_alert_manager(call.hass).async_evaluate(
        dt_util.utcnow(),
        fever_event=event,
    )


async def async_handle_update_event(call: ServiceCall) -> None:
    store = get_store(call.hass)
    event_id = str(call.data[CONF_EVENT_ID])
    existing = store.get_event(event_id)
    if existing is None:
        raise _service_error("event_not_found")

    child_id = str(call.data.get(CONF_CHILD_ID, existing.child_id))
    if await store.async_get_child(child_id) is None:
        raise _service_error("unknown_child")

    event_type = str(call.data.get(CONF_EVENT_TYPE, existing.event_type))
    fields = _validate_fields(
        event_type,
        call.data.get(CONF_FIELDS, existing.fields),
    )
    timestamp = as_utc(call.data.get(CONF_TIMESTAMP, existing.timestamp))
    comment = (
        call.data[CONF_COMMENT]
        if CONF_COMMENT in call.data
        else existing.comment
    )
    updated = CareEvent(
        id=existing.id,
        child_id=child_id,
        event_type=event_type,
        timestamp=timestamp,
        caregiver=str(call.data.get(CONF_CAREGIVER, existing.caregiver)),
        fields=fields,
        comment=str(comment) if comment is not None else None,
    )
    try:
        await store.async_update_event(updated)
    except ChildNotFoundError as error:
        raise _service_error("unknown_child") from error
    except EventNotFoundError as error:
        raise _service_error("event_not_found") from error

    await get_alert_manager(call.hass).async_evaluate(dt_util.utcnow())


async def async_handle_delete_event(call: ServiceCall) -> None:
    store = get_store(call.hass)
    try:
        await store.async_delete_event(str(call.data[CONF_EVENT_ID]))
    except EventNotFoundError as error:
        raise _service_error("event_not_found") from error

    await get_alert_manager(call.hass).async_evaluate(dt_util.utcnow())


SERVICE_DEFINITIONS: tuple[ServiceDefinition, ...] = (
    ServiceDefinition(SERVICE_LOG_EVENT, async_handle_log_event, LOG_EVENT_SCHEMA),
    ServiceDefinition(
        SERVICE_UPDATE_EVENT,
        async_handle_update_event,
        UPDATE_EVENT_SCHEMA,
    ),
    ServiceDefinition(
        SERVICE_DELETE_EVENT,
        async_handle_delete_event,
        DELETE_EVENT_SCHEMA,
    ),
)


@callback
def async_register_services(hass: HomeAssistant) -> None:
    for definition in SERVICE_DEFINITIONS:
        hass.services.async_register(
            DOMAIN,
            definition.name,
            definition.handler,
            schema=definition.schema,
        )


@callback
def async_unregister_services(hass: HomeAssistant) -> None:
    for definition in SERVICE_DEFINITIONS:
        if hass.services.has_service(DOMAIN, definition.name):
            hass.services.async_remove(DOMAIN, definition.name)

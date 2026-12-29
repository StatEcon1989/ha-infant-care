from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv

from .const import (
    CONF_CHILD_ID,
    CONF_EVENT_FILTER,
    EVENT_TYPES,
    WS_TYPE_CONFIG_GET,
    WS_TYPE_EVENTS_LIST,
)
from .services import as_utc, get_store


@callback
@websocket_api.websocket_command(
    {vol.Required("type"): WS_TYPE_CONFIG_GET}
)
def websocket_get_config(hass: HomeAssistant, connection: Any, msg: dict) -> None:
    store = get_store(hass)
    connection.send_result(
        msg["id"],
        {
            "language": store.language,
            "children": [child.to_dict() for child in store.children],
        },
    )


@callback
@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_TYPE_EVENTS_LIST,
        vol.Optional(CONF_CHILD_ID): cv.string,
        vol.Optional(CONF_EVENT_FILTER): vol.In(EVENT_TYPES),
        vol.Optional("start"): cv.datetime,
        vol.Optional("end"): cv.datetime,
    }
)
def websocket_list_events(
    hass: HomeAssistant, connection: Any, msg: dict
) -> None:
    store = get_store(hass)
    start = msg.get("start")
    end = msg.get("end")
    events = store.get_events(
        child_id=msg.get(CONF_CHILD_ID),
        event_type=msg.get(CONF_EVENT_FILTER),
        start=as_utc(start) if start is not None else None,
        end=as_utc(end) if end is not None else None,
    )
    connection.send_result(
        msg["id"],
        [event.to_dict() for event in events],
    )


@callback
def async_register_websocket_commands(hass: HomeAssistant) -> None:
    websocket_api.async_register_command(hass, websocket_get_config)
    websocket_api.async_register_command(hass, websocket_list_events)

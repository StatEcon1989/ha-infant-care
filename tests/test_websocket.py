from datetime import date, datetime, timezone

import pytest

from homeassistant.exceptions import HomeAssistantError

from custom_components.infant_care import (
    async_setup,
    async_setup_entry,
    async_unload_entry,
)
from custom_components.infant_care.const import (
    DOMAIN,
    EVENT_TYPE_BOTTLE,
    EVENT_TYPE_DIAPER,
    WS_TYPE_CONFIG_GET,
    WS_TYPE_EVENTS_LIST,
)
from custom_components.infant_care.store import CareEvent, ChildProfile


class FakeConnection:
    def __init__(self) -> None:
        self.results = []

    def send_result(self, msg_id, result=None) -> None:
        self.results.append((msg_id, result))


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


async def _setup(hass, config_entry):
    await async_setup(hass, {})
    await async_setup_entry(hass, config_entry)
    store = hass.data[DOMAIN][config_entry.entry_id]
    for child_id in ("child-1", "child-2"):
        await store.async_add_child(
            ChildProfile(
                id=child_id,
                name=child_id,
                date_of_birth=date(2025, 1, 1),
            )
        )
    for event in (
        _event("first", "child-1", EVENT_TYPE_DIAPER, 10),
        _event("bottle", "child-1", EVENT_TYPE_BOTTLE, 11),
        _event("last", "child-1", EVENT_TYPE_DIAPER, 12),
        _event("other", "child-2", EVENT_TYPE_DIAPER, 12),
    ):
        await store.async_add_event(event)
    return store


def _call(hass, command_type: str, connection: FakeConnection, **data):
    handler, schema = hass.websocket_commands[command_type]
    message = schema({"id": 7, "type": command_type, **data})
    handler(hass, connection, message)


async def test_websocket_config_and_event_history(hass, config_entry) -> None:
    await _setup(hass, config_entry)
    connection = FakeConnection()

    _call(hass, WS_TYPE_CONFIG_GET, connection)
    msg_id, config = connection.results[-1]
    assert msg_id == 7
    assert config["language"] == "de"
    assert [child["id"] for child in config["children"]] == [
        "child-1",
        "child-2",
    ]

    _call(hass, WS_TYPE_EVENTS_LIST, connection, child_id="child-1")
    events = connection.results[-1][1]
    assert [event["id"] for event in events] == ["first", "bottle", "last"]

    _call(hass, WS_TYPE_EVENTS_LIST, connection, child_id="child-2")
    other_child_events = connection.results[-1][1]
    assert [event["id"] for event in other_child_events] == ["other"]
    assert other_child_events[0]["child_id"] == "child-2"

    _call(
        hass,
        WS_TYPE_EVENTS_LIST,
        connection,
        child_id="child-1",
        event_type=EVENT_TYPE_DIAPER,
        start="2025-01-02T10:30:00+00:00",
        end="2025-01-02T12:30:00+00:00",
    )
    filtered = connection.results[-1][1]
    assert [event["id"] for event in filtered] == ["last"]


async def test_websocket_reports_unloaded_integration(hass, config_entry) -> None:
    await _setup(hass, config_entry)
    await async_unload_entry(hass, config_entry)
    connection = FakeConnection()

    with pytest.raises(HomeAssistantError) as error:
        _call(hass, WS_TYPE_CONFIG_GET, connection)

    assert error.value.translation_key == "not_loaded"

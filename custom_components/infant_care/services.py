from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import voluptuous as vol

from homeassistant.core import HomeAssistant, ServiceCall, callback

from .const import DOMAIN

ServiceHandler = Callable[[ServiceCall], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class ServiceDefinition:
    name: str
    handler: ServiceHandler
    schema: vol.Schema | None = None


SERVICE_DEFINITIONS: tuple[ServiceDefinition, ...] = ()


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

"""Actions behind the follow card. They work in automations too."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
import voluptuous as vol

from .callsign import guess_kind
from .const import DOMAIN, FIND_REGISTRATION, LONGEST_MINUTES
from .coordinator import FollowCoordinator

FOLLOW_SCHEMA = vol.Schema(
    {
        vol.Required("flight"): cv.string,
        vol.Optional("minutes"): vol.All(vol.Coerce(int), vol.Range(min=1, max=LONGEST_MINUTES)),
    }
)


def _coordinator(hass: HomeAssistant) -> FollowCoordinator:
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED:
            return entry.runtime_data.follow
    raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_loaded")


@callback
def async_register_services(hass: HomeAssistant) -> None:
    """Register follow and stop_following."""

    async def follow(call: ServiceCall) -> None:
        coordinator = _coordinator(hass)
        find_by, query = guess_kind(call.data["flight"])
        if not 2 <= len(query) <= 10:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="invalid_flight")
        if find_by == FIND_REGISTRATION and coordinator.is_opensky:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="registration_not_supported")
        await coordinator.async_follow(query, find_by, call.data.get("minutes"))

    async def stop(call: ServiceCall) -> None:
        await _coordinator(hass).async_stop()

    hass.services.async_register(DOMAIN, "follow", follow, FOLLOW_SCHEMA)
    hass.services.async_register(DOMAIN, "stop_following", stop, vol.Schema({}))

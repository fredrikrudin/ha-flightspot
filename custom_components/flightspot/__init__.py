"""FlightSpot: flights over an area, or one flight, on a map."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

from homeassistant.components import websocket_api
from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration
import voluptuous as vol

from .api import create_client
from .const import DOMAIN, SUBENTRY_AREA
from .coordinator import (
    VIEWERS,
    AreaCoordinator,
    FlightCoordinator,
    FlightSpotConfigEntry,
    FlightSpotData,
    FollowCoordinator,
    use_routes,
)
from .routes import RouteLookup
from .services import async_register_services

PLATFORMS = [Platform.DEVICE_TRACKER, Platform.SENSOR, Platform.SWITCH]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the card and the message it sends while it is open."""
    version = (await async_get_integration(hass, DOMAIN)).version
    # The version is in the path, so an update is never mixed with cached files
    hass.data[VIEWERS] = Counter()
    base = f"/{DOMAIN}_static/{version}"
    await hass.http.async_register_static_paths([StaticPathConfig(base, str(Path(__file__).parent / "www"), True)])
    add_extra_js_url(hass, f"{base}/flightspot-card.js")
    websocket_api.async_register_command(hass, ws_viewing)
    async_register_services(hass)
    return True


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/viewing", vol.Required("entity_ids"): [cv.entity_id]}
)
@callback
def ws_viewing(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """A subscription that lasts as long as a map is on screen."""
    registry = er.async_get(hass)
    viewers = hass.data[VIEWERS]
    wanted = {
        entity.config_subentry_id
        for entity_id in msg["entity_ids"]
        if (entity := registry.async_get(entity_id)) and entity.platform == DOMAIN
    }

    @callback
    def change(step: int) -> None:
        # Counted per area and flight, so the count survives a reload of the integration
        for subentry_id in wanted:
            viewers[subentry_id] += step
        for entry in hass.config_entries.async_entries(DOMAIN):
            if entry.state is ConfigEntryState.LOADED:
                for subentry_id, coordinator in entry.runtime_data.coordinators.items():
                    if subentry_id in wanted:
                        coordinator.async_viewers_changed()

    @callback
    def closed() -> None:
        change(-1)

    connection.subscriptions[msg["id"]] = closed
    connection.send_result(msg["id"])
    change(1)


async def async_setup_entry(hass: HomeAssistant, entry: FlightSpotConfigEntry) -> bool:
    """Set up the source and every area and flight."""
    session = async_get_clientsession(hass)
    entry.runtime_data = data = FlightSpotData(
        client=create_client(session, entry.data), routes=RouteLookup(session) if use_routes(entry) else None
    )
    for subentry_id, subentry in entry.subentries.items():
        kind = AreaCoordinator if subentry.subentry_type == SUBENTRY_AREA else FlightCoordinator
        data.coordinators[subentry_id] = kind(hass, entry, subentry)
    data.follow = FollowCoordinator(hass, entry)
    # The first update runs when the switch has restored its position, see switch.py
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await data.follow.async_restore()
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: FlightSpotConfigEntry) -> None:
    """Settings, areas or flights were changed."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: FlightSpotConfigEntry) -> bool:
    """Unload."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

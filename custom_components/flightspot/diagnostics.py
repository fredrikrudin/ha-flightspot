"""Diagnostics without keys or positions of the home."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import CONF_API_KEY, CONF_CLIENT_ID, CONF_CLIENT_SECRET
from .coordinator import FlightSpotConfigEntry


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: FlightSpotConfigEntry) -> dict[str, Any]:
    """What is needed to find a fault."""
    secret = {CONF_API_KEY, CONF_CLIENT_ID, CONF_CLIENT_SECRET, "location"}
    return {
        "source": async_redact_data(dict(entry.data), secret),
        "settings": dict(entry.options),
        "items": [
            {
                "type": c.subentry.subentry_type,
                "data": async_redact_data(dict(c.subentry.data), secret),
                "enabled": c.enabled,
                "open_maps": c.viewers,
                "paused": c.paused_reason(),
                "interval_s": c.update_interval.total_seconds() if c.update_interval else None,
                "last_update_ok": c.last_update_success,
                "last_error": str(c.last_exception) if c.last_exception else None,
                "flights": len(c.data.flights) if c.data else None,
            }
            for c in entry.runtime_data.coordinators.values()
        ],
    }

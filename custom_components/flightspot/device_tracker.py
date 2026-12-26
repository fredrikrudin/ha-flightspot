"""The position of a specified flight."""

from __future__ import annotations

from typing import Any

from homeassistant.components.device_tracker import SourceType
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

try:
    from homeassistant.components.device_tracker import TrackerEntity
except ImportError:  # older Home Assistant
    from homeassistant.components.device_tracker.config_entry import TrackerEntity

from .coordinator import FlightCoordinator, FlightSpotConfigEntry
from .entity import FlightSpotEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: FlightSpotConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """One tracker per flight."""
    for subentry_id, coordinator in entry.runtime_data.coordinators.items():
        if isinstance(coordinator, FlightCoordinator):
            async_add_entities([FlightTracker(coordinator, "position")], config_subentry_id=subentry_id)


class FlightTracker(FlightSpotEntity[FlightCoordinator], TrackerEntity):
    """Works with Home Assistant's own map too."""

    _attr_name = None
    _attr_source_type = SourceType.GPS
    _unrecorded_attributes = frozenset({"flights", "source", "source_url", "flightspot"})

    @property
    def _flight(self) -> dict[str, Any] | None:
        data = self.coordinator.data
        return data.flights[0] if data and data.flights else None

    @property
    def latitude(self) -> float | None:
        return self._flight["latitude"] if self._flight else None

    @property
    def longitude(self) -> float | None:
        return self._flight["longitude"] if self._flight else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data
        return {
            "flightspot": "flight",
            "flights": data.flights if data else [],
            "visible": bool(data and data.visible),
            "paused": data.paused if data else None,
            **self.source_attributes(),
        }

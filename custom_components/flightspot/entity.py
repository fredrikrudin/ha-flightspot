"""Base entity."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_SOURCE, DOMAIN, FOLLOW_ID, SOURCES, SUBENTRY_AREA
from .coordinator import FlightSpotCoordinator


class FlightSpotEntity[T: FlightSpotCoordinator](CoordinatorEntity[T]):
    """An entity for an area or a flight."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: T, key: str) -> None:
        super().__init__(coordinator)
        subentry = coordinator.subentry
        self.source = SOURCES[coordinator.config_entry.data[CONF_SOURCE]]
        self._attr_translation_key = key
        self._attr_unique_id = f"{subentry.subentry_id}_{key}"
        self._attr_attribution = f"Data: {self.source.name}, {self.source.url}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, subentry.subentry_id)},
            manufacturer="FlightSpot",
            model="Area" if subentry.subentry_type == SUBENTRY_AREA else "Flight",
            entry_type=DeviceEntryType.SERVICE,
        )
        if subentry.subentry_id == FOLLOW_ID:
            self._attr_device_info["translation_key"] = FOLLOW_ID
        else:
            self._attr_device_info["name"] = subentry.title

    def source_attributes(self) -> dict[str, str]:
        """For the credit line on the map."""
        return {"source": self.source.name, "source_url": self.source.url}

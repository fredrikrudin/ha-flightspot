"""Sensors for areas and flights."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfLength, UnitOfSpeed
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import IDLE, SUBENTRY_AREA
from .coordinator import AreaCoordinator, FlightCoordinator, FlightSpotConfigEntry
from .entity import FlightSpotEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: FlightSpotConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the sensors."""
    for subentry_id, coordinator in entry.runtime_data.coordinators.items():
        entities: list[SensorEntity]
        if coordinator.subentry.subentry_type == SUBENTRY_AREA:
            entities = [AreaCount(coordinator, "flights_in_area"), AreaClosest(coordinator, "closest_flight")]
        else:
            entities = [FlightStatus(coordinator, "status"), *(FlightValue(coordinator, d) for d in VALUES)]
        async_add_entities(entities, config_subentry_id=subentry_id)
    follow = entry.runtime_data.follow
    async_add_entities([FlightStatus(follow, "status"), *(FlightValue(follow, d) for d in VALUES)])


class AreaCount(FlightSpotEntity[AreaCoordinator], SensorEntity):
    """Number of flights, with the flights as an attribute."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset(
        {"flights", "source", "source_url", "flightspot", "center_latitude", "center_longitude", "radius_km"}
    )

    @property
    def native_value(self) -> int | None:
        data = self.coordinator.data
        return None if not data or data.paused else len(data.flights)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data
        # center_* and not latitude/longitude, or Home Assistant's own map would show the sensor
        return {
            "flightspot": "area",
            "flights": data.flights if data else [],
            "paused": data.paused if data else None,
            "center_latitude": self.coordinator.latitude,
            "center_longitude": self.coordinator.longitude,
            "radius_km": self.coordinator.radius_km,
            **self.source_attributes(),
        }


class AreaClosest(FlightSpotEntity[AreaCoordinator], SensorEntity):
    """The flight closest to the middle of the area."""

    @property
    def _flight(self) -> dict[str, Any] | None:
        data = self.coordinator.data
        return data.flights[0] if data and data.flights else None

    @property
    def native_value(self) -> str | None:
        flight = self._flight
        return (flight["callsign"] or flight["registration"] or flight["icao24"]) if flight else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        flight = self._flight
        if not flight:
            return {}
        # The position is left out for the same reason as above
        return {k: v for k, v in flight.items() if k not in ("trail", "latitude", "longitude", "age")}


class FlightStatus(FlightSpotEntity[FlightCoordinator], SensorEntity):
    """In the air, on the ground, not visible or paused."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["airborne", "on_ground", "not_visible", "paused", "idle"]

    @property
    def native_value(self) -> str | None:
        data = self.coordinator.data
        if not data:
            return None
        if data.paused:
            return IDLE if data.paused == IDLE else "paused"
        if not data.visible:
            return "not_visible"
        return "on_ground" if data.flights[0]["on_ground"] else "airborne"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data
        flight = data.flights[0] if data and data.flights else {}
        keys = ("callsign", "registration", "type", "type_name", "icao24", "route", "squawk", "emergency")
        return {"searching_for": self.coordinator.values} | {k: flight.get(k) for k in keys}


@dataclass(frozen=True, kw_only=True)
class ValueDescription(SensorEntityDescription):
    """A value from the flight."""

    value: Callable[[dict[str, Any]], float | None]


VALUES = (
    ValueDescription(
        key="altitude",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.METERS,
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda f: f["altitude"],
    ),
    ValueDescription(
        key="speed",
        device_class=SensorDeviceClass.SPEED,
        native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda f: f["speed"],
    ),
    ValueDescription(
        key="distance",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda f: f["distance"],
    ),
)


class FlightValue(FlightSpotEntity[FlightCoordinator], SensorEntity):
    """Altitude, speed or distance from home, while the flight is visible."""

    entity_description: ValueDescription

    def __init__(self, coordinator: FlightCoordinator, description: ValueDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float | None:
        data = self.coordinator.data
        return self.entity_description.value(data.flights[0]) if data and data.visible else None

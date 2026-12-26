"""The Follow switch."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import STATE_OFF
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .coordinator import FlightSpotConfigEntry
from .entity import FlightSpotEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: FlightSpotConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """One switch per area and flight."""
    for subentry_id, coordinator in entry.runtime_data.coordinators.items():
        async_add_entities([FollowSwitch(coordinator, "follow")], config_subentry_id=subentry_id)


class FollowSwitch(FlightSpotEntity, SwitchEntity, RestoreEntity):
    """Off = no requests at all. On = as chosen in the settings."""

    async def async_added_to_hass(self) -> None:
        """Restore the position, then start."""
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) and last.state == STATE_OFF:
            self.coordinator.enabled = False
        self.coordinator.config_entry.async_create_background_task(
            self.hass, self.coordinator.async_refresh(), f"flightspot first update {self.coordinator.name}"
        )

    @property
    def available(self) -> bool:
        """Also when the source is down."""
        return True

    @property
    def is_on(self) -> bool:
        return self.coordinator.enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Follow."""
        await self.coordinator.async_set_enabled(True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop following."""
        await self.coordinator.async_set_enabled(False)
        self.async_write_ha_state()

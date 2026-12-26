"""Updates for one area or one flight."""

from __future__ import annotations

from collections import Counter, deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import logging
from math import ceil
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.const import CONF_LATITUDE, CONF_LOCATION, CONF_LONGITUDE, CONF_RADIUS
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from . import schedule
from .api import Aircraft, AuthError, Client, FlightSpotError, RateLimitedError
from .callsign import candidates, clean
from .const import (
    CONF_FIND_BY,
    CONF_GROUND,
    CONF_INTERVAL,
    CONF_QUERY,
    CONF_ROUTES,
    CONF_SOURCE,
    DEFAULT_INTERVAL,
    DOMAIN,
    EVENT_ENTRY,
    EVENT_EXIT,
    FIND_CALLSIGN,
    FIND_ICAO24,
    FOLLOW_MAP,
    FOLLOW_TIMES,
    OPENSKY,
    PAUSED_INTERVAL,
    SEARCH_INTERVAL,
    SEARCH_INTERVAL_OPENSKY,
)
from .geo import bearing, distance_km
from .routes import RouteLookup

_LOGGER = logging.getLogger(__name__)

GONE_AFTER = 60  # seconds without a position before a flight has left the area
KEEP_LAST_POSITION = 1800  # seconds a lost flight stays on the map
GRACE = 120  # seconds of failed updates before the entities become unavailable
DAY = 86400
VIEWERS: HassKey[Counter[str]] = HassKey(f"{DOMAIN}_viewers")


@dataclass
class FlightSpotData:
    """Shared by everything in the integration."""

    client: Client
    routes: RouteLookup | None
    coordinators: dict[str, FlightSpotCoordinator] = field(default_factory=dict)


type FlightSpotConfigEntry = ConfigEntry[FlightSpotData]


@dataclass
class Result:
    """What the entities show."""

    paused: str | None = None  # why it isn't following: switch, times or map_open
    flights: list[Aircraft] = field(default_factory=list)
    visible: bool = False  # flight only
    last_seen: datetime | None = None  # flight only


class FlightSpotCoordinator(DataUpdateCoordinator[Result]):
    """Base: when to follow, how often, trails and errors."""

    config_entry: FlightSpotConfigEntry
    trail_length = 20

    def __init__(self, hass: HomeAssistant, entry: FlightSpotConfigEntry, subentry: ConfigSubentry) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=subentry.title, always_update=False)
        self.subentry = subentry
        self.shared = entry.runtime_data
        self.interval = int(subentry.data.get(CONF_INTERVAL, DEFAULT_INTERVAL))
        self.rule = schedule.effective(subentry.data, entry.options)
        self.enabled = True  # the Follow switch
        self.is_opensky = entry.data[CONF_SOURCE] == OPENSKY
        self._trails: dict[str, deque[list[float]]] = {}
        self._last_success = 0.0

    # -- when to follow --------------------------------------------------------------------------

    def paused_reason(self) -> str | None:
        """None while following."""
        if not self.enabled:
            return "switch"
        mode = schedule.mode(self.rule)
        if mode == FOLLOW_TIMES and not schedule.within_times(self.rule, dt_util.now()):
            return FOLLOW_TIMES
        if mode == FOLLOW_MAP and not self.viewers:
            return FOLLOW_MAP
        return None

    async def async_set_enabled(self, enabled: bool) -> None:
        """The Follow switch was turned on or off."""
        self.enabled = enabled
        await self.async_refresh()

    @property
    def viewers(self) -> int:
        """Open maps that show this area or flight."""
        return self.hass.data[VIEWERS][self.subentry.subentry_id]

    @callback
    def async_viewers_changed(self) -> None:
        """A map was opened or closed: start or stop at once."""
        if self.data and self.data.paused != self.paused_reason():
            self.config_entry.async_create_task(self.hass, self.async_refresh())

    # -- how often -------------------------------------------------------------------------------

    def cost(self) -> int:
        """Credits for the next update."""
        return 1

    def wanted_interval(self) -> int:
        """Seconds to the next update, before the source's daily limit."""
        return self.interval

    def _set_interval(self) -> None:
        if self.paused_reason():
            self.update_interval = timedelta(seconds=PAUSED_INTERVAL)
            return
        seconds = self.wanted_interval()
        if quota := self.shared.client.daily_quota:
            sharing = sum(not c.paused_reason() for c in self.shared.coordinators.values()) or 1
            seconds = max(seconds, ceil(DAY * 1.05 * self.cost() * sharing / quota))
        self.update_interval = timedelta(seconds=seconds)

    # -- updates ---------------------------------------------------------------------------------

    async def _async_update_data(self) -> Result:
        if reason := self.paused_reason():
            self._trails.clear()
            self.reset()
            self._set_interval()
            return Result(paused=reason)
        try:
            result = await self.async_fetch()
        except AuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except FlightSpotError as err:
            self._set_interval()
            if isinstance(err, RateLimitedError):
                self.update_interval = max(self.update_interval, timedelta(seconds=err.retry_after))
            # One missed update is normal, no need to blank the map
            if self.data and not self.data.paused and time.monotonic() - self._last_success < GRACE:
                _LOGGER.debug("%s: %s", self.name, err)
                return self.data
            raise UpdateFailed(str(err)) from err
        self._last_success = time.monotonic()
        self._set_interval()
        return result

    async def async_fetch(self) -> Result:
        """Fetch from the source."""
        raise NotImplementedError

    def reset(self) -> None:
        """Forget what was seen, after a pause."""

    async def _complete(self, flights: list[Aircraft], lat: float, lon: float) -> None:
        """Distance, direction, trail and route."""
        for flight in flights:
            here = [flight["latitude"], flight["longitude"]]
            flight["distance"] = round(distance_km(lat, lon, *here), 1)
            flight["bearing"] = round(bearing(lat, lon, *here))
            flight["route"] = None
            trail = self._trails.setdefault(flight["icao24"], deque(maxlen=self.trail_length))
            if not trail or trail[-1] != here:
                trail.append(here)
            flight["trail"] = list(trail)
        if self.shared.routes:
            await self.shared.routes.async_add(flights)


class AreaCoordinator(FlightSpotCoordinator):
    """All flights inside a circle."""

    def __init__(self, hass: HomeAssistant, entry: FlightSpotConfigEntry, subentry: ConfigSubentry) -> None:
        super().__init__(hass, entry, subentry)
        location = subentry.data[CONF_LOCATION]
        self.latitude: float = location[CONF_LATITUDE]
        self.longitude: float = location[CONF_LONGITUDE]
        self.radius_km: float = location[CONF_RADIUS] / 1000
        self._inside: dict[str, tuple[float, Aircraft]] = {}
        self._started = False

    def cost(self) -> int:
        return self.shared.client.area_cost(self.latitude, self.longitude, self.radius_km)

    def reset(self) -> None:
        self._inside.clear()
        self._started = False

    async def async_fetch(self) -> Result:
        flights = await self.shared.client.async_area(self.latitude, self.longitude, self.radius_km)
        if not self.subentry.data.get(CONF_GROUND, False):
            flights = [f for f in flights if not f["on_ground"]]
        await self._complete(flights, self.latitude, self.longitude)
        flights.sort(key=lambda f: f["distance"])
        self._fire_events(flights)
        return Result(flights=flights)

    def _fire_events(self, flights: list[Aircraft]) -> None:
        now = time.monotonic()
        for flight in flights:
            # Flights already here at the start did not just enter
            if flight["icao24"] not in self._inside and self._started:
                self._fire(EVENT_ENTRY, flight)
            self._inside[flight["icao24"]] = (now, flight)
        for icao24, (seen, flight) in list(self._inside.items()):
            if now - seen > GONE_AFTER:
                del self._inside[icao24]
                self._trails.pop(icao24, None)
                self._fire(EVENT_EXIT, flight)
        self._started = True

    def _fire(self, event: str, flight: Aircraft) -> None:
        details: dict[str, Any] = {k: v for k, v in flight.items() if k != "trail"}
        self.hass.bus.async_fire(event, {"area": self.subentry.title, **details})


class FlightCoordinator(FlightSpotCoordinator):
    """One specified flight, anywhere."""

    trail_length = 200

    def __init__(self, hass: HomeAssistant, entry: FlightSpotConfigEntry, subentry: ConfigSubentry) -> None:
        super().__init__(hass, entry, subentry)
        self.find_by: str = subentry.data[CONF_FIND_BY]
        query: str = subentry.data[CONF_QUERY]
        self.values = candidates(query) if self.find_by == FIND_CALLSIGN else [query]
        self._icao24: str | None = None  # the aircraft flying it right now
        self._last: tuple[float, datetime, Aircraft] | None = None

    def cost(self) -> int:
        return self.shared.client.find_cost(bool(self._icao24) or self.find_by == FIND_ICAO24)

    def wanted_interval(self) -> int:
        if self._icao24:
            return self.interval
        cheap = self.find_by == FIND_ICAO24 or not self.is_opensky
        return max(self.interval, SEARCH_INTERVAL if cheap else SEARCH_INTERVAL_OPENSKY)

    def reset(self) -> None:
        self._icao24 = None
        self._last = None

    async def _locate(self) -> Aircraft | None:
        client = self.shared.client
        if self.find_by != FIND_CALLSIGN:
            return await client.async_find(self.find_by, self.values)
        if self._icao24:
            # Asking for the aircraft is cheaper than searching, as long as it still flies this flight
            hit = await client.async_find(FIND_ICAO24, [self._icao24])
            if hit and clean(hit["callsign"] or "") in self.values:
                return hit
            self._icao24 = None
            if self.is_opensky:
                return None  # the search costs more, leave it to the next update
        return await client.async_find(FIND_CALLSIGN, self.values)

    async def async_fetch(self) -> Result:
        flight = await self._locate()
        now = time.monotonic()
        if flight:
            if self._last and self._last[2]["icao24"] != flight["icao24"]:
                self._trails.clear()
            self._icao24 = flight["icao24"]
            await self._complete([flight], self.hass.config.latitude, self.hass.config.longitude)
            self._last = (now, dt_util.utcnow(), flight)
            return Result(flights=[flight], visible=True, last_seen=self._last[1])
        self._icao24 = None
        if self._last and now - self._last[0] < KEEP_LAST_POSITION:
            return Result(flights=[self._last[2]], last_seen=self._last[1])
        self._trails.clear()
        return Result(last_seen=self._last[1] if self._last else None)


def use_routes(entry: FlightSpotConfigEntry) -> bool:
    """Whether from/to should be looked up."""
    return entry.options.get(CONF_ROUTES, True)

"""Constants for FlightSpot."""

from __future__ import annotations

from dataclasses import dataclass

DOMAIN = "flightspot"
ICON = "mdi:airplane-marker"

SUBENTRY_AREA = "area"
SUBENTRY_FLIGHT = "flight"

CONF_SOURCE = "source"
CONF_API_KEY = "api_key"
CONF_CLIENT_ID = "client_id"
CONF_CLIENT_SECRET = "client_secret"
CONF_ROUTES = "show_routes"
CONF_INTERVAL = "interval"
CONF_GROUND = "include_ground"
CONF_FIND_BY = "find_by"
CONF_QUERY = "query"

CONF_FOLLOW = "follow_mode"
CONF_DAYS = "days"
CONF_START = "start"
CONF_END = "end"

CONF_MAX_MINUTES = "max_minutes"
CONF_ZOOM = "default_zoom"
DEFAULT_MAX_MINUTES = 120
LONGEST_MINUTES = 1440
DEFAULT_ZOOM = 9
MIN_ZOOM = 3
MAX_ZOOM = 16
FOLLOW_ID = "follow"  # the flight entered on the follow card
IDLE = "idle"

FOLLOW_DEFAULT = "default"
FOLLOW_ALWAYS = "always"
FOLLOW_TIMES = "times"
FOLLOW_MAP = "map_open"
FOLLOW_MODES = [FOLLOW_ALWAYS, FOLLOW_TIMES, FOLLOW_MAP]

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]

FIND_CALLSIGN = "callsign"
FIND_REGISTRATION = "registration"
FIND_ICAO24 = "icao24"

DEFAULT_RADIUS_M = 10_000
MIN_RADIUS_M = 1_000
MAX_RADIUS_M = 250_000
DEFAULT_INTERVAL = 15
MIN_INTERVAL = 10
MAX_INTERVAL = 3600

# How often to look for a flight that isn't visible right now
SEARCH_INTERVAL = 60
SEARCH_INTERVAL_OPENSKY = 300
# How often to check whether it is time to start following again
PAUSED_INTERVAL = 30

EVENT_ENTRY = f"{DOMAIN}_entry"
EVENT_EXIT = f"{DOMAIN}_exit"

ADSB_FI = "adsb_fi"
AIRPLANES_LIVE = "airplanes_live"
ADSB_LOL = "adsb_lol"
OPENSKY = "opensky"


@dataclass(frozen=True)
class Source:
    """A place to get aircraft positions from."""

    name: str
    url: str


SOURCES: dict[str, Source] = {
    ADSB_FI: Source("adsb.fi", "https://adsb.fi"),
    AIRPLANES_LIVE: Source("Airplanes.live", "https://airplanes.live"),
    ADSB_LOL: Source("adsb.lol (ODbL)", "https://adsb.lol"),
    OPENSKY: Source("The OpenSky Network", "https://opensky-network.org"),
}

"""Clients for the aircraft position sources. All return the same kind of dict."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from math import ceil
import time
from typing import Any
from urllib.parse import quote

from aiohttp import ClientError, ClientSession, ClientTimeout

from .const import (
    ADSB_FI,
    ADSB_LOL,
    AIRPLANES_LIVE,
    CONF_API_KEY,
    CONF_CLIENT_ID,
    CONF_CLIENT_SECRET,
    CONF_SOURCE,
    FIND_ICAO24,
    FIND_REGISTRATION,
    OPENSKY,
)
from .geo import bounding_box, distance_km

type Aircraft = dict[str, Any]

HEADERS = {"User-Agent": "FlightSpot (Home Assistant; +https://github.com/fredrikrudin/ha-flightspot)"}
TIMEOUT = ClientTimeout(total=20)
MAX_AGE = 60  # seconds: older positions are not shown
FT, KT, FPM = 0.3048, 1.852, 0.00508

OPENSKY_TOKEN_URL = "https://auth.opensky-network.org/auth/realms/opensky-network/protocol/openid-connect/token"
OPENSKY_URL = "https://opensky-network.org/api/states/all"


class FlightSpotError(Exception):
    """The source could not be reached or gave an unusable answer."""


class AuthError(FlightSpotError):
    """The source rejected the key."""


class NotSupportedError(FlightSpotError):
    """The source can't do this kind of search."""


class RateLimitedError(FlightSpotError):
    """Too many requests."""

    def __init__(self, retry_after: int) -> None:
        super().__init__(f"Request limit reached, next try in {retry_after} s")
        self.retry_after = retry_after


def _num(value: Any, factor: float = 1, digits: int = 0) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    result = round(value * factor, digits)
    return result if digits else int(result)


def _text(value: Any) -> str | None:
    return (str(value).strip() or None) if value is not None else None


def parse_readsb(raw: Mapping[str, Any]) -> Aircraft | None:
    """An aircraft from the ADS-B Exchange v2 format (adsb.fi, Airplanes.live, adsb.lol)."""
    lat, lon, age = raw.get("lat"), raw.get("lon"), raw.get("seen_pos", 0)
    if lat is None or lon is None or not raw.get("hex") or age > MAX_AGE:
        return None
    ground = raw.get("alt_baro") == "ground"
    altitude = raw.get("alt_baro") if raw.get("alt_baro") is not None else raw.get("alt_geom")
    emergency = _text(raw.get("emergency"))
    return {
        "icao24": str(raw["hex"]).lower(),
        "callsign": _text(raw.get("flight")),
        "registration": _text(raw.get("r")),
        "type": _text(raw.get("t")),
        "type_name": _text(raw.get("desc")),
        "country": None,
        "latitude": round(lat, 5),
        "longitude": round(lon, 5),
        "altitude": 0 if ground else _num(altitude, FT),
        "on_ground": ground,
        "speed": _num(raw.get("gs"), KT),
        "track": _num(raw.get("track", raw.get("true_heading"))),
        "vertical_rate": _num(raw.get("baro_rate", raw.get("geom_rate")), FPM, 1),
        "squawk": _text(raw.get("squawk")),
        "emergency": None if emergency == "none" else emergency,
        "age": round(age),
    }


def parse_opensky(state: list[Any], now: float) -> Aircraft | None:
    """An aircraft from an OpenSky state vector."""
    if state[5] is None or state[6] is None:
        return None
    age = max(0, now - (state[3] or state[4] or now))
    if age > MAX_AGE:
        return None
    ground = bool(state[8])
    squawk = _text(state[14])
    return {
        "icao24": state[0].lower(),
        "callsign": _text(state[1]),
        "registration": None,
        "type": None,
        "type_name": None,
        "country": _text(state[2]),
        "latitude": round(state[6], 5),
        "longitude": round(state[5], 5),
        "altitude": 0 if ground else _num(state[7] if state[7] is not None else state[13]),
        "on_ground": ground,
        "speed": _num(state[9], 3.6),
        "track": _num(state[10]),
        "vertical_rate": _num(state[11], 1, 1),
        "squawk": squawk,
        "emergency": {"7500": "unlawful", "7600": "nordo", "7700": "general"}.get(squawk or ""),
        "age": round(age),
    }


class Client:
    """Shared request handling: spacing, limits and errors."""

    daily_quota: int | None = None
    min_gap = 1.1  # seconds between requests

    def __init__(self, session: ClientSession) -> None:
        self._session = session
        self._lock = asyncio.Lock()
        self._next = 0.0
        self._blocked_until = 0.0

    def area_cost(self, lat: float, lon: float, radius_km: float) -> int:
        """Credits one area update costs."""
        return 1

    def find_cost(self, located: bool) -> int:
        """Credits one flight update costs."""
        return 1

    async def async_area(self, lat: float, lon: float, radius_km: float) -> list[Aircraft]:
        """All aircraft inside the circle."""
        # The exact position (often a home) is not sent: rounded to about 1 km, then filtered here
        found = await self._area(round(lat, 2), round(lon, 2), radius_km + 1.5)
        return [a for a in found if distance_km(lat, lon, a["latitude"], a["longitude"]) <= radius_km]

    async def _area(self, lat: float, lon: float, radius_km: float) -> list[Aircraft]:
        raise NotImplementedError

    async def async_find(self, find_by: str, values: list[str]) -> Aircraft | None:
        """One aircraft by callsign, registration or ICAO 24-bit address."""
        raise NotImplementedError

    async def async_test(self, lat: float, lon: float) -> None:
        """Raise if the source can't be used."""
        await self.async_area(lat, lon, 10)

    async def _get(self, url: str, params: dict[str, Any] | None = None, headers: dict[str, str] | None = None) -> Any:
        async with self._lock:
            now = time.monotonic()
            if now < self._blocked_until:
                raise RateLimitedError(ceil(self._blocked_until - now))
            if now < self._next:
                await asyncio.sleep(self._next - now)
            try:
                async with self._session.get(
                    url, params=params, headers={**HEADERS, **(headers or {})}, timeout=TIMEOUT
                ) as resp:
                    if resp.status == 404:
                        return {}
                    if resp.status in (401, 403):
                        raise AuthError(f"Access denied ({resp.status})")
                    if resp.status == 429:
                        names = ("X-Rate-Limit-Retry-After-Seconds", "Retry-After")
                        header = next((resp.headers[n] for n in names if n in resp.headers), "")
                        wait = min(86400, max(30, int(header))) if header.isdigit() else 300
                        self._blocked_until = time.monotonic() + wait
                        raise RateLimitedError(wait)
                    if resp.status != 200:
                        raise FlightSpotError(f"The source answered {resp.status}")
                    return await resp.json(content_type=None)
            except (ClientError, TimeoutError, ValueError) as err:
                raise FlightSpotError(f"No usable answer: {err or type(err).__name__}") from err
            finally:
                self._next = time.monotonic() + self.min_gap


class ReadsbClient(Client):
    """adsb.fi, Airplanes.live and adsb.lol share one format."""

    BASE = {
        ADSB_FI: ("https://opendata.adsb.fi/api", "/v3/lat/{lat}/lon/{lon}/dist/{nm}", "/v2/registration/"),
        AIRPLANES_LIVE: ("https://api.airplanes.live", "/v2/point/{lat}/{lon}/{nm}", "/v2/reg/"),
        ADSB_LOL: ("https://api.adsb.lol", "/v2/point/{lat}/{lon}/{nm}", "/v2/reg/"),
    }

    def __init__(self, session: ClientSession, source: str, api_key: str | None = None) -> None:
        super().__init__(session)
        self._base, self._area_path, self._reg_path = self.BASE[source]
        self._headers = {"x-api-key": api_key} if api_key else {}
        if source == ADSB_LOL:
            self.daily_quota = 1000 if api_key else 500

    async def _fetch(self, path: str) -> list[Aircraft]:
        data = await self._get(self._base + path, headers=self._headers)
        if not isinstance(data, dict):
            raise FlightSpotError("Unexpected answer")
        rows = data.get("ac") or data.get("aircraft") or []
        return [a for a in map(parse_readsb, rows) if a]

    async def _area(self, lat: float, lon: float, radius_km: float) -> list[Aircraft]:
        return await self._fetch(self._area_path.format(lat=lat, lon=lon, nm=min(250, ceil(radius_km / KT))))

    async def async_find(self, find_by: str, values: list[str]) -> Aircraft | None:
        path = {FIND_ICAO24: "/v2/hex/", FIND_REGISTRATION: self._reg_path}.get(find_by, "/v2/callsign/")
        for value in values:
            if hits := await self._fetch(path + quote(value, safe="")):
                return min(hits, key=lambda a: a["age"])
        return None


class OpenSkyClient(Client):
    """The OpenSky Network, with or without an API client."""

    def __init__(self, session: ClientSession, client_id: str | None, client_secret: str | None) -> None:
        super().__init__(session)
        self._id, self._secret = client_id, client_secret
        self._token: str | None = None
        self._token_until = 0.0
        self.daily_quota = 4000 if client_id else 400

    def area_cost(self, lat: float, lon: float, radius_km: float) -> int:
        lat1, lon1, lat2, lon2 = bounding_box(lat, lon, radius_km + 1.5)
        size = (lat2 - lat1) * (lon2 - lon1)
        return 1 if size <= 25 else 2 if size <= 100 else 3 if size <= 400 else 4

    def find_cost(self, located: bool) -> int:
        return 1 if located else 4  # a callsign search has to read the whole world

    async def _auth(self) -> dict[str, str]:
        if not self._id:
            return {}
        if not self._token or time.monotonic() > self._token_until:
            data = {"grant_type": "client_credentials", "client_id": self._id, "client_secret": self._secret}
            try:
                async with self._session.post(OPENSKY_TOKEN_URL, data=data, headers=HEADERS, timeout=TIMEOUT) as resp:
                    if resp.status in (400, 401, 403):
                        raise AuthError("OpenSky rejected the client ID or secret")
                    if resp.status != 200:
                        raise FlightSpotError(f"OpenSky sign-in answered {resp.status}")
                    body = await resp.json(content_type=None)
                    self._token = body["access_token"]
                    self._token_until = time.monotonic() + int(body.get("expires_in", 1800)) - 60
            except (ClientError, TimeoutError, ValueError, KeyError) as err:
                raise FlightSpotError(f"OpenSky sign-in failed: {err or type(err).__name__}") from err
        return {"Authorization": f"Bearer {self._token}"}

    async def _states(self, params: dict[str, Any]) -> list[Aircraft]:
        try:
            data = await self._get(OPENSKY_URL, params, await self._auth())
        except AuthError:
            if not self._token:
                raise
            self._token = None  # expired early: one new token, one new try
            data = await self._get(OPENSKY_URL, params, await self._auth())
        if not isinstance(data, dict):
            raise FlightSpotError("Unexpected answer")
        now = data.get("time") or time.time()
        return [a for a in (parse_opensky(s, now) for s in data.get("states") or []) if a]

    async def _area(self, lat: float, lon: float, radius_km: float) -> list[Aircraft]:
        lat1, lon1, lat2, lon2 = (f"{v:.4f}" for v in bounding_box(lat, lon, radius_km))
        return await self._states({"lamin": lat1, "lomin": lon1, "lamax": lat2, "lomax": lon2})

    async def async_find(self, find_by: str, values: list[str]) -> Aircraft | None:
        if find_by == FIND_REGISTRATION:
            raise NotSupportedError("OpenSky can't search by registration")
        if find_by == FIND_ICAO24:
            hits = await self._states({"icao24": values[0].lower()})
        else:
            hits = [a for a in await self._states({}) if a["callsign"] in values]
        return min(hits, key=lambda a: a["age"], default=None)


def create_client(session: ClientSession, data: Mapping[str, Any]) -> Client:
    """The client for the chosen source."""
    if data[CONF_SOURCE] == OPENSKY:
        return OpenSkyClient(session, data.get(CONF_CLIENT_ID), data.get(CONF_CLIENT_SECRET))
    return ReadsbClient(session, data[CONF_SOURCE], data.get(CONF_API_KEY))

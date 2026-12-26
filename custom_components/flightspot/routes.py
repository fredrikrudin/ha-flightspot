"""From/to for a callsign, from the open route database published by adsb.lol.

It is a list of usual routes, not today's flight plans, so a route is only used if the aircraft is
somewhere that makes sense for it.
"""

from __future__ import annotations

import asyncio
import re
import time
from typing import Any

from aiohttp import ClientError, ClientSession, ClientTimeout

from .api import HEADERS, Aircraft
from .geo import distance_km

URL = "https://vrs-standing-data.adsb.lol/routes/{prefix}/{callsign}.json"
KEEP = 24 * 3600
KEEP_FAILED = 600
MAX_CACHED = 2000
MAX_NEW_PER_UPDATE = 8
_AIRLINE = re.compile(r"^[A-Z]{3}\d[A-Z0-9]*$")


def pick_leg(airports: list[dict[str, Any]], lat: float, lon: float) -> dict[str, Any] | None:
    """The leg the aircraft can be on: the one with the smallest detour, if it is reasonable."""
    best = None
    for start, end in zip(airports, airports[1:], strict=False):
        try:
            direct = distance_km(start["lat"], start["lon"], end["lat"], end["lon"])
            detour = (
                distance_km(start["lat"], start["lon"], lat, lon) + distance_km(lat, lon, end["lat"], end["lon"]) - direct
            )
        except (KeyError, TypeError):
            continue
        if detour <= 150 + 0.25 * direct and (best is None or detour < best[0]):
            best = (detour, start, end)
    if not best:
        return None
    return {
        key: {"iata": a.get("iata"), "icao": a.get("icao"), "city": a.get("location"), "name": a.get("name")}
        for key, a in (("from", best[1]), ("to", best[2]))
    }


class RouteLookup:
    """Cached route lookups."""

    def __init__(self, session: ClientSession) -> None:
        self._session = session
        self._cache: dict[str, tuple[float, list[dict[str, Any]]]] = {}

    async def async_add(self, flights: list[Aircraft]) -> None:
        """Set `route` on each aircraft."""
        now = time.monotonic()
        wanted = {f["callsign"] for f in flights if f["callsign"] and _AIRLINE.match(f["callsign"])}
        new = [c for c in sorted(wanted) if c not in self._cache or self._cache[c][0] < now]
        await asyncio.gather(*(self._fetch(c) for c in new[:MAX_NEW_PER_UPDATE]))
        for flight in flights:
            airports = self._cache.get(flight["callsign"], (0, []))[1]
            flight["route"] = pick_leg(airports, flight["latitude"], flight["longitude"])

    async def _fetch(self, callsign: str) -> None:
        airports, keep = [], KEEP
        try:
            async with self._session.get(
                URL.format(prefix=callsign[:2], callsign=callsign), headers=HEADERS, timeout=ClientTimeout(total=5)
            ) as resp:
                if resp.status == 200:
                    airports = (await resp.json(content_type=None)).get("_airports") or []
                elif resp.status != 404:
                    keep = KEEP_FAILED
        except (ClientError, TimeoutError, ValueError, AttributeError):
            keep = KEEP_FAILED
        if len(self._cache) >= MAX_CACHED:
            self._cache.pop(next(iter(self._cache)))
        self._cache[callsign] = (time.monotonic() + keep, airports)

"""Parsing, callsigns, times and geometry."""

from datetime import datetime

import pytest

from custom_components.flightspot.api import parse_opensky, parse_readsb
from custom_components.flightspot.callsign import candidates, guess_kind
from custom_components.flightspot.geo import bearing, bounding_box, distance_km
from custom_components.flightspot.routes import pick_leg
from custom_components.flightspot.schedule import effective, within_times

ARN = {"iata": "ARN", "lat": 59.6519, "lon": 17.9186}
GOT = {"iata": "GOT", "lat": 57.6628, "lon": 12.2798}
JFK = {"iata": "JFK", "lat": 40.6398, "lon": -73.7789}


@pytest.mark.parametrize(
    ("query", "first", "also"),
    [
        ("SK1415", "SAS1415", None),
        ("sk 27", "SAS27", "SAS027"),
        ("SK0027", "SAS0027", "SAS27"),
        ("SAS42E", "SAS42E", None),
        ("DY816", "NOZ816", "NSZ816"),
        ("SEROR", "SEROR", None),
        ("U28102", "EZY8102", "EJU8102"),
    ],
)
def test_candidates(query, first, also):
    found = candidates(query)
    assert found[0] == first
    assert also is None or also in found
    assert len(found) == len(set(found))


def test_readsb():
    raw = {"hex": "4AB5D0", "flight": "SAS157  ", "r": "SE-MNP", "t": "AT76", "desc": "ATR-72-600", "alt_baro": 3325,
           "gs": 154.8, "track": 264.07, "baro_rate": 1280, "squawk": "1000", "emergency": "none", "lat": 59.59964, "lon": 17.774414,
           "seen_pos": 0.2}
    a = parse_readsb(raw)
    assert (a["icao24"], a["callsign"], a["altitude"], a["speed"], a["vertical_rate"]) == ("4ab5d0", "SAS157", 1013, 287, 6.5)
    assert a["emergency"] is None
    assert parse_readsb(raw | {"alt_baro": "ground"})["on_ground"] is True
    assert parse_readsb(raw | {"alt_baro": "ground"})["altitude"] == 0
    assert parse_readsb(raw | {"seen_pos": 300}) is None
    assert parse_readsb({"hex": "4ab5d0"}) is None
    assert parse_readsb({"hex": "4ab5d0", "lat": 1, "lon": 2})["callsign"] is None


def test_opensky():
    s = ["4acb5a", "SAS42E  ", "Sweden", 1000, 1000, 18.2231, 59.6287, 2667, False, 181.54, 7.33, -12.35, None, 2700, "7700", False, 0]
    a = parse_opensky(s, 1005)
    assert (a["callsign"], a["altitude"], a["speed"], a["age"], a["emergency"]) == ("SAS42E", 2667, 654, 5, "general")
    assert parse_opensky(s, 1100) is None


@pytest.mark.parametrize(
    ("days", "start", "end", "now", "expected"),
    [
        (["mon"], "07:00:00", "22:00:00", "2026-12-28T12:00", True),
        (["mon"], "07:00:00", "22:00:00", "2026-12-28T22:00", False),
        (["mon"], "07:00:00", "22:00:00", "2026-12-29T12:00", False),
        (["mon"], "22:00:00", "06:00:00", "2026-12-28T23:00", True),
        (["mon"], "22:00:00", "06:00:00", "2026-12-29T05:59", True),  # Tuesday morning, started Monday
        (["mon"], "22:00:00", "06:00:00", "2026-12-28T05:00", False),
        (["mon"], "00:00:00", "00:00:00", "2026-12-28T05:00", True),
    ],
)
def test_times(days, start, end, now, expected):
    assert within_times({"days": days, "start": start, "end": end}, datetime.fromisoformat(now)) is expected


def test_own_rule_wins():
    assert effective({"follow_mode": "default"}, {"follow_mode": "times"})["follow_mode"] == "times"
    assert effective({"follow_mode": "always"}, {"follow_mode": "times"})["follow_mode"] == "always"


def test_geo():
    assert distance_km(ARN["lat"], ARN["lon"], GOT["lat"], GOT["lon"]) == pytest.approx(393, abs=5)
    assert bearing(0, 0, 0, 1) == pytest.approx(90)
    lat1, lon1, lat2, lon2 = bounding_box(59.65, 17.92, 10)
    assert distance_km(59.65, lon1, 59.65, 17.92) == pytest.approx(10, abs=0.1)
    assert lat2 - lat1 == pytest.approx(0.18, abs=0.01)


def test_route_has_to_fit():
    assert pick_leg([ARN, GOT], 58.7, 15)["to"]["iata"] == "GOT"
    assert pick_leg([ARN, GOT], 40, -70) is None
    assert pick_leg([GOT, ARN, JFK], 60, -30)["from"]["iata"] == "ARN"
    assert pick_leg([], 1, 1) is None


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        ("sk 1415", ("callsign", "SK1415")),
        ("SK-1415", ("callsign", "SK1415")),
        ("ACA123", ("callsign", "ACA123")),  # also a valid address, but a callsign first
        ("SAS42E", ("callsign", "SAS42E")),
        ("se-ror", ("registration", "SE-ROR")),
        ("N123AB", ("registration", "N123AB")),
        ("4ab5d0", ("icao24", "4ab5d0")),
        ("471234", ("icao24", "471234")),
    ],
)
def test_one_box(typed, expected):
    assert guess_kind(typed) == expected

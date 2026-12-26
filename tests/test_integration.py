"""The integration inside Home Assistant, with a fake source."""

import asyncio
from datetime import timedelta
import re
from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.core import State
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
    async_fire_time_changed,
    mock_restore_cache,
)

from custom_components.flightspot.api import parse_readsb
from custom_components.flightspot.const import DOMAIN

HOME = {"latitude": 59.65, "longitude": 17.92, "radius": 10000}
AREA_URL = re.compile(r"https://opendata\.adsb\.fi/api/v3/.*")
CALL_URL = re.compile(r"https://opendata\.adsb\.fi/api/v2/callsign/.*")
HEX_URL = re.compile(r"https://opendata\.adsb\.fi/api/v2/hex/.*")
ROUTE_URL = re.compile(r"https://vrs-standing-data\.adsb\.lol/.*")


def plane(hexid="4ab5d0", flight="SAS157", lat=59.6, lon=17.9, **kw):
    return {"hex": hexid, "flight": flight, "lat": lat, "lon": lon, "alt_baro": 3000, "gs": 150, "track": 90, "seen_pos": 0, **kw}


def sub(kind="area", title="FlightSpot", **data):
    base = (
        {"name": title, "location": HOME, "interval": 15, "include_ground": False}
        if kind == "area"
        else {"find_by": "callsign", "query": "SK157", "interval": 15}
    )
    return {"subentry_type": kind, "title": title, "unique_id": None, "data": base | {"follow_mode": "default"} | data}


async def start(hass, *subs, options=None, data=None):
    hass.config.latitude, hass.config.longitude = 59.65, 17.92
    entry = MockConfigEntry(
        domain=DOMAIN, title="FlightSpot", data=data or {"source": "adsb_fi"}, options=options or {}, subentries_data=list(subs)
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return entry


async def tick(hass, freezer, seconds):
    freezer.tick(seconds)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


def answer(aioclient_mock, *planes, url=AREA_URL):
    aioclient_mock.clear_requests()
    aioclient_mock.get(url, json={"ac": list(planes)})
    aioclient_mock.get(ROUTE_URL, status=404)


def source_calls(mock):
    return [c for c in mock.mock_calls if "opendata" in str(c[1])]


async def test_area(hass, aioclient_mock, freezer):
    answer(aioclient_mock, plane(), plane("aaaaaa", "FAR1", lat=59.9), plane("bbbbbb", "GND1", alt_baro="ground"))
    entered = async_capture_events(hass, "flightspot_entry")
    left = async_capture_events(hass, "flightspot_exit")
    await start(hass, sub())
    state = hass.states.get("sensor.flightspot_flights_in_area")
    assert state.state == "1"
    assert state.attributes["flights"][0]["callsign"] == "SAS157"
    assert state.attributes["radius_km"] == 10
    assert hass.states.get("sensor.flightspot_closest_flight").state == "SAS157"
    assert not entered  # already there at the start

    answer(aioclient_mock, plane(), plane("cccccc", "KLM1"))
    await tick(hass, freezer, 16)
    assert [e.data["callsign"] for e in entered] == ["KLM1"]
    assert entered[0].data["area"] == "FlightSpot"
    answer(aioclient_mock, plane())
    with patch("custom_components.flightspot.coordinator.GONE_AFTER", -1):
        await tick(hass, freezer, 16)
    assert "KLM1" in [e.data["callsign"] for e in left]


async def test_exact_home_is_not_sent(hass, aioclient_mock):
    answer(aioclient_mock)
    await start(hass, sub(location={"latitude": 59.651234, "longitude": 17.923456, "radius": 10000}))
    assert str(source_calls(aioclient_mock)[0][1]).endswith("/lat/59.65/lon/17.92/dist/7")


async def test_flight(hass, aioclient_mock, freezer):
    answer(aioclient_mock, plane(), url=CALL_URL)
    aioclient_mock.get(HEX_URL, json={"ac": [plane(lat=59.7)]})
    await start(hass, sub("flight", "SK157"))
    assert hass.states.get("sensor.sk157_status").state == "airborne"
    assert hass.states.get("device_tracker.sk157").attributes["latitude"] == 59.6
    await tick(hass, freezer, 16)
    assert "/v2/hex/4ab5d0" in str(source_calls(aioclient_mock)[-1][1])
    tracker = hass.states.get("device_tracker.sk157")
    assert tracker.attributes["latitude"] == 59.7
    assert len(tracker.attributes["flights"][0]["trail"]) == 2

    # The aircraft goes on to another flight: last position is kept, status says not visible
    answer(aioclient_mock, url=CALL_URL)
    aioclient_mock.get(HEX_URL, json={"ac": [plane(flight="SAS999")]})
    await tick(hass, freezer, 16)
    assert hass.states.get("sensor.sk157_status").state == "not_visible"
    assert hass.states.get("sensor.sk157_altitude").state == "unknown"
    assert hass.states.get("device_tracker.sk157").attributes["visible"] is False


async def test_switch_stops_requests(hass, aioclient_mock, freezer):
    answer(aioclient_mock, plane())
    await start(hass, sub())
    await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.flightspot_follow"}, blocking=True)
    before = len(source_calls(aioclient_mock))
    for _ in range(4):
        await tick(hass, freezer, 31)
    assert len(source_calls(aioclient_mock)) == before
    state = hass.states.get("sensor.flightspot_flights_in_area")
    assert (state.state, state.attributes["paused"], state.attributes["flights"]) == ("unknown", "switch", [])
    await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.flightspot_follow"}, blocking=True)
    assert hass.states.get("sensor.flightspot_flights_in_area").state == "1"


async def test_switch_is_restored(hass, aioclient_mock):
    answer(aioclient_mock, plane())
    mock_restore_cache(hass, [State("switch.flightspot_follow", "off")])
    await start(hass, sub())
    assert hass.states.get("switch.flightspot_follow").state == "off"
    assert not source_calls(aioclient_mock)


async def test_set_times(hass, aioclient_mock, freezer):
    await hass.config.async_set_time_zone("Europe/Stockholm")
    freezer.move_to("2026-12-28T05:59:30+00:00")  # Monday 06:59:30 in Stockholm
    answer(aioclient_mock, plane())
    rule = {"follow_mode": "times", "days": ["mon"], "start": "07:00:00", "end": "08:00:00"}
    await start(hass, sub(), sub(title="Own", follow_mode="always"), options=rule)
    assert hass.states.get("sensor.flightspot_flights_in_area").attributes["paused"] == "times"
    assert hass.states.get("sensor.own_flights_in_area").state == "1"
    await tick(hass, freezer, 31)
    assert hass.states.get("sensor.flightspot_flights_in_area").state == "1"
    await tick(hass, freezer, 3600)
    assert hass.states.get("sensor.flightspot_flights_in_area").attributes["paused"] == "times"


async def test_only_while_map_is_open(hass, aioclient_mock, freezer, hass_ws_client):
    answer(aioclient_mock, plane())
    await start(hass, sub(), options={"follow_mode": "map_open"})
    assert hass.states.get("sensor.flightspot_flights_in_area").attributes["paused"] == "map_open"
    assert not source_calls(aioclient_mock)
    ws = await hass_ws_client(hass)
    await ws.send_json_auto_id({"type": "flightspot/viewing", "entity_ids": ["sensor.flightspot_flights_in_area"]})
    reply = await ws.receive_json()
    assert reply["success"]
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("sensor.flightspot_flights_in_area").state == "1"
    await ws.send_json_auto_id({"type": "unsubscribe_events", "subscription": reply["id"]})
    assert (await ws.receive_json())["success"]
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("sensor.flightspot_flights_in_area").attributes["paused"] == "map_open"


async def test_map_still_open_after_reload(hass, aioclient_mock, hass_ws_client):
    answer(aioclient_mock, plane())
    entry = await start(hass, sub(), options={"follow_mode": "map_open"})
    ws = await hass_ws_client(hass)
    await ws.send_json_auto_id({"type": "flightspot/viewing", "entity_ids": ["sensor.flightspot_flights_in_area"]})
    assert (await ws.receive_json())["success"]
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("sensor.flightspot_flights_in_area").state == "1"
    await ws.close()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("sensor.flightspot_flights_in_area").attributes["paused"] == "map_open"


async def test_errors_and_limit(hass, aioclient_mock, freezer):
    aioclient_mock.get(AREA_URL, status=429, headers={"Retry-After": "600"})
    entry = await start(hass, sub())
    assert hass.states.get("sensor.flightspot_flights_in_area").state == "unavailable"
    coordinator = next(iter(entry.runtime_data.coordinators.values()))
    assert coordinator.update_interval >= timedelta(seconds=599)
    n = len(source_calls(aioclient_mock))
    await tick(hass, freezer, 60)
    assert len(source_calls(aioclient_mock)) == n


async def test_opensky_stays_inside_daily_credits(hass, aioclient_mock):
    aioclient_mock.get(re.compile(r"https://opensky-network\.org/.*"), json={"time": 1, "states": None})
    entry = await start(hass, sub(), sub(title="B"), data={"source": "opensky"})
    a, b = entry.runtime_data.coordinators.values()
    await b.async_refresh()
    await a.async_refresh()
    per_day = sum(86400 / c.update_interval.total_seconds() for c in (a, b))
    assert 300 < per_day <= 400


async def test_opensky_sign_in(hass, aioclient_mock):
    aioclient_mock.post(re.compile(r"https://auth\.opensky.*"), json={"access_token": "tok", "expires_in": 1800})
    now = dt_util.utcnow().timestamp()
    s = ["4acb5a", "SAS42E  ", "Sweden", now, now, 17.92, 59.65, 2667, False, 181, 7, -12, None, 2700, "0214", False, 0]
    aioclient_mock.get(re.compile(r"https://opensky-network\.org/.*"), json={"time": now, "states": [s]})
    aioclient_mock.get(ROUTE_URL, status=404)
    await start(hass, sub(), data={"source": "opensky", "client_id": "a", "client_secret": "b"})
    assert hass.states.get("sensor.flightspot_closest_flight").state == "SAS42E"
    call = next(c for c in aioclient_mock.mock_calls if "states/all" in str(c[1]))
    assert call[3]["Authorization"] == "Bearer tok"


@pytest.fixture
async def ready(hass, aioclient_mock):
    assert await async_setup_component(hass, "homeassistant", {})
    hass.config.latitude, hass.config.longitude = 59.65, 17.92
    answer(aioclient_mock, plane())


async def test_setup_guide_and_settings(hass, ready):
    flow = hass.config_entries.flow
    r = await flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    r = await flow.async_configure(r["flow_id"], {"source": "adsb_fi"})
    assert r["step_id"] == "first_area"
    area = {"name": "FlightSpot", "location": HOME, "interval": 15, "include_ground": False}
    bad = await flow.async_configure(r["flow_id"], area | {"location": HOME | {"radius": 10}})
    assert bad["errors"] == {"location": "radius"}
    r = await flow.async_configure(r["flow_id"], area)
    assert r["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done(wait_background_tasks=True)
    entry = r["result"]
    assert hass.states.get("sensor.flightspot_flights_in_area").state == "1"

    # Settings page
    o = await hass.config_entries.options.async_init(entry.entry_id)
    o = await hass.config_entries.options.async_configure(o["flow_id"], {"follow_mode": "times", "show_routes": False})
    assert o["step_id"] == "times"
    times = {"days": ["sat"], "start": "10:00:00", "end": "11:00:00"}
    no_days = await hass.config_entries.options.async_configure(o["flow_id"], times | {"days": []})
    assert no_days["errors"] == {"days": "no_days"}
    o = await hass.config_entries.options.async_configure(o["flow_id"], times)
    assert o["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.options["days"] == ["sat"]
    assert entry.runtime_data.routes is None

    # Add a flight, then change it
    subs = hass.config_entries.subentries
    s = await subs.async_init((entry.entry_id, "flight"), context={"source": "user"})
    form = {"find_by": "icao24", "query": "nope", "interval": 15, "follow_mode": "always"}
    s = await subs.async_configure(s["flow_id"], form)
    assert s["errors"] == {"query": "invalid_icao24"}
    s = await subs.async_configure(s["flow_id"], form | {"find_by": "callsign", "query": "sk 1415", "follow_mode": "times"})
    assert s["step_id"] == "times"
    s = await subs.async_configure(s["flow_id"], times)
    assert s["type"] is FlowResultType.CREATE_ENTRY and s["title"] == "SK1415"
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("sensor.sk1415_status") is not None
    subentry_id = next(i for i, x in entry.subentries.items() if x.subentry_type == "flight")
    s = await subs.async_init((entry.entry_id, "flight"), context={"source": "reconfigure", "subentry_id": subentry_id})
    s = await subs.async_configure(s["flow_id"], form | {"find_by": "callsign", "query": "SK7", "name": "Holiday"})
    assert s["reason"] == "reconfigure_successful"
    assert entry.subentries[subentry_id].title == "Holiday"
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_change_source(hass, ready, aioclient_mock):
    entry = await start(hass, sub())
    aioclient_mock.get(re.compile(r"https://api\.adsb\.lol/.*"), json={"ac": []})
    r = await entry.start_reconfigure_flow(hass)
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"source": "adsb_lol"})
    assert r["step_id"] == "adsb_lol"
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"api_key": "secret"})
    assert r["reason"] == "reconfigure_successful"
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.data == {"source": "adsb_lol", "api_key": "secret"}
    assert hass.states.get("sensor.flightspot_flights_in_area").attributes["source"] == "adsb.lol (ODbL)"


TRACKER = "device_tracker.followed_flight"


async def follow(hass, flight, **data):
    await hass.services.async_call(DOMAIN, "follow", {"flight": flight, **data}, blocking=True)
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_follow_card(hass, aioclient_mock, freezer):
    answer(aioclient_mock, plane(), url=CALL_URL)
    aioclient_mock.get(HEX_URL, json={"ac": [plane(lat=59.7)]})
    # The settings for when to follow don't stop a flight someone just asked for
    entry = await start(hass, options={"follow_mode": "map_open", "default_zoom": 11})
    assert hass.states.get("sensor.followed_flight_status").state == "idle"
    assert not source_calls(aioclient_mock)
    await follow(hass, "sk157")
    state = hass.states.get(TRACKER)
    assert state.attributes["flights"][0]["callsign"] == "SAS157"
    info = state.attributes["follow"]
    assert (info["query"], info["default_zoom"], info["max_minutes"]) == ("SK157", 11, 120)
    assert dt_util.parse_datetime(info["until"]) - dt_util.utcnow() == timedelta(minutes=120)

    # Kept when the settings are saved
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(TRACKER).attributes["follow"]["query"] == "SK157"
    assert hass.states.get("sensor.followed_flight_status").state == "airborne"

    # Time is up
    await tick(hass, freezer, 119 * 60)
    assert hass.states.get("sensor.followed_flight_status").state == "airborne"
    await tick(hass, freezer, 61)
    assert hass.states.get("sensor.followed_flight_status").state == "idle"
    assert hass.states.get(TRACKER).attributes["flights"] == []
    n = len(source_calls(aioclient_mock))
    await tick(hass, freezer, 60)
    assert len(source_calls(aioclient_mock)) == n


async def test_follow_limits_and_stop(hass, aioclient_mock):
    answer(aioclient_mock, plane(), url=CALL_URL)
    await start(hass, options={"max_minutes": 30})
    await follow(hass, "SK157", minutes=600)
    until = dt_util.parse_datetime(hass.states.get(TRACKER).attributes["follow"]["until"])
    assert until - dt_util.utcnow() <= timedelta(minutes=30)
    await hass.services.async_call(DOMAIN, "stop_following", {}, blocking=True)
    assert hass.states.get("sensor.followed_flight_status").state == "idle"
    with pytest.raises(ServiceValidationError):
        await follow(hass, "?")


async def test_late_answer_for_the_flight_before(hass, aioclient_mock):
    answer(aioclient_mock, url=CALL_URL)
    entry = await start(hass)
    coordinator = entry.runtime_data.follow
    gate = asyncio.Event()

    async def find(find_by, values):
        if "SAS1" in values:
            await gate.wait()
        return parse_readsb(plane("aaaaaa" if "SAS1" in values else "bbbbbb", values[0]))

    with patch.object(entry.runtime_data.client, "async_find", find):
        await hass.services.async_call(DOMAIN, "follow", {"flight": "SAS1"}, blocking=True)
        await asyncio.sleep(0)
        await hass.services.async_call(DOMAIN, "follow", {"flight": "SAS2"}, blocking=True)
        gate.set()
        await hass.async_block_till_done(wait_background_tasks=True)
    assert [f["callsign"] for f in coordinator.data.flights] == ["SAS2"]
    assert len(coordinator.data.flights[0]["trail"]) == 1

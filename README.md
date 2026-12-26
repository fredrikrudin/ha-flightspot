# FlightSpot for Home Assistant

🇬🇧 **English** · 🇸🇪 [Svenska](README.sv.md)

See the flights passing over an area (10 km around home by default), or follow one specified flight, on a map in Home Assistant.

- 🗺️ **Map card** (`custom:flightspot-card`), bundled. Planes point where they fly, are coloured by altitude, leave a trail and keep moving between updates. Tap one for route, aircraft, altitude and speed.
- 📍 **Areas**: as many as you like, radius 1–250 km.
- ✈️ **Flights**: by flight number, callsign, registration or ICAO address.
- ⏰ **When to follow**: always, at set days and times, or only while the map is open. Each area and flight can have its own choice and has a **Follow** switch.
- 🔔 **Events** when a flight enters or leaves an area, for automations.
- 🌍 English and Swedish.

> [!NOTE]
> A hobby project, for interest only. The data comes from volunteers' receivers and can be late, wrong or missing. Never use it for navigation or safety.

## 1. Install

Needs Home Assistant 2026.3 or later.

- **Marketplace** (2026.11 and later): **Settings → Marketplace → Add from link**, enter `fredrikrudin/ha-flightspot`, type **Integration**.
- **HACS**: ⋮ → **Custom repositories**, add `https://github.com/fredrikrudin/ha-flightspot`, type **Integration**.
- **Manual**: copy `custom_components/flightspot` to `<config>/custom_components/`.

Restart Home Assistant. Then **Settings → Devices & services → Add integration → FlightSpot**. Choose a source and your first area. Use **Add area** and **Add flight** on the integration's page for more.

## 2. Sources

| Source | Account | Limit | Terms |
|---|---|---|---|
| **adsb.fi** (default) | No | 1 request a second | Personal, non-commercial use |
| Airplanes.live | No | 1 request a second | Non-commercial use |
| adsb.lol | Optional key | 500 requests a day without a key, about one every 3 minutes | Open data (ODbL) |
| OpenSky Network | Optional | 400 credits a day, 4 000 with a free account | See below |

For adsb.lol and OpenSky, FlightSpot makes the interval longer by itself, so everything you follow fits inside the daily limit. With a key, adsb.lol is counted as 1 000 requests a day.

> [!IMPORTANT]
> **OpenSky:** [its terms](https://opensky-network.org/about/terms-of-use) offer the API for non-profit research and education, and ask for a written agreement for use in a live product or automated system. Check that your use is allowed before you choose it. OpenSky doesn't give registration or aircraft type, and can't search by registration.

Change the source with **⋮ → Reconfigure** on the integration.

## 3. Settings: when to follow

**Settings → Devices & services → FlightSpot → ⚙**

| Choice | |
|---|---|
| Always | Day and night. |
| At set times | Days, from and to. 22:00–06:00 runs past midnight. |
| Only while the map is open | Starts when a FlightSpot card is on a screen and stops when the last one is closed. |

This applies to everything set to **As in the settings**. An area or a flight can have its own choice, for example a flight you only follow on Fridays 07:00–10:00.

The **Follow** switch turns one area or flight off completely, whatever the settings say. While paused, FlightSpot sends no requests for it. Use the switch in an automation to follow only when someone is home, for example.

## 4. The card

It is loaded automatically. Pick **FlightSpot** in the card picker, or:

```yaml
type: custom:flightspot-card
```

| Option | Default | |
|---|---|---|
| `entities` | all | Areas (`sensor.…_flights_in_area`) and flights (`device_tracker.…`) to show. |
| `title` | FlightSpot | |
| `height` | 360 | Map height in pixels. |
| `map_style` | `auto` | `auto` (follows the theme), `light`, `dark`. |
| `units` | `auto` | `auto`, `metric` (m, km/h), `aviation` (ft, kt, nm). |
| `show_list` / `max_rows` | `true` / 8 | The list under the map. |
| `show_trails` | `true` | |

Colours run from orange (low) through green and blue to violet (cruise). Grey is on the ground, or the last known position of a flight that isn't visible.

## 5. Finding a flight

Aircraft send a **callsign**, not the flight number. FlightSpot translates SK1415 to SAS1415 for about 100 airlines. Some flights use a callsign with other characters, such as SAS42E. They aren't found by flight number: enter the callsign, the registration or the ICAO address instead.

A flight is visible while it is in the air within reach of a receiver. Coverage is thin over oceans and at low altitude far from cities. A lost flight stays on the map in grey for 30 minutes.

## 6. Entities and events

Entity IDs follow the name and Home Assistant's language.

| Area | |
|---|---|
| `sensor.…_flights_in_area` | Number of flights. Attribute `flights` has them all, closest first. |
| `sensor.…_closest_flight` | Callsign, with details as attributes. |
| `switch.…_follow` | |

| Flight | |
|---|---|
| `device_tracker.…` | Position. Works on Home Assistant's own map too. |
| `sensor.…_status` | `airborne`, `on_ground`, `not_visible`, `paused` |
| `sensor.…_altitude`, `_speed`, `_distance_from_home` | |
| `switch.…_follow` | |

`flightspot_entry` and `flightspot_exit` have `area`, `callsign`, `registration`, `type`, `type_name`, `altitude`, `speed`, `distance`, `bearing`, `route` and more:

```yaml
triggers:
  - trigger: event
    event_type: flightspot_entry
conditions:
  - "{{ (trigger.event.data.altitude or 99999) < 1500 }}"
actions:
  - action: notify.mobile_app_my_phone
    data:
      message: >
        {% set f = trigger.event.data %}
        {{ f.callsign or f.registration }} ({{ f.type or '?' }}) at {{ f.altitude }} m
        {%- if f.route %}, {{ f.route.from.city }} to {{ f.route.to.city }}{% endif %}
```

The positions change at every update. To keep the history database small, leave the busiest entities out:

```yaml
recorder:
  exclude:
    entity_globs:
      - sensor.*_flights_in_area
      - sensor.*_closest_flight
```

## 7. Privacy

- The source gets the middle of each area rounded to about 1 km, never your exact position. It also gets the flights you search for.
- With **Show from and to** on, callsigns are looked up at adsb.lol. The routes are the usual ones, so they can be wrong. Routes that don't fit the aircraft's position are left out.
- The card gets map images from OpenStreetMap, so OpenStreetMap sees which part of the map you look at.

## Credits and licence

Positions: [adsb.fi](https://adsb.fi), [Airplanes.live](https://airplanes.live), [adsb.lol](https://adsb.lol), [The OpenSky Network](https://opensky-network.org). Map: © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, drawn with [Leaflet](https://leafletjs.com). Icon: `mdi:airplane-marker` from [Material Design Icons](https://pictogrammers.com/library/mdi/).

Licence: [CC BY-NC 4.0](LICENSE). FlightSpot is not affiliated with or endorsed by any of the above.

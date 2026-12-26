# ha-flightspot – FlightSpot for Home Assistant

🇬🇧 **English** · 🇸🇪 [Svenska](README.sv.md)

See the flights passing over an area (10 km around home by default), or follow one specified flight, on a map in Home Assistant.

> **Note:** This is an independent hobby project. It is **not** affiliated with, endorsed by or sponsored by adsb.fi, Airplanes.live, adsb.lol, OpenSky Network or any airline. See the [disclaimer](#disclaimer).
>
> **Version 1.1.0-beta.** Please open an issue if something looks wrong.

- 🗺️ **Map card** (`custom:flightspot-card`), bundled. Planes point where they fly, are coloured by altitude, leave a trail and keep moving between updates. Tap one for route, aircraft, altitude and speed.
- 📍 **Areas**: as many as you like, radius 1–250 km.
- ✈️ **Flights**: by flight number, callsign, registration or ICAO address.
- 🔎 **Follow card** (`custom:flightspot-follow-card`): type a flight and follow it on a map, for up to 120 minutes.
- ⏰ **When to follow**: always, at set days and times, or only while the map is open. Each area and flight can have its own choice and has a **Follow** switch.
- 🔔 **Events** when a flight enters or leaves an area, for automations.
- 🌍 English and Swedish.

---

## 1. Install the integration

### Option A – Marketplace (Home Assistant 2026.11 and later, recommended)

1. Go to **Settings → Marketplace**.
2. Select **Add from link** in the upper right corner.
3. Enter `fredrikrudin/ha-flightspot` and select **Add**. If asked for a type, choose **Integration**.
4. Install **FlightSpot** and restart Home Assistant.

### Option A2 – HACS (Home Assistant 2026.3 to 2026.10)

1. Open **HACS** → menu (⋮) → **Custom repositories**.
2. Add `https://github.com/fredrikrudin/ha-flightspot` with type **Integration**.
3. Search for **FlightSpot**, click **Download** and restart Home Assistant.

### Option B – manual

1. Download the repository.
2. Copy `custom_components/flightspot` to `<config>/custom_components/`.
3. Restart Home Assistant.

## 2. Setup guide

**Settings → Devices & services → Add integration → "FlightSpot"**

1. **Source** – where the positions come from. adsb.fi is recommended and needs no account.
2. **First area** – drag the marker on the map and set the radius. It starts at 10 km around home.

Then use **Add area** and **Add flight** on the integration's page for more. The update interval is 15 seconds by default, and at least 10.

## 3. Sources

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

## 4. Settings: when to follow

**Settings → Devices & services → FlightSpot → ⚙**

| Choice | |
|---|---|
| Always | Day and night. |
| At set times | Days, from and to. 22:00–06:00 runs past midnight. |
| Only while the map is open | Starts when a FlightSpot card is on a screen and stops when the last one is closed. |

This applies to everything set to **As in the settings**. An area or a flight can have its own choice, for example a flight you only follow on Fridays 07:00–10:00.

The **Follow** switch turns one area or flight off completely, whatever the settings say. While paused, FlightSpot sends no requests for it. Use the switch in an automation to follow only when someone is home, for example.

## 5. The card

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

### The follow card

```yaml
type: custom:flightspot-follow-card
```

Type a flight number, callsign, registration or ICAO address and select **Follow**. The map keeps the plane in the middle. Drag the map to look around, and use the button under the zoom buttons to go back to the plane. **Stop** ends it.

- It follows one flight at a time. All screens show the same flight, and a new one replaces it.
- It stops by itself after the maximum time, counted from when you select **Follow**, even if the flight isn't visible yet. It continues after a restart if there is time left.
- It works whatever is chosen under **When to follow**.

Set in the integration's settings (⚙):

| Setting | Default | |
|---|---|---|
| Maximum time for the follow card | 120 min | 10–1440 minutes. |
| Default zoom for the follow card | 9 | 3 shows a continent, 9 a region, 13 a town. |

The card has the options `title`, `height`, `map_style`, `units` and `show_trails` from the table above.

In automations, use the actions `flightspot.follow` (`flight`, and `minutes` for a shorter time) and `flightspot.stop_following`.

## 6. Finding a flight

Aircraft send a **callsign**, not the flight number. FlightSpot translates SK1415 to SAS1415 for about 100 airlines. Some flights use a callsign with other characters, such as SAS42E. They aren't found by flight number: enter the callsign, the registration or the ICAO address instead.

A flight is visible while it is in the air within reach of a receiver. Coverage is thin over oceans and at low altitude far from cities. A lost flight stays on the map in grey for 30 minutes.

## 7. Entities and events

Entity IDs follow the name and Home Assistant's language.

| Area | |
|---|---|
| `sensor.…_flights_in_area` | Number of flights. Attribute `flights` has them all, closest first. |
| `sensor.…_closest_flight` | Callsign, with details as attributes. |
| `switch.…_follow` | |

| Flight | |
|---|---|
| `device_tracker.…` | Position. Works on Home Assistant's own map too. |
| `sensor.…_status` | `airborne`, `on_ground`, `not_visible`, `paused`, `idle` (follow card without a flight) |
| `sensor.…_altitude`, `_speed`, `_distance_from_home` | |
| `switch.…_follow` | |

The flight on the follow card has the same entities as other flights, without the switch, on the device **Followed flight**.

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

## 8. Privacy

- The source gets the middle of each area rounded to about 1 km, never your exact position. It also gets the flights you search for.
- With **Show from and to** on, callsigns are looked up at adsb.lol. The routes are the usual ones, so they can be wrong. Routes that don't fit the aircraft's position are left out.
- The card gets map images from OpenStreetMap, so OpenStreetMap sees which part of the map you look at.

## Troubleshooting

- **The flight isn't found** – it may use another callsign than its flight number, see [Finding a flight](#6-finding-a-flight). The status sensor's attribute `searching_for` shows what FlightSpot looks for.
- **"No contact with the source"** – the source is down or its limit is reached. FlightSpot tries again by itself. Another source can be chosen under **⋮ → Reconfigure**.
- **"Paused" on the map** – the **Follow** switch is off, or it is outside the set times.
- **Something else** – download diagnostics (**⋮ → Download diagnostics** on the integration) and attach them to an issue. Keys and positions of areas are removed.

## Disclaimer

FlightSpot is an independent, non-commercial hobby project.

- It is **not developed, endorsed, sponsored or supported** by adsb.fi, Airplanes.live, adsb.lol, OpenSky Network, OpenStreetMap or any airline. The names are used only to describe where the data comes from and which flights it is about.
- The data comes as is from volunteers' receivers. It can be late, wrong or missing. **Never use it for navigation or safety.**
- You use the source you choose under its own terms, and are responsible for your use.
- The software is provided without warranty.

## Changelog

All changes per version are in [CHANGELOG.md](CHANGELOG.md) (Swedish: [CHANGELOG.sv.md](CHANGELOG.sv.md)).

## License

[CC BY-NC 4.0](LICENSE) – free to use, share and adapt for non-commercial purposes with attribution.

Positions from [adsb.fi](https://adsb.fi), [Airplanes.live](https://airplanes.live), [adsb.lol](https://adsb.lol) or [The OpenSky Network](https://opensky-network.org), routes from adsb.lol (ODbL). Map data © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors. Includes [Leaflet](https://leafletjs.com) 1.9.4 (BSD 2-Clause, see `www/LEAFLET_LICENSE`). Icon `mdi:airplane-marker` from [Material Design Icons](https://pictogrammers.com/library/mdi/).

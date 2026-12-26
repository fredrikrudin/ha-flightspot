# Changelog

🇬🇧 **English** · 🇸🇪 [Svenska](CHANGELOG.sv.md)

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [1.5.0] – 2026-12-26

First stable version, out of beta. The same functions as 1.1.0-beta.

## [1.1.0-beta] – 2026-12-26

### Added
- Follow card (`custom:flightspot-follow-card`): type a flight and follow it on a map.
- Settings for the follow card: maximum time (120 minutes by default) and default zoom.
- Actions `flightspot.follow` and `flightspot.stop_following`, and the device Followed flight.

## [1.0.1-beta] – 2026-12-26

### Fixed
- A flight that was tapped on the map stayed there after it had left the area.

## [1.0.0-beta] – 2026-12-26

First version.

### Added
- Areas (10 km radius by default) and specified flights, added from the integration's page.
- Map card with moving planes, trails, details and a list.
- Settings page for when to follow: always, at set times, or only while the map is open. Each area and flight can have its own choice, and a Follow switch.
- Sources: adsb.fi (default), Airplanes.live, adsb.lol and OpenSky Network, with daily limits respected.
- From and to, from adsb.lol's open route database.
- Events `flightspot_entry` and `flightspot_exit`.
- English and Swedish.

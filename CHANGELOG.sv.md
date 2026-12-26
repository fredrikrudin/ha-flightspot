# Ändringslogg

🇬🇧 [English](CHANGELOG.md) · 🇸🇪 **Svenska**

Formatet följer [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) och projektet använder [Semantic Versioning](https://semver.org/).

## [1.5.0] – 2026-12-26

Första stabila versionen, inte längre beta. Samma funktioner som 1.1.0-beta.

## [1.1.0-beta] – 2026-12-26

### Tillagt
- Följkort (`custom:flightspot-follow-card`): skriv in ett flyg och följ det på en karta.
- Inställningar för följkortet: längsta tid (120 minuter som standard) och standardzoom.
- Åtgärderna `flightspot.follow` och `flightspot.stop_following`, och enheten Följt flyg.

## [1.0.1-beta] – 2026-12-26

### Rättat
- Ett flyg som man tryckt på låg kvar på kartan när det hade lämnat området.

## [1.0.0-beta] – 2026-12-26

Första versionen.

### Tillagt
- Områden (10 km radie som standard) och utvalda flyg, som läggs till från integrationens sida.
- Kartkort med plan i rörelse, spår, detaljer och lista.
- Inställningssida för när det ska följas: alltid, på bestämda tider eller bara när kartan är öppen. Varje område och flyg kan ha ett eget val och har reglaget Följ.
- Källor: adsb.fi (standard), Airplanes.live, adsb.lol och OpenSky Network, med hänsyn till dygnsgränser.
- Från och till, ur adsb.lol:s öppna ruttdatabas.
- Händelserna `flightspot_entry` och `flightspot_exit`.
- Svenska och engelska.

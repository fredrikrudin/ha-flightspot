# FlightSpot för Home Assistant

🇬🇧 [English](README.md) · 🇸🇪 **Svenska**

Se flygen som passerar över ett område (10 km runt hemmet som standard), eller följ ett visst flyg, på en karta i Home Assistant.

- 🗺️ **Kartkort** (`custom:flightspot-card`) som följer med. Planen pekar dit de flyger, färgas efter höjd, lämnar ett spår och rör sig även mellan uppdateringarna. Tryck på ett för rutt, flygplanstyp, höjd och fart.
- 📍 **Områden**: så många du vill, radie 1–250 km.
- ✈️ **Flyg**: på flightnummer, anropssignal, registrering eller ICAO-adress.
- ⏰ **När det ska följas**: alltid, på bestämda dagar och tider, eller bara när kartan är öppen. Varje område och flyg kan ha ett eget val och har reglaget **Följ**.
- 🔔 **Händelser** när ett flyg kommer in i eller lämnar ett område, för automationer.
- 🌍 Svenska och engelska.

> [!NOTE]
> Ett hobbyprojekt, bara för intresset. Uppgifterna kommer från frivilligas mottagare och kan vara sena, felaktiga eller saknas. Använd dem aldrig för navigering eller säkerhet.

## 1. Installera

Kräver Home Assistant 2026.3 eller senare.

- **Marketplace** (2026.11 och senare): **Inställningar → Marketplace → Lägg till från länk**, ange `fredrikrudin/ha-flightspot`, typ **Integration**.
- **HACS**: ⋮ → **Custom repositories**, lägg till `https://github.com/fredrikrudin/ha-flightspot`, typ **Integration**.
- **Manuellt**: kopiera `custom_components/flightspot` till `<config>/custom_components/`.

Starta om Home Assistant. Gå sedan till **Inställningar → Enheter och tjänster → Lägg till integration → FlightSpot**. Välj källa och ditt första område. Fler lägger du till med **Lägg till område** och **Lägg till flyg** på integrationens sida.

## 2. Källor

| Källa | Konto | Gräns | Villkor |
|---|---|---|---|
| **adsb.fi** (standard) | Nej | 1 anrop per sekund | Privat, icke-kommersiellt bruk |
| Airplanes.live | Nej | 1 anrop per sekund | Icke-kommersiellt bruk |
| adsb.lol | Valfri nyckel | 500 anrop per dygn utan nyckel, ungefär ett var tredje minut | Öppna data (ODbL) |
| OpenSky Network | Valfritt | 400 krediter per dygn, 4 000 med gratiskonto | Se nedan |

För adsb.lol och OpenSky förlänger FlightSpot själv intervallet, så att allt du följer ryms inom dygnsgränsen. Med nyckel räknas adsb.lol som 1 000 anrop per dygn.

> [!IMPORTANT]
> **OpenSky:** [villkoren](https://opensky-network.org/about/terms-of-use) erbjuder API:et för icke-kommersiell forskning och utbildning, och kräver ett skriftligt avtal för användning i en produkt i drift eller ett automatiserat system. Kontrollera att din användning är tillåten innan du väljer den. OpenSky ger varken registrering eller flygplanstyp och kan inte söka på registrering.

Byt källa med **⋮ → Konfigurera om** på integrationen.

## 3. Inställningar: när det ska följas

**Inställningar → Enheter och tjänster → FlightSpot → ⚙**

| Val | |
|---|---|
| Alltid | Dygnet runt. |
| På bestämda tider | Dagar, från och till. 22:00–06:00 går över midnatt. |
| Bara när kartan är öppen | Startar när ett FlightSpot-kort visas på en skärm och slutar när det sista stängs. |

Det gäller allt som står på **Som i inställningarna**. Ett område eller flyg kan ha ett eget val, till exempel ett flyg som du bara följer på fredagar 07:00–10:00.

Reglaget **Följ** stänger av ett område eller flyg helt, oavsett inställningarna. Under pausen skickar FlightSpot inga anrop för det. Använd reglaget i en automation, till exempel för att bara följa när någon är hemma.

## 4. Kortet

Det laddas automatiskt. Välj **FlightSpot** bland korten, eller:

```yaml
type: custom:flightspot-card
```

| Val | Standard | |
|---|---|---|
| `entities` | alla | Områden (`sensor.…_flyg_i_omradet`) och flyg (`device_tracker.…`) som ska visas. |
| `title` | FlightSpot | |
| `height` | 360 | Kartans höjd i pixlar. |
| `map_style` | `auto` | `auto` (följer temat), `light`, `dark`. |
| `units` | `auto` | `auto`, `metric` (m, km/h), `aviation` (ft, kt, nm). |
| `show_list` / `max_rows` | `true` / 8 | Listan under kartan. |
| `show_trails` | `true` | Spår. |

Färgerna går från orange (lågt) via grönt och blått till violett (marschhöjd). Grått är på marken, eller senast kända position för ett flyg som inte syns.

## 5. Hitta ett flyg

Flygplan sänder en **anropssignal**, inte flightnumret. FlightSpot översätter SK1415 till SAS1415 för ett hundratal flygbolag. Vissa flyg har en anropssignal med andra tecken, som SAS42E. De hittas inte på flightnumret: ange anropssignalen, registreringen eller ICAO-adressen i stället.

Ett flyg syns när det är i luften inom räckhåll för en mottagare. Täckningen är gles över haven och på låg höjd långt från städer. Ett flyg som försvinner ligger kvar i grått på kartan i 30 minuter.

## 6. Entiteter och händelser

Entiteternas ID följer namnet och språket i Home Assistant.

| Område | |
|---|---|
| Flyg i området | Antal flyg. Attributet `flights` har alla, närmast först. |
| Närmaste flyg | Anropssignal, med detaljer som attribut. |
| Följ | Reglage. |

| Flyg | |
|---|---|
| `device_tracker.…` | Position. Fungerar även på Home Assistants egen karta. |
| Status | `airborne`, `on_ground`, `not_visible`, `paused` |
| Höjd, Fart, Avstånd från hemmet | |
| Följ | Reglage. |

`flightspot_entry` och `flightspot_exit` har `area`, `callsign`, `registration`, `type`, `type_name`, `altitude`, `speed`, `distance`, `bearing`, `route` med mera:

```yaml
triggers:
  - trigger: event
    event_type: flightspot_entry
conditions:
  - "{{ (trigger.event.data.altitude or 99999) < 1500 }}"
actions:
  - action: notify.mobile_app_min_telefon
    data:
      message: >
        {% set f = trigger.event.data %}
        {{ f.callsign or f.registration }} ({{ f.type or '?' }}) på {{ f.altitude }} m
        {%- if f.route %}, {{ f.route.from.city }} till {{ f.route.to.city }}{% endif %}
```

Positionerna ändras vid varje uppdatering. Håll historikdatabasen liten genom att undanta de mest aktiva entiteterna:

```yaml
recorder:
  exclude:
    entity_globs:
      - sensor.*_flyg_i_omradet
      - sensor.*_narmaste_flyg
```

## 7. Integritet

- Källan får mitten av varje område avrundad till ungefär 1 km, aldrig din exakta position. Den får också flygen du söker efter.
- Med **Visa från och till** slås anropssignaler upp hos adsb.lol. Rutterna är de vanliga och kan därför vara fel. Rutter som inte stämmer med planets position visas inte.
- Kortet hämtar kartbilder från OpenStreetMap, som därför ser vilken del av kartan du tittar på.

## Källor och licens

Positioner: [adsb.fi](https://adsb.fi), [Airplanes.live](https://airplanes.live), [adsb.lol](https://adsb.lol), [The OpenSky Network](https://opensky-network.org). Karta: © [OpenStreetMaps](https://www.openstreetmap.org/copyright) bidragsgivare, ritad med [Leaflet](https://leafletjs.com). Ikon: `mdi:airplane-marker` från [Material Design Icons](https://pictogrammers.com/library/mdi/).

Licens: [CC BY-NC 4.0](LICENSE). FlightSpot är inte knutet till eller godkänt av någon av dem.

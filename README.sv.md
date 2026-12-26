# ha-flightspot – FlightSpot för Home Assistant

🇬🇧 [English](README.md) · 🇸🇪 **Svenska**

Se flygen som passerar över ett område (10 km runt hemmet som standard), eller följ ett visst flyg, på en karta i Home Assistant.

> **Obs:** Det här är ett fristående hobbyprojekt. Det är **inte** knutet till, godkänt av eller sponsrat av adsb.fi, Airplanes.live, adsb.lol, OpenSky Network eller något flygbolag. Se [friskrivningen](#friskrivning).
>
> **Version 1.1.0-beta.** Skapa gärna ett ärende om något ser fel ut.

- 🗺️ **Kartkort** (`custom:flightspot-card`) som följer med. Planen pekar dit de flyger, färgas efter höjd, lämnar ett spår och rör sig även mellan uppdateringarna. Tryck på ett för rutt, flygplanstyp, höjd och fart.
- 📍 **Områden**: så många du vill, radie 1–250 km.
- ✈️ **Flyg**: på flightnummer, anropssignal, registrering eller ICAO-adress.
- 🔎 **Följkort** (`custom:flightspot-follow-card`): skriv in ett flyg och följ det på en karta, i högst 120 minuter.
- ⏰ **När det ska följas**: alltid, på bestämda dagar och tider, eller bara när kartan är öppen. Varje område och flyg kan ha ett eget val och har reglaget **Följ**.
- 🔔 **Händelser** när ett flyg kommer in i eller lämnar ett område, för automationer.
- 🌍 Svenska och engelska.

---

## 1. Installera integrationen

### Alternativ A – Marketplace (Home Assistant 2026.11 och senare, rekommenderas)

1. Gå till **Inställningar → Marketplace**.
2. Välj **Lägg till från länk** uppe till höger.
3. Ange `fredrikrudin/ha-flightspot` och välj **Lägg till**. Om du får frågan om typ, välj **Integration**.
4. Installera **FlightSpot** och starta om Home Assistant.

### Alternativ A2 – HACS (Home Assistant 2026.3 till 2026.10)

1. Öppna **HACS** → menyn (⋮) → **Custom repositories**.
2. Lägg till `https://github.com/fredrikrudin/ha-flightspot` med typen **Integration**.
3. Sök efter **FlightSpot**, klicka på **Download** och starta om Home Assistant.

### Alternativ B – manuellt

1. Ladda ner repot.
2. Kopiera `custom_components/flightspot` till `<config>/custom_components/`.
3. Starta om Home Assistant.

## 2. Installationsguide

**Inställningar → Enheter och tjänster → Lägg till integration → "FlightSpot"**

1. **Källa** – varifrån positionerna hämtas. adsb.fi rekommenderas och kräver inget konto.
2. **Första området** – dra markören på kartan och ställ in radien. Den börjar på 10 km runt hemmet.

Fler lägger du sedan till med **Lägg till område** och **Lägg till flyg** på integrationens sida. Uppdateringsintervallet är 15 sekunder som standard och minst 10.

## 3. Källor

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

## 4. Inställningar: när det ska följas

**Inställningar → Enheter och tjänster → FlightSpot → ⚙**

| Val | |
|---|---|
| Alltid | Dygnet runt. |
| På bestämda tider | Dagar, från och till. 22:00–06:00 går över midnatt. |
| Bara när kartan är öppen | Startar när ett FlightSpot-kort visas på en skärm och slutar när det sista stängs. |

Det gäller allt som står på **Som i inställningarna**. Ett område eller flyg kan ha ett eget val, till exempel ett flyg som du bara följer på fredagar 07:00–10:00.

Reglaget **Följ** stänger av ett område eller flyg helt, oavsett inställningarna. Under pausen skickar FlightSpot inga anrop för det. Använd reglaget i en automation, till exempel för att bara följa när någon är hemma.

## 5. Kortet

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

### Följkortet

```yaml
type: custom:flightspot-follow-card
```

Skriv ett flightnummer, en anropssignal, en registrering eller en ICAO-adress och välj **Följ**. Kartan håller planet i mitten. Dra i kartan för att se dig omkring, och gå tillbaka till planet med knappen under zoomknapparna. **Sluta** avslutar.

- Det följer ett flyg i taget. Alla skärmar visar samma flyg, och ett nytt ersätter det.
- Det slutar av sig självt efter den längsta tiden, räknat från att du väljer **Följ**, även om flyget inte syns än. Det fortsätter efter en omstart om det finns tid kvar.
- Det fungerar oavsett vad som är valt under **När ska det följas**.

Ställs in i integrationens inställningar (⚙):

| Inställning | Standard | |
|---|---|---|
| Längsta tid för följkortet | 120 min | 10–1440 minuter. |
| Standardzoom för följkortet | 9 | 3 visar en världsdel, 9 en region, 13 en tätort. |

Kortet har valen `title`, `height`, `map_style`, `units` och `show_trails` från tabellen ovan.

I automationer använder du åtgärderna `flightspot.follow` (`flight`, och `minutes` för en kortare tid) och `flightspot.stop_following`.

## 6. Hitta ett flyg

Flygplan sänder en **anropssignal**, inte flightnumret. FlightSpot översätter SK1415 till SAS1415 för ett hundratal flygbolag. Vissa flyg har en anropssignal med andra tecken, som SAS42E. De hittas inte på flightnumret: ange anropssignalen, registreringen eller ICAO-adressen i stället.

Ett flyg syns när det är i luften inom räckhåll för en mottagare. Täckningen är gles över haven och på låg höjd långt från städer. Ett flyg som försvinner ligger kvar i grått på kartan i 30 minuter.

## 7. Entiteter och händelser

Entiteternas ID följer namnet och språket i Home Assistant.

| Område | |
|---|---|
| Flyg i området | Antal flyg. Attributet `flights` har alla, närmast först. |
| Närmaste flyg | Anropssignal, med detaljer som attribut. |
| Följ | Reglage. |

| Flyg | |
|---|---|
| `device_tracker.…` | Position. Fungerar även på Home Assistants egen karta. |
| Status | `airborne`, `on_ground`, `not_visible`, `paused`, `idle` (följkortet utan flyg) |
| Höjd, Fart, Avstånd från hemmet | |
| Följ | Reglage. |

Flyget på följkortet har samma entiteter som andra flyg, men inget reglage, på enheten **Följt flyg**.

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

## 8. Integritet

- Källan får mitten av varje område avrundad till ungefär 1 km, aldrig din exakta position. Den får också flygen du söker efter.
- Med **Visa från och till** slås anropssignaler upp hos adsb.lol. Rutterna är de vanliga och kan därför vara fel. Rutter som inte stämmer med planets position visas inte.
- Kortet hämtar kartbilder från OpenStreetMap, som därför ser vilken del av kartan du tittar på.

## Felsökning

- **Flyget hittas inte** – det kan ha en annan anropssignal än flightnumret, se [Hitta ett flyg](#6-hitta-ett-flyg). Statussensorns attribut `searching_for` visar vad FlightSpot letar efter.
- **"Ingen kontakt med källan"** – källan ligger nere eller dess gräns är nådd. FlightSpot försöker igen av sig självt. En annan källa väljer du under **⋮ → Konfigurera om**.
- **"Pausad" på kartan** – reglaget **Följ** är av, eller så är det utanför de valda tiderna.
- **Något annat** – ladda ner diagnostik (**⋮ → Ladda ner diagnostik** på integrationen) och bifoga den i ett ärende. Nycklar och områdenas positioner är borttagna.

## Friskrivning

FlightSpot är ett fristående, icke-kommersiellt hobbyprojekt.

- Det är **inte utvecklat, godkänt, sponsrat eller supportat** av adsb.fi, Airplanes.live, adsb.lol, OpenSky Network, OpenStreetMap eller något flygbolag. Namnen används bara för att beskriva varifrån uppgifterna kommer och vilka flyg de gäller.
- Uppgifterna kommer i befintligt skick från frivilligas mottagare. De kan vara sena, felaktiga eller saknas. **Använd dem aldrig för navigering eller säkerhet.**
- Du använder den källa du väljer enligt dess egna villkor och ansvarar för din användning.
- Programvaran tillhandahålls utan garanti.

## Ändringslogg

Alla ändringar per version finns i [CHANGELOG.sv.md](CHANGELOG.sv.md) (engelska: [CHANGELOG.md](CHANGELOG.md)).

## Licens

[CC BY-NC 4.0](LICENSE) – fritt att använda, dela och anpassa för icke-kommersiella ändamål med angivande av upphov.

Positioner från [adsb.fi](https://adsb.fi), [Airplanes.live](https://airplanes.live), [adsb.lol](https://adsb.lol) eller [The OpenSky Network](https://opensky-network.org), rutter från adsb.lol (ODbL). Kartdata © [OpenStreetMaps](https://www.openstreetmap.org/copyright) bidragsgivare. Innehåller [Leaflet](https://leafletjs.com) 1.9.4 (BSD 2-Clause, se `www/LEAFLET_LICENSE`). Ikonen `mdi:airplane-marker` kommer från [Material Design Icons](https://pictogrammers.com/library/mdi/).

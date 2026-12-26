/*
 * FlightSpot card - flights on a map for Home Assistant.
 * Part of https://github.com/fredrikrudin/ha-flightspot, CC BY-NC 4.0.
 * Uses Leaflet (BSD-2-Clause, see LEAFLET_LICENSE).
 *
 * type: custom:flightspot-card
 * entities:                      # optional, all areas and flights otherwise
 *   - sensor.flightspot_flights_in_area
 *   - device_tracker.sk1415
 * title: FlightSpot
 * height: 360                    # map height in pixels
 * map_style: auto | light | dark
 * units: auto | metric | aviation
 * show_list: true
 * show_trails: true
 * max_rows: 8
 *
 * type: custom:flightspot-follow-card
 * title, height, map_style, units and show_trails as above. Longest time and zoom are set in the integration's settings.
 */
import * as L from "./leaflet.js";

const BASE = new URL(".", import.meta.url).href;
const ICON = "mdi:airplane-marker";
const PLANE = "M20.56 3.91C21.15 4.5 21.15 5.45 20.56 6.03L16.67 9.92L18.79 19.11L17.38 20.53L13.5 13.1L9.6 17L9.96 19.47L8.89 20.53L7.13 17.35L3.94 15.58L5 14.5L7.5 14.87L11.37 11L3.94 7.09L5.36 5.68L14.55 7.8L18.44 3.91C19 3.33 20 3.33 20.56 3.91Z";
const MAX_GLIDE = 90; // seconds a plane keeps moving on the map without a new position

const TEXT = {
  en: {
    none: "No flights right now", not_visible: "Not visible right now", ground: "On the ground", unavailable: "No contact with the source",
    paused_switch: "Paused: Follow is off", paused_times: "Paused: outside the set times", paused_map_open: "Starting…", paused_idle: "",
    follow: "Follow", stop: "Stop", placeholder: "E.g. SK1415", hint: "Enter a flight number, callsign or registration", looking: "Looking for", not_yet: "It isn't visible right now", left: "left", failed: "That didn't work",
    no_entity: "No FlightSpot area or flight found. Add the FlightSpot integration first.", recenter: "Show everything",
    route: "Route", reg: "Registration", type: "Aircraft", alt: "Altitude", speed: "Speed", climb: "Climb", dist: "Distance",
    squawk: "Squawk", emergency: "Emergency", home: "Home", more: "more", last_seen: "Last known position", flights: "flights", flight: "flight",
  },
  sv: {
    none: "Inga flyg just nu", not_visible: "Syns inte just nu", ground: "På marken", unavailable: "Ingen kontakt med källan",
    paused_switch: "Pausad: Följ är av", paused_times: "Pausad: utanför de valda tiderna", paused_map_open: "Startar…", paused_idle: "",
    follow: "Följ", stop: "Sluta", placeholder: "T.ex. SK1415", hint: "Skriv ett flightnummer, en anropssignal eller en registrering", looking: "Letar efter", not_yet: "Det syns inte just nu", left: "kvar", failed: "Det gick inte",
    no_entity: "Inget område eller flyg från FlightSpot hittades. Lägg till integrationen FlightSpot först.", recenter: "Visa allt",
    route: "Rutt", reg: "Registrering", type: "Flygplan", alt: "Höjd", speed: "Fart", climb: "Stig", dist: "Avstånd",
    squawk: "Transponder", emergency: "Nödläge", home: "Hem", more: "till", last_seen: "Senast kända position", flights: "flyg", flight: "flyg",
  },
};

const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const label = (f) => f.callsign || f.registration || f.icao24;
const color = (f) => {
  if (f.stale || f.on_ground) return "#7a7f87";
  // Low = orange, cruise = violet
  return `hsl(${Math.round(25 + Math.min(1, Math.max(0, f.altitude ?? 0) / 12000) * 250)} 85% 45%)`;
};
const place = (a) => a.iata || a.icao || "?";

class FlightSpotCard extends HTMLElement {
  static getStubConfig() { return {}; }

  static getConfigForm() {
    const opts = (o) => ({ select: { mode: "dropdown", options: o.map(([value, l]) => ({ value, label: l })) } });
    return {
      schema: [
        { name: "entities", selector: { entity: { multiple: true, filter: [
          { integration: "flightspot", domain: "device_tracker" }, { integration: "flightspot", domain: "sensor" }] } } },
        { name: "title", selector: { text: {} } },
        { name: "", type: "grid", schema: [
          { name: "height", default: 360, selector: { number: { min: 150, max: 1200, step: 10, unit_of_measurement: "px", mode: "box" } } },
          { name: "max_rows", default: 8, selector: { number: { min: 1, max: 100, mode: "box" } } },
          { name: "map_style", default: "auto", selector: opts([["auto", "Auto"], ["light", "Light"], ["dark", "Dark"]]) },
          { name: "units", default: "auto", selector: opts([["auto", "Auto"], ["metric", "m, km/h"], ["aviation", "ft, kt"]]) },
          { name: "show_list", default: true, selector: { boolean: {} } },
          { name: "show_trails", default: true, selector: { boolean: {} } },
        ] },
      ],
      computeLabel: (s) => ({
        entities: "Areas and flights (all if empty)", title: "Title", height: "Map height", max_rows: "Rows in the list",
        map_style: "Map style", units: "Units", show_list: "Show list", show_trails: "Show trails",
      })[s.name],
    };
  }

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._markers = new Map();
    this._shapes = new Map();
    this._seen = new Map();
  }

  setConfig(config) {
    if (config.entities && !Array.isArray(config.entities)) throw new Error("entities must be a list");
    this._config = {
      title: "FlightSpot", height: 360, map_style: "auto", units: "auto", show_list: true, show_trails: true, max_rows: 8, ...config,
    };
    this._key = null;
    if (this._map) { this._applyConfig(); this._update(); this._watch(); }
  }

  getCardSize() { return Math.ceil(this._config.height / 50) + 2; }
  getGridOptions() { return { columns: 12, min_columns: 6 }; }

  set hass(hass) {
    this._hass = hass;
    if (!this._map) return;
    this._update();
    this._watch();
  }

  connectedCallback() {
    if (!this._map) this._build();
    this._resize = new ResizeObserver(() => {
      this._map.invalidateSize({ animate: false });
      if (!this._fitted) this._fit();
    });
    this._resize.observe(this._mapEl);
    this._timer = setInterval(() => this._glide(), 1000);
    if (this._hass) { this._update(); this._watch(); }
  }

  disconnectedCallback() {
    this._resize?.disconnect();
    clearInterval(this._timer);
    this._unwatch();
  }

  // Tell the integration which areas and flights are on screen, for "only while the map is open"
  _watch() {
    if (!this.isConnected || !this._hass?.connection) return;
    const ids = this._sources().map((s) => s.entity_id).sort();
    const key = ids.join();
    if (key === this._watchKey) return;
    this._unwatch();
    if (!ids.length) return;
    this._watchKey = key;
    this._watching = this._hass.connection.subscribeMessage(() => {}, { type: "flightspot/viewing", entity_ids: ids });
    this._watching.catch(() => { if (this._watchKey === key) this._watchKey = null; });
  }

  _unwatch() {
    this._watching?.then((stop) => stop()).catch(() => {});
    this._watching = this._watchKey = null;
  }

  _t(key) { return (TEXT[(this._hass?.locale?.language || this._hass?.language || "en").slice(0, 2)] || TEXT.en)[key]; }

  _sources() {
    const states = this._hass.states;
    const wanted = this._config.entities?.map((e) => (typeof e === "string" ? e : e.entity));
    return (wanted?.length ? wanted.map((id) => states[id]) : Object.values(states))
      .filter((s) => s && (wanted?.length || !s.attributes.follow) && (s.attributes.flightspot || (wanted?.length && s.state === "unavailable")));
  }

  _build() {
    this.shadowRoot.innerHTML = `
      <link rel="stylesheet" href="${BASE}leaflet.css">
      <style>
        ha-card { overflow: hidden; }
        header { display: flex; align-items: center; gap: 10px; padding: 12px 16px; font-size: 1.15em; font-weight: 500; }
        header ha-icon { color: var(--primary-color); }
        header .count { margin-left: auto; font-size: .85em; font-weight: 400; color: var(--secondary-text-color); }
        .map { position: relative; isolation: isolate; background: var(--secondary-background-color); }
        #map { height: 100%; background: transparent; font: inherit; }
        .dark .leaflet-tile-pane { filter: invert(1) hue-rotate(180deg) brightness(.9) contrast(.85) saturate(.5); }
        .note { position: absolute; z-index: 500; top: 10px; left: 50%; transform: translateX(-50%); max-width: 75%; padding: 6px 12px;
          border-radius: 16px; background: var(--card-background-color, #fff); color: var(--primary-text-color); font-size: .9em;
          box-shadow: 0 1px 5px rgba(0,0,0,.35); text-align: center; }
        .note[hidden], .list:empty { display: none; }
        .plane { display: grid; place-items: center; }
        .plane svg { width: 28px; height: 28px; stroke: #fff; stroke-width: 1.2; paint-order: stroke; filter: drop-shadow(0 1px 1px rgba(0,0,0,.4)); }
        .plane.on svg { width: 36px; height: 36px; }
        .leaflet-tooltip { padding: 1px 6px; font-size: 11px; font-weight: 600; background: var(--card-background-color, #fff);
          color: var(--primary-text-color); border: 0; }
        .leaflet-tooltip::before { display: none; }
        .leaflet-popup-content-wrapper, .leaflet-popup-tip { background: var(--card-background-color, #fff); color: var(--primary-text-color); }
        .leaflet-popup-content { margin: 12px 16px; line-height: 1.4; }
        .leaflet-bar a { background: var(--card-background-color, #fff); color: var(--primary-text-color); border-color: var(--divider-color); }
        .leaflet-control-attribution { background: color-mix(in srgb, var(--card-background-color, #fff) 80%, transparent) !important;
          color: var(--secondary-text-color); }
        .leaflet-control-attribution a, .leaflet-container a { color: var(--primary-color); }
        .leaflet-container .leaflet-bar a { color: var(--primary-text-color); }
        dl { display: grid; grid-template-columns: auto auto; gap: 2px 14px; margin: 6px 0 0; }
        dt { color: var(--secondary-text-color); } dd { margin: 0; }
        .alarm { color: var(--error-color); font-weight: 600; }
        .list { padding: 6px 0; }
        button.row { display: grid; grid-template-columns: 24px minmax(0,1fr) auto; gap: 0 12px; align-items: center; width: 100%;
          padding: 7px 16px; border: 0; background: none; color: inherit; font: inherit; text-align: left; cursor: pointer; }
        button.row:hover, button.row.on { background: var(--secondary-background-color); }
        button.row:focus-visible { outline: 2px solid var(--primary-color); outline-offset: -2px; }
        .row svg { width: 22px; height: 22px; }
        .row b { font-weight: 500; } .row small, .more { color: var(--secondary-text-color); font-size: .86em; }
        .row div { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
        .row .right { text-align: right; }
        .more { padding: 4px 16px; }
      </style>
      <ha-card>
        <header><ha-icon icon="${ICON}"></ha-icon><span class="title"></span><span class="count"></span></header>
        <div class="map"><div id="map"></div><div class="note" hidden></div></div>
        <div class="list"></div>
      </ha-card>`;
    const $ = (q) => this.shadowRoot.querySelector(q);
    this._mapEl = $("#map");
    this._listEl = $(".list");
    this._noteEl = $(".note");
    // The link element loads after the map is made: measure again when it has
    $("link").addEventListener("load", () => this._map.invalidateSize());
    this._map = L.map(this._mapEl, { zoomControl: true, scrollWheelZoom: false, zoomSnap: 0.25 }).setView([59.65, 17.92], 9);
    this._map.on("focus", () => this._map.scrollWheelZoom.enable());
    this._map.on("blur", () => this._map.scrollWheelZoom.disable());
    this._map.on("popupclose", () => { if (!this._closing) this._select(null); });
    // OpenStreetMap needs to know which site asks; Home Assistant hides that by default
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19, referrerPolicy: "strict-origin-when-cross-origin",
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a>',
    }).addTo(this._map);
    this._map.attributionControl.setPrefix(false);
    const Recenter = L.Control.extend({
      onAdd: () => {
        const box = L.DomUtil.create("div", "leaflet-bar");
        box.innerHTML = '<a href="#" role="button"><svg viewBox="0 0 24 24" width="18" height="18" style="margin:6px" fill="currentColor"><path d="M5 5h5v2H7v3H5V5m9 0h5v5h-2V7h-3V5m3 9h2v5h-5v-2h3v-3m-7 3v2H5v-5h2v3h3Z"/></svg></a>';
        this._recenter = box.firstChild;
        L.DomEvent.disableClickPropagation(box);
        this._recenter.addEventListener("click", (e) => { e.preventDefault(); this._select(null); this._fit(); });
        return box;
      },
    });
    new Recenter({ position: "topleft" }).addTo(this._map);
    this._applyConfig();
  }

  _applyConfig() {
    this.shadowRoot.querySelector(".map").style.height = `${Number(this._config.height) || 360}px`;
    this.shadowRoot.querySelector(".title").textContent = this._config.title;
    this._fitted = false;
  }

  _units() {
    const { units } = this._config;
    const metric = units === "metric" || (units === "auto" && this._hass.config?.unit_system?.length !== "mi");
    const n = (v, f, u) => (v == null ? "–" : `${Math.round(v * f).toLocaleString(this._hass.locale?.language)} ${u}`);
    return {
      alt: (v) => (metric ? n(v, 1, "m") : n(v, 3.28084, "ft")),
      speed: (v) => (metric ? n(v, 1, "km/h") : n(v, 0.539957, "kt")),
      dist: (v) => (v == null ? "–" : metric ? `${v} km` : `${(v * (units === "aviation" ? 0.539957 : 0.621371)).toFixed(1)} ${units === "aviation" ? "nm" : "mi"}`),
      climb: (v) => (metric ? `${v > 0 ? "+" : ""}${v} m/s` : n(v, 196.85, "ft/min")),
    };
  }

  _update() {
    const hass = this._hass;
    const dark = this._config.map_style === "dark" || (this._config.map_style === "auto" && hass.themes?.darkMode);
    this._mapEl.classList.toggle("dark", !!dark);
    const sources = this._sources();
    const key = sources.map((s) => s.entity_id + s.last_updated + s.state).join() + (hass.locale?.language || "");
    if (key === this._key && sources.length) return;
    this._key = key;
    this._recenter.title = this._t("recenter");

    const now = Date.now();
    const flights = new Map();
    const notes = [];
    const shapes = new Set();
    const credits = new Map();
    for (const s of sources) {
      const a = s.attributes;
      if (s.state === "unavailable" || !a.flightspot) { notes.push(this._t("unavailable")); continue; }
      if (/^https:\/\//.test(a.source_url || "")) credits.set(a.source_url, a.source);
      if (a.flightspot === "area") {
        shapes.add(s.entity_id);
        this._circle(s.entity_id, a);
      }
      if (a.paused) { if (a.paused !== "idle") notes.push(this._t(`paused_${a.paused}`)); continue; }
      const stamp = `${s.entity_id}${s.last_updated}`;
      for (const f of a.flights || []) {
        const old = this._seen.get(f.icao24);
        // Positions from an update already shown keep their first time
        const at = old && old.lat === f.latitude && old.lon === f.longitude ? old.at : now - (f.age || 0) * 1000;
        this._seen.set(f.icao24, { lat: f.latitude, lon: f.longitude, at, stamp });
        const known = flights.get(f.icao24);
        if (!known || a.flightspot === "flight") {
          flights.set(f.icao24, { ...f, at, stale: a.flightspot === "flight" && !a.visible, followed: a.flightspot === "flight" });
        }
      }
      if (a.flightspot === "flight" && !a.visible) notes.push(`${a.friendly_name}: ${this._t("not_visible").toLowerCase()}`);
    }
    for (const id of this._seen.keys()) if (!flights.has(id)) this._seen.delete(id);
    for (const [id, shape] of this._shapes) if (!shapes.has(id)) { shape.remove(); this._shapes.delete(id); }
    this._flights = [...flights.values()].sort((a, b) => b.followed - a.followed || a.distance - b.distance);

    if (!sources.length) notes.push(this._t("no_entity"));
    else if (!notes.length && !flights.size) notes.push(this._t("none"));
    this._noteEl.textContent = [...new Set(notes)].join(" · ");
    this._noteEl.hidden = !notes.length;
    this.shadowRoot.querySelector(".count").textContent =
      flights.size ? `${flights.size} ${this._t(flights.size === 1 ? "flight" : "flights")}` : "";
    this._credit(credits);
    this._home();
    this._drawFlights(flights);
    this._drawList();
    if (!this._fitted) this._fit();
    else this._keepInView();
  }

  _credit(credits) {
    const html = [...credits].map(([url, name]) => `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(name)}</a>`).join(", ");
    if (html === this._creditHtml) return;
    if (this._creditHtml) this._map.attributionControl.removeAttribution(this._creditHtml);
    if (html) this._map.attributionControl.addAttribution(html);
    this._creditHtml = html;
  }

  _circle(id, a) {
    const center = [a.center_latitude, a.center_longitude];
    const accent = getComputedStyle(this).getPropertyValue("--primary-color").trim() || "#03a9f4";
    let circle = this._shapes.get(id);
    if (!circle) {
      circle = L.circle(center, { radius: a.radius_km * 1000, weight: 2, fillOpacity: 0.07, interactive: false }).addTo(this._map);
      this._shapes.set(id, circle);
    }
    circle.setLatLng(center).setRadius(a.radius_km * 1000).setStyle({ color: accent });
  }

  _home() {
    const { latitude, longitude } = this._hass.config || {};
    if (latitude == null) return;
    if (!this._homeMarker) {
      this._homeMarker = L.marker([latitude, longitude], {
        keyboard: false, interactive: false, zIndexOffset: -1000,
        icon: L.divIcon({ className: "", iconSize: [22, 22], html: '<svg viewBox="0 0 24 24" width="22" height="22" fill="#fff" style="background:#546e7a;border-radius:50%;padding:3px;box-sizing:border-box"><path d="M10 20v-6h4v6h5v-8h3L12 3 2 12h3v8z"/></svg>' }),
      }).addTo(this._map);
    }
    this._homeMarker.setLatLng([latitude, longitude]);
  }

  _svg(f) {
    return `<svg viewBox="0 0 24 24" fill="${color(f)}" style="transform:rotate(${(Number(f.track) || 0) - 45}deg)"><path d="${PLANE}"/></svg>`;
  }

  _drawFlights(flights) {
    for (const [id, m] of this._markers) {
      if (flights.has(id)) continue;
      // Forget it first: removing a tapped plane closes its popup, and that would draw its icon again
      this._markers.delete(id);
      m.trail?.remove();
      m.marker.remove();
    }
    for (const [id, f] of flights) {
      let m = this._markers.get(id);
      if (!m) {
        m = { marker: L.marker([f.latitude, f.longitude], { icon: this._icon(f), title: label(f), alt: label(f) }).addTo(this._map) };
        m.marker.bindTooltip("", { permanent: true, direction: "bottom", offset: [0, 12] });
        m.marker.bindPopup("", { autoPan: false });
        m.marker.on("popupopen", () => {
          this._select(id);
          // Room for the popup above the plane
          this._map.panInside(m.marker.getLatLng(), { paddingTopLeft: [120, 240], paddingBottomRight: [120, 40] });
        });
        this._markers.set(id, m);
      }
      m.flight = f;
      m.marker.setIcon(this._icon(f));
      m.marker.setTooltipContent(esc(label(f)));
      m.marker.setPopupContent(this._details(f));
      const trail = this._config.show_trails ? f.trail || [] : [];
      if (trail.length > 1) {
        m.trail ??= L.polyline([], { weight: 2.5, opacity: 0.7, interactive: false }).addTo(this._map);
        m.trail.setLatLngs(trail).setStyle({ color: color(f) });
      } else { m.trail?.remove(); m.trail = null; }
    }
    this._glide();
  }

  _icon(f) {
    const on = f.icao24 === this._selected;
    return L.divIcon({ className: `plane${on ? " on" : ""}`, iconSize: [36, 36], html: this._svg(f) });
  }

  // Between updates the planes continue with the same speed and heading
  _glide() {
    for (const { marker, flight: f } of this._markers.values()) {
      let lat = f.latitude, lon = f.longitude;
      if (!f.stale && !f.on_ground && f.speed && f.track != null) {
        const km = (f.speed / 3600) * Math.min(MAX_GLIDE, Math.max(0, (Date.now() - f.at) / 1000));
        const t = (f.track * Math.PI) / 180;
        lat += (km * Math.cos(t)) / 111.2;
        lon += (km * Math.sin(t)) / (111.2 * Math.max(0.01, Math.cos((lat * Math.PI) / 180)));
      }
      marker.setLatLng([lat, lon]);
    }
  }

  _routeText(f) { return f.route ? `${place(f.route.from)} → ${place(f.route.to)}` : ""; }

  _details(f) {
    const u = this._units();
    const rows = [];
    const add = (k, v, cls = "") => { if (v) rows.push(`<dt>${esc(this._t(k))}</dt><dd class="${cls}">${esc(v)}</dd>`); };
    if (f.emergency) add("emergency", f.emergency, "alarm");
    if (f.route) add("route", `${f.route.from.city || place(f.route.from)} → ${f.route.to.city || place(f.route.to)}`);
    add("type", f.type_name || f.type);
    add("reg", f.registration);
    add("alt", f.on_ground ? this._t("ground") : u.alt(f.altitude));
    add("speed", u.speed(f.speed));
    if (f.vertical_rate) add("climb", u.climb(f.vertical_rate));
    add("dist", u.dist(f.distance));
    add("squawk", f.squawk);
    return `<b>${esc(label(f))}</b>${f.stale ? `<br><small>${esc(this._t("last_seen"))}</small>` : ""}<dl>${rows.join("")}</dl>`;
  }

  _drawList() {
    const focused = this.shadowRoot.activeElement?.dataset?.id;
    this._listEl.innerHTML = "";
    if (!this._config.show_list) return;
    const u = this._units();
    const max = Number(this._config.max_rows) || 8;
    for (const f of this._flights.slice(0, max)) {
      const row = document.createElement("button");
      row.className = `row${f.icao24 === this._selected ? " on" : ""}`;
      row.dataset.id = f.icao24;
      const sub = [f.type_name || f.type, f.registration !== label(f) && f.registration].filter(Boolean).join(" · ");
      row.innerHTML = `${this._svg(f)}<div><b>${esc(label(f))}</b> ${esc(this._routeText(f))}<br><small>${esc(sub) || "&nbsp;"}</small></div>
        <div class="right">${esc(f.on_ground ? this._t("ground") : u.alt(f.altitude))}<br><small>${esc(u.speed(f.speed))} · ${esc(u.dist(f.distance))}</small></div>`;
      row.addEventListener("click", () => {
        const m = this._markers.get(f.icao24);
        if (!m) return;
        m.marker.openPopup();
      });
      this._listEl.append(row);
      if (f.icao24 === focused) row.focus();
    }
    if (this._flights.length > max) {
      const more = document.createElement("div");
      more.className = "more";
      more.textContent = `+ ${this._flights.length - max} ${this._t("more")}`;
      this._listEl.append(more);
    }
  }

  _select(id) {
    if (this._selected === id) return;
    const before = this._selected;
    this._selected = id;
    for (const i of [before, id]) {
      const m = i && this._markers.get(i);
      if (m) m.marker.setIcon(this._icon(m.flight));
    }
    this._listEl.querySelectorAll(".row").forEach((r) => r.classList.toggle("on", r.dataset.id === id));
    if (!id) { this._closing = true; this._map.closePopup(); this._closing = false; }
  }

  _fit() {
    if (!this._hass || !this._mapEl.clientHeight || !this._mapEl.clientWidth) return;
    const bounds = L.latLngBounds([]);
    for (const c of this._shapes.values()) bounds.extend(c.getBounds());
    for (const { flight } of this._markers.values()) if (flight.followed || !this._shapes.size) bounds.extend([flight.latitude, flight.longitude]);
    if (!bounds.isValid() && this._homeMarker) bounds.extend(this._homeMarker.getLatLng());
    if (!bounds.isValid()) return;
    this._map.fitBounds(bounds, { padding: [14, 14], maxZoom: 11, animate: false });
    this._fitted = true;
    this._followedKey = this._followed();
  }

  _followed() { return [...this._markers].filter(([, m]) => m.flight.followed).map(([id]) => id).join(); }

  // A followed flight that appears, or flies out of the picture, moves the map
  _keepInView() {
    if (this._followed() !== this._followedKey) { this._fit(); return; }
    if (this._shapes.size) return;
    const followed = [...this._markers.values()].filter((m) => m.flight.followed);
    if (followed.length === 1 && !this._map.getBounds().contains(followed[0].marker.getLatLng())) {
      this._map.panTo(followed[0].marker.getLatLng());
    }
  }
}

// One flight, typed in on the card. The integration keeps it, so every screen shows the same flight.
class FlightSpotFollowCard extends FlightSpotCard {
  static getConfigForm() {
    const form = super.getConfigForm();
    form.schema = form.schema.filter((s) => s.name !== "entities");
    form.schema.find((s) => s.type === "grid").schema = form.schema.find((s) => s.type === "grid").schema
      .filter((s) => !["max_rows", "show_list"].includes(s.name));
    return form;
  }

  setConfig(config) {
    super.setConfig({ ...config, title: config.title ?? null, entities: undefined, show_list: true, max_rows: 1 });
  }

  _sources() {
    return Object.values(this._hass.states).filter((s) => s.attributes.follow && s.attributes.flightspot === "flight").slice(0, 1);
  }

  _follow() { return this._sources()[0]?.attributes.follow; }

  _build() {
    super._build();
    const root = this.shadowRoot;
    const style = document.createElement("style");
    style.textContent = `
      form { display: flex; gap: 8px; padding: 0 16px 12px; }
      input { flex: 1; min-width: 0; box-sizing: border-box; height: 44px; padding: 0 14px; font: inherit; font-size: 16px; text-transform: uppercase;
        color: var(--primary-text-color); background: var(--secondary-background-color); border: 1px solid var(--divider-color); border-radius: 10px; }
      input::placeholder { text-transform: none; color: var(--secondary-text-color); }
      input:focus-visible, form button:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 1px; }
      form button { height: 44px; padding: 0 18px; border: 0; border-radius: 10px; font: inherit; font-weight: 500; cursor: pointer;
        color: var(--text-primary-color, #fff); background: var(--primary-color); }
      form button.stop { color: var(--primary-text-color); background: var(--secondary-background-color); border: 1px solid var(--divider-color); }
      form button:disabled { opacity: .5; cursor: default; }
      [hidden] { display: none !important; }
      .error { padding: 0 16px 12px; color: var(--error-color); }`;
    root.append(style);
    const form = document.createElement("form");
    form.innerHTML = `<input type="text" autocomplete="off" autocapitalize="characters" spellcheck="false" enterkeyhint="go" maxlength="12">
      <button type="submit" class="go"></button><button type="button" class="stop" hidden></button>`;
    const error = document.createElement("div");
    error.className = "error";
    error.setAttribute("role", "alert");
    error.hidden = true;
    root.querySelector("header").after(form, error);
    this._input = form.querySelector("input");
    this._go = form.querySelector(".go");
    this._stop = form.querySelector(".stop");
    this._error = error;
    this._input.addEventListener("input", () => { this._go.disabled = !this._input.value.trim(); });
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      const flight = this._input.value.trim();
      if (flight) this._call("follow", { flight }).then((ok) => { if (ok) { this._input.value = ""; this._go.disabled = true; this._input.blur(); } });
    });
    this._stop.addEventListener("click", () => this._call("stop_following", {}));
    this._go.disabled = true;
    // Moving the map by hand stops it from following, the button starts it again
    this._map.on("dragstart", () => { this._free = true; });
    this._recenter.addEventListener("click", () => { this._free = false; });
  }

  async _call(service, data) {
    this._error.hidden = true;
    try {
      await this._hass.callService("flightspot", service, data, undefined, false);
      return true;
    } catch (err) {
      this._error.textContent = err?.message?.replace(/^Validation error: /, "") || this._t("failed");
      this._error.hidden = false;
      return false;
    }
  }

  _applyConfig() {
    super._applyConfig();
    this._setTitle();
  }

  _setTitle() {
    const title = this._config.title ?? (this._hass ? { sv: "Följ flyg" }[(this._hass.locale?.language || this._hass.language || "en").slice(0, 2)] ?? "Follow a flight" : "");
    this.shadowRoot.querySelector(".title").textContent = title;
  }

  _update() {
    const follow = this._follow();
    const round = follow ? `${follow.query}${follow.until}` : "";
    if (round !== this._round) {
      this._round = round;
      this._free = false;
      this._fitted = false;
    }
    super._update();
    this._setTitle();
    this._input.placeholder = this._t("placeholder");
    this._input.setAttribute("aria-label", this._t("hint"));
    this._go.textContent = this._t("follow");
    this._stop.textContent = this._t("stop");
    this._stop.hidden = !follow?.query;
    if (follow && this._hass.states && this._sources()[0].state !== "unavailable" && !this._flights?.length) {
      this._noteEl.textContent = follow.query ? `${this._t("looking")} ${follow.query}. ${this._t("not_yet")}` : this._t("hint");
      this._noteEl.hidden = false;
    }
    this._clock();
  }

  _clock() {
    const follow = this._hass && this._follow();
    const minutes = follow?.until ? Math.ceil((Date.parse(follow.until) - Date.now()) / 60000) : 0;
    const text = !follow?.query || minutes <= 0 ? ""
      : `${follow.query} · ${minutes >= 60 ? `${Math.floor(minutes / 60)} h ` : ""}${minutes % 60 || minutes < 60 ? `${minutes % 60} min ` : ""}${this._t("left")}`;
    const el = this.shadowRoot.querySelector(".count");
    if (el.textContent !== text) el.textContent = text;
  }

  _glide() {
    super._glide();
    this._clock();
    const plane = this._plane();
    if (this._fitted && plane && !this._free && !this._selected) this._map.panTo(plane.getLatLng(), { animate: true, duration: 0.9, easeLinearity: 1 });
  }

  _plane() { return this._markers.values().next().value?.marker; }

  _fit() {
    if (!this._hass || !this._mapEl.clientHeight || !this._mapEl.clientWidth) return;
    const zoom = this._follow()?.default_zoom ?? 9;
    const at = this._plane()?.getLatLng() ?? this._homeMarker?.getLatLng();
    if (!at) return;
    this._map.setView(at, zoom, { animate: false });
    // Without a plane this is only a place to wait: go to the flight when it appears
    this._fitted = !!this._plane();
  }

  _keepInView() {}
}

if (!customElements.get("flightspot-follow-card")) customElements.define("flightspot-follow-card", FlightSpotFollowCard);
if (!customElements.get("flightspot-card")) customElements.define("flightspot-card", FlightSpotCard);
window.customCards = window.customCards || [];
window.customCards.push({
  type: "flightspot-follow-card", name: "FlightSpot follow", preview: false,
  description: "Enter a flight and follow it on a map", documentationURL: "https://github.com/fredrikrudin/ha-flightspot",
});
window.customCards.push({
  type: "flightspot-card", name: "FlightSpot", preview: false,
  description: "Flights over an area, or one flight, on a map", documentationURL: "https://github.com/fredrikrudin/ha-flightspot",
});

"""The card in a browser: flights that leave must leave nothing behind on the map.

Needs playwright with Chromium: python tests/card_ghost.py [path to chrome]
"""

import functools
import http.server
from pathlib import Path
import sys
import threading

from playwright.sync_api import sync_playwright

WWW = Path(__file__).parent.parent / "custom_components/flightspot/www"
SETUP = """
customElements.define('ha-card', class extends HTMLElement {});
window.show = (ids) => { window.n = (window.n || 0) + 1; card.hass = { language: 'en', config: { latitude: 59.65, longitude: 17.92, unit_system: { length: 'km' } },
  states: { a: { entity_id: 'sensor.a', state: String(ids.length), last_updated: String(n), attributes: { flightspot: 'area', center_latitude: 59.65,
  center_longitude: 17.92, radius_km: 10, flights: ids.map((id, i) => ({ icao24: id, callsign: id, latitude: 59.6 + i / 50 + n / 500, longitude: 17.9,
  track: 90, speed: 300, altitude: 1000, distance: 5, trail: [[59.6, 17.8], [59.6, 17.9]] })) } } } }; };
window.count = () => ['.plane', '.leaflet-tooltip', '.leaflet-popup', 'path.leaflet-interactive, .leaflet-overlay-pane path']
  .map((q) => card.shadowRoot.querySelectorAll(q).length);
null;
"""


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def main() -> None:
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=WWW))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=sys.argv[1] if len(sys.argv) > 1 else None, args=["--no-proxy-server"])
        page = browser.new_page()
        page.route("**/tile.openstreetmap.org/**", lambda r: r.abort())
        page.goto(f"http://127.0.0.1:{server.server_port}/leaflet.css")
        page.set_content("<body></body>")
        page.evaluate(SETUP)
        page.evaluate("""async (u) => { await import(u); window.card = document.createElement('flightspot-card');
            card.setConfig({}); document.body.append(card); }""", f"http://127.0.0.1:{server.server_port}/flightspot-card.js")
        for how in ("not tapped", "tapped", "tapped, then another tapped"):
            page.evaluate("show(['AAA1', 'BBB2'])")
            if how != "not tapped":
                page.locator("button.row").nth(0).click()
            if "another" in how:
                page.locator("button.row").nth(1).click()
            page.wait_for_timeout(500)
            page.evaluate("show(['AAA1', 'BBB2'])")
            page.evaluate("show([])")
            page.wait_for_timeout(1500)
            planes, labels, popups, lines = page.evaluate("count()")
            print(f"{how}: planes {planes}, labels {labels}, popups {popups}, lines {lines} (the circle)")
            assert (planes, labels, popups, lines) == (0, 0, 0, 1), how
        browser.close()


if __name__ == "__main__":
    main()

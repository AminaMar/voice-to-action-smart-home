"""Fake Home Assistant for development without Docker.
Run:  python ha/mock_server.py        (listens on http://localhost:8123)
- Same REST endpoints and token header as the real Home Assistant (used by ha/client.py).
- Open http://localhost:8123 in a browser for a live dashboard (ha/mock_ui.html)."""
import json
from collections import deque
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = 8123
UI_FILE = Path(__file__).with_name("mock_ui.html")

STATES = {
    "light.kitchen_lights": {"state": "on", "attributes": {"friendly_name": "Kitchen Lights", "brightness": 255}},
    "light.bed_light": {"state": "on", "attributes": {"friendly_name": "Bed Light", "brightness": 255}},
    "light.living_room_rgbww_lights": {"state": "on", "attributes": {"friendly_name": "Living Room Lights", "brightness": 255}},
    "fan.living_room_fan": {"state": "off", "attributes": {"friendly_name": "Living Room Fan"}},
    "switch.decorative_lights": {"state": "on", "attributes": {"friendly_name": "Decorative Lights"}},
    "climate.hvac": {"state": "heat", "attributes": {"friendly_name": "HVAC", "temperature": 21}},
}
ROOMS = {  # only used by the dashboard to group cards
    "light.kitchen_lights": "Kitchen",
    "light.bed_light": "Bedroom",
    "switch.decorative_lights": "Bedroom",
    "light.living_room_rgbww_lights": "Living room",
    "fan.living_room_fan": "Living room",
    "climate.hvac": "Living room",
}
LOG = deque(maxlen=25)  # recent events for the dashboard "Logbook"


def as_json(entity_id):
    s = STATES[entity_id]
    return {"entity_id": entity_id, "state": s["state"], "attributes": s["attributes"]}


def log_event(text):
    LOG.appendleft({"time": datetime.now().strftime("%H:%M:%S"), "text": text})


def call_service(domain, service, data):
    """Change the fake devices like Home Assistant would. Returns changed states."""
    changed = []
    ids = data.get("entity_id", [])
    if isinstance(ids, str):
        ids = [ids]
    for eid in ids:
        if eid not in STATES or not eid.startswith(domain + "."):
            print(f"[mock-HA] WARNING: unknown entity {eid} for {domain}.{service}")
            continue
        s = STATES[eid]
        name = s["attributes"]["friendly_name"]
        before = s["state"]
        on_state = "heat" if domain == "climate" else "on"
        if service == "turn_off":
            s["state"] = "off"
            text = f"{name} turned off"
        elif service == "turn_on":
            s["state"] = on_state
            text = f"{name} turned on"
            if "brightness_pct" in data:
                s["attributes"]["brightness"] = round(int(data["brightness_pct"]) * 255 / 100)
                text = f"{name} set to {int(data['brightness_pct'])}%"
        elif service == "toggle":
            s["state"] = "off" if before != "off" else on_state
            text = f"{name} turned {'off' if s['state'] == 'off' else 'on'}"
        elif service == "set_temperature" and domain == "climate":
            s["attributes"]["temperature"] = data.get("temperature")
            s["state"] = "heat"
            text = f"{name} set to {data.get('temperature')} °C"
        else:
            print(f"[mock-HA] WARNING: unsupported service {domain}.{service}")
            continue
        print(f"[mock-HA] {domain}.{service} -> {eid}: {before} -> {s['state']} {s['attributes']}")
        log_event(text)
        changed.append(as_json(eid))
    return changed


def ui_state():
    entities = []
    for eid, s in STATES.items():
        entities.append({"entity_id": eid, "domain": eid.split(".")[0],
                         "room": ROOMS.get(eid, "Other"), "state": s["state"],
                         "attributes": s["attributes"]})
    return {"entities": entities, "log": list(LOG)}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # keep the console clean
        pass

    def _send(self, code, body, ctype="application/json"):
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _authorized(self):
        auth = self.headers.get("Authorization", "")
        return auth.startswith("Bearer ") and len(auth) > 7

    def do_GET(self):
        # --- browser dashboard (no token needed) ---
        if self.path == "/":
            if UI_FILE.exists():
                return self._send(200, UI_FILE.read_bytes(), "text/html; charset=utf-8")
            return self._send(200, b"ha/mock_ui.html is missing", "text/plain")
        if self.path == "/ui/state":
            return self._send(200, ui_state())
        # --- Home Assistant REST API (token needed) ---
        if not self._authorized():
            return self._send(401, {"message": "401: Unauthorized"})
        if self.path == "/api/":
            return self._send(200, {"message": "API running."})
        if self.path == "/api/states":
            return self._send(200, [as_json(e) for e in STATES])
        if self.path.startswith("/api/states/"):
            eid = self.path[len("/api/states/"):]
            if eid in STATES:
                return self._send(200, as_json(eid))
            return self._send(404, {"message": "Entity not found."})
        self._send(404, {"message": "404: Not Found"})

    def do_POST(self):
        if self.path.startswith("/ui/toggle/"):  # clicking a card in the dashboard
            eid = self.path[len("/ui/toggle/"):]
            if eid in STATES:
                call_service(eid.split(".")[0], "toggle", {"entity_id": eid})
                return self._send(200, ui_state())
            return self._send(404, {"message": "Entity not found."})
        if not self._authorized():
            return self._send(401, {"message": "401: Unauthorized"})
        if self.path.startswith("/api/services/"):
            parts = self.path[len("/api/services/"):].split("/")
            if len(parts) == 2:
                length = int(self.headers.get("Content-Length", 0))
                try:
                    data = json.loads(self.rfile.read(length) or b"{}")
                except json.JSONDecodeError:
                    return self._send(400, {"message": "Invalid JSON"})
                return self._send(200, call_service(parts[0], parts[1], data))
        self._send(404, {"message": "404: Not Found"})


if __name__ == "__main__":
    print(f"Mock Home Assistant running on http://localhost:{PORT}  (Ctrl+C to stop)")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
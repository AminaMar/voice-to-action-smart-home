"""Fake Home Assistant REST API for development without Docker.
Run:  python ha/mock_server.py      (listens on http://localhost:8123)
Same endpoints and token header as the real Home Assistant.
Open http://localhost:8123 in a browser to watch the devices change."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 8123

STATES = {
    "light.kitchen_lights": {"state": "on", "attributes": {"friendly_name": "Kitchen Lights", "brightness": 255}},
    "light.bed_light": {"state": "on", "attributes": {"friendly_name": "Bed Light", "brightness": 255}},
    "light.living_room_rgbww_lights": {"state": "on", "attributes": {"friendly_name": "Living Room Lights", "brightness": 255}},
    "fan.living_room_fan": {"state": "off", "attributes": {"friendly_name": "Living Room Fan"}},
    "switch.decorative_lights": {"state": "on", "attributes": {"friendly_name": "Decorative Lights"}},
    "climate.hvac": {"state": "heat", "attributes": {"friendly_name": "HVAC", "temperature": 21}},
}


def as_json(entity_id):
    s = STATES[entity_id]
    return {"entity_id": entity_id, "state": s["state"], "attributes": s["attributes"]}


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
        before = s["state"]
        on_state = "heat" if domain == "climate" else "on"
        if service == "turn_off":
            s["state"] = "off"
        elif service == "turn_on":
            s["state"] = on_state
            if "brightness_pct" in data:
                s["attributes"]["brightness"] = round(int(data["brightness_pct"]) * 255 / 100)
        elif service == "toggle":
            s["state"] = "off" if before != "off" else on_state
        elif service == "set_temperature" and domain == "climate":
            s["attributes"]["temperature"] = data.get("temperature")
            s["state"] = "heat"
        else:
            print(f"[mock-HA] WARNING: unsupported service {domain}.{service}")
            continue
        print(f"[mock-HA] {domain}.{service} -> {eid}: {before} -> {s['state']} {s['attributes']}")
        changed.append(as_json(eid))
    return changed


PAGE = """<html><head><meta http-equiv="refresh" content="1"><title>Mock Home Assistant</title>
<style>body{{font-family:sans-serif;margin:2em}}li{{margin:.4em 0}}.on,.heat{{color:green}}.off{{color:#999}}</style></head>
<body><h2>Mock Home Assistant</h2><p>Fake devices for development (page refreshes every second).</p><ul>{rows}</ul></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # keep the console clean
        pass

    def _send(self, code, body, ctype="application/json"):
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _authorized(self):
        auth = self.headers.get("Authorization", "")
        return auth.startswith("Bearer ") and len(auth) > 7

    def do_GET(self):
        if self.path == "/":
            rows = "".join(
                f"<li class='{s['state']}'><b>{eid}</b>: {s['state']} {s['attributes']}</li>"
                for eid, s in STATES.items())
            return self._send(200, PAGE.format(rows=rows).encode(), "text/html")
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
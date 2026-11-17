import os
import requests
from dotenv import load_dotenv

load_dotenv()
HA_URL = os.getenv("HA_URL", "http://localhost:8123")
HEADERS = {"Authorization": "Bearer " + os.getenv("HA_TOKEN", "")}

# (device, room) -> entity_id
ENTITY_MAP = {
    ("light", "kitchen"): "light.kitchen_lights",
    ("light", "bedroom"): "light.bed_light",
    ("light", "living_room"): "light.living_room_rgbww_lights",
    ("fan", "living_room"): "fan.living_room_fan",
    ("switch", "bedroom"): "switch.decorative_lights",
    ("thermostat", "living_room"): "climate.hvac",
}

DOMAIN = {"light": "light", "fan": "fan", "switch": "switch", "thermostat": "climate"}


def execute(cmd: dict) -> dict:
    """cmd is already checked by Person B's validator:
    {"intent", "device", "room", "value"}. Returns {"ok": bool, "message": str}."""
    intent = cmd.get("intent")
    device = cmd.get("device")
    room = cmd.get("room")
    value = cmd.get("value")

    entity = ENTITY_MAP.get((device, room))
    if entity is None:
        return {"ok": False, "message": f"No {device} configured for {room}"}
    if intent in ("set_brightness", "set_temperature") and value is None:
        return {"ok": False, "message": f"{intent} needs a value"}

    domain = DOMAIN[device]
    data = {"entity_id": entity}
    if intent in ("turn_on", "turn_off"):
        service = intent
    elif intent == "set_brightness" and domain == "light":
        service = "turn_on"
        data["brightness_pct"] = int(value)
    elif intent == "set_temperature" and domain == "climate":
        service = "set_temperature"
        data["temperature"] = float(value)
    else:
        return {"ok": False, "message": f"Unsupported: {intent} on {device}"}

    try:
        r = requests.post(f"{HA_URL}/api/services/{domain}/{service}",
                          headers=HEADERS, json=data, timeout=5)
    except requests.RequestException as e:
        return {"ok": False, "message": f"Home Assistant unreachable: {e}"}
    return {"ok": r.status_code == 200,
            "message": f"{domain}.{service} -> {entity} ({r.status_code})"}


if __name__ == "__main__":
    print(execute({"intent": "turn_off", "device": "light",
                   "room": "kitchen", "value": None}))
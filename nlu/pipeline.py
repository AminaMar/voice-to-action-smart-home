import json

from pydantic import ValidationError

from nlu.extractor import get_raw_json
from nlu.schema import Command

ROOM_WORDS = {
    "living_room": ["living room", "salon"],
    "bedroom": ["bedroom", "chambre"],
    "kitchen": ["kitchen", "cuisine"],
}

DEVICE_WORDS = {
    "light": ["light", "lamp", "lumière", "lumiere", "lampe"],
    "fan": ["fan", "ventilateur"],
    "thermostat": ["thermostat"],
    "switch": ["switch", "prise"],
}


def room_is_in_text(room: str, text: str) -> bool:
    text = text.lower()
    return any(word in text for word in ROOM_WORDS[room])


def detect_rooms(text: str) -> list:
    text = text.lower()
    return [room for room, words in ROOM_WORDS.items() if any(w in text for w in words)]


def fix_room(data: dict, text: str) -> dict:
    found = detect_rooms(text)
    if len(found) == 1:
        data["room"] = found[0]
    elif len(found) == 0:
        data["room"] = None
    elif data.get("room") not in found:
        data["room"] = None
    return data


def device_is_in_text(device: str, text: str) -> bool:
    text = text.lower()
    return any(word in text for word in DEVICE_WORDS[device])


def apply_guards(data: dict, text: str) -> dict:
    data = fix_room(data, text)
    device = data.get("device")
    if device in DEVICE_WORDS and not device_is_in_text(device, text):
        return {"intent": "unknown", "device": None, "room": None, "value": None}
    return data


def understand(text: str):
    raw = get_raw_json(text)

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None, "JSON invalide"

    if not isinstance(data, dict):
        return None, "JSON invalide"

    data = apply_guards(data, text)

    try:
        command = Command.model_validate(data)
    except ValidationError as e:
        return None, e.errors()[0]["msg"]

    return command, None


if __name__ == "__main__":
    phrases = [
        "Turn off the bedroom light.",
        "Éteins la lumière de la cuisine.",
        "Mets le thermostat à 23 degrés.",
        "Allume la lumière.",
        "Réserve-moi une table au restaurant.",
    ]
    for p in phrases:
        command, error = understand(p)
        print(p)
        print("  ->", command if command else f"ERREUR: {error}")
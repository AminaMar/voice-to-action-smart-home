import json

from pydantic import ValidationError

from nlu.extractor import get_raw_json
from nlu.schema import Command

ROOM_WORDS = {
    "living_room": ["living room", "salon"],
    "bedroom": ["bedroom", "chambre"],
    "kitchen": ["kitchen", "cuisine"],
}


def room_is_in_text(room: str, text: str) -> bool:
    text = text.lower()
    return any(word in text for word in ROOM_WORDS[room])


def understand(text: str):
    raw = get_raw_json(text)

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None, "JSON invalide"

    room = data.get("room")
    if room in ROOM_WORDS and not room_is_in_text(room, text):
        data["room"] = None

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
        "Tell me a joke.",
    ]
    for p in phrases:
        command, error = understand(p)
        print(p)
        print("  ->", command if command else f"ERREUR: {error}")
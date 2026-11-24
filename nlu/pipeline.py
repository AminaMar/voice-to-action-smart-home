import json
import re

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

# Nombres écrits en toutes lettres (français et anglais), jusqu'à 100.
NUMBER_WORDS = {
    "zero": 0, "zéro": 0, "un": 1, "une": 1, "one": 1, "deux": 2, "two": 2,
    "trois": 3, "three": 3, "quatre": 4, "four": 4, "cinq": 5, "five": 5,
    "six": 6, "sept": 7, "seven": 7, "huit": 8, "eight": 8, "neuf": 9, "nine": 9,
    "dix": 10, "ten": 10, "onze": 11, "eleven": 11, "douze": 12, "twelve": 12,
    "treize": 13, "thirteen": 13, "quatorze": 14, "fourteen": 14,
    "quinze": 15, "fifteen": 15, "seize": 16, "sixteen": 16, "seventeen": 17,
    "eighteen": 18, "nineteen": 19, "vingt": 20, "vingts": 20, "twenty": 20,
    "trente": 30, "thirty": 30, "quarante": 40, "forty": 40,
    "cinquante": 50, "fifty": 50, "soixante": 60, "sixty": 60,
    "seventy": 70, "eighty": 80, "ninety": 90, "cent": 100, "hundred": 100,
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


def numbers_in_text(text: str) -> set:
    """Tous les nombres présents dans la phrase : chiffres ou mots (ex. 'vingt et un' -> 21)."""
    text = text.lower()
    found = {float(n.replace(",", ".")) for n in re.findall(r"\d+(?:[.,]\d+)?", text)}

    words = [w for w in re.split(r"[^\wéèêàùç]+", text) if w]
    run, i = [], 0
    while i <= len(words):
        word = words[i] if i < len(words) else None
        is_percent_word = word == "cent" and i > 0 and words[i - 1] == "pour"  # "pour cent" = %
        if (word in NUMBER_WORDS and not is_percent_word) or (run and word == "et"):
            run.append(word)
        else:
            tokens = [t for t in run if t != "et"]
            if tokens:
                total, j = 0, 0
                while j < len(tokens):
                    if tokens[j] == "quatre" and j + 1 < len(tokens) and tokens[j + 1] in ("vingt", "vingts"):
                        total += 80
                        j += 2
                    else:
                        total += NUMBER_WORDS[tokens[j]]
                        j += 1
                found.add(float(total))
            run = []
        i += 1
    return found


def fix_value(data: dict, text: str) -> dict:
    """Un nombre que l'utilisateur n'a pas dit est une invention du modèle : on l'annule."""
    value = data.get("value")
    if value is None:
        return data
    try:
        number = float(value)
    except (TypeError, ValueError):
        data["value"] = None
        return data
    if number not in numbers_in_text(text):
        data["value"] = None
    return data


def apply_guards(data: dict, text: str) -> dict:
    data = fix_room(data, text)
    device = data.get("device")
    if device in DEVICE_WORDS and not device_is_in_text(device, text):
        return {"intent": "unknown", "device": None, "room": None, "value": None}
    return fix_value(data, text)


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
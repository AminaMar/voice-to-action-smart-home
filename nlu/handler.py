from nlu.pipeline import understand

# Appareils pour lesquels la pièce est obligatoire.
# Le thermostat n'y est pas : on suppose un seul thermostat dans la maison.
ROOM_REQUIRED_DEVICES = ("light", "fan", "switch")


def handle(text: str) -> dict:
    if not text or not text.strip():
        return {
            "status": "error",
            "command": None,
            "message": "Je n'ai rien entendu. Pouvez-vous répéter ?",
            "detail": "texte vide",
        }

    command, error = understand(text)

    if command is None:
        return {
            "status": "error",
            "command": None,
            "message": "Je n'ai pas bien compris. Pouvez-vous répéter ?",
            "detail": error,
        }

    if command.intent == "unknown":
        return {
            "status": "unknown",
            "command": None,
            "message": "Ce n'est pas une commande que je sais exécuter.",
            "detail": None,
        }

    if command.room is None and command.device in ROOM_REQUIRED_DEVICES:
        return {
            "status": "need_room",
            "command": command,
            "message": "Quelle pièce ? (salon, chambre ou cuisine)",
            "detail": None,
        }

    return {
        "status": "ok",
        "command": command,
        "message": "Commande comprise.",
        "detail": None,
    }


if __name__ == "__main__":
    phrases = [
        "Turn off the kitchen light.",
        "Allume la lumière.",
        "Mets le thermostat à 23 degrés.",
        "Quelle heure est-il ?",
        "",
    ]
    for p in phrases:
        result = handle(p)
        print(repr(p))
        print("  statut :", result["status"])
        print("  message:", result["message"])
        print("  commande:", result["command"])
        print("  detail :", result["detail"])
import json
import statistics
import sys
import time

from pydantic import ValidationError

import nlu.extractor as extractor
from nlu.handler import ROOM_REQUIRED_DEVICES
from nlu.pipeline import ROOM_WORDS, apply_guards, room_is_in_text
from nlu.schema import Command

DATASET = "tests/nlu_dataset.json"
MODES = {
    "none": "SANS garde-fou",
    "old": "Garde-fou de pièce seul (V1)",
    "full": "Garde-fous pièce + appareil (V2)",
}


def analyze(raw, text, mode):
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None, "json_invalide"
    if not isinstance(data, dict):
        return None, "json_invalide"

    if mode == "old":
        room = data.get("room")
        if room in ROOM_WORDS and not room_is_in_text(room, text):
            data["room"] = None
    elif mode == "full":
        data = apply_guards(data, text)

    try:
        return Command.model_validate(data), None
    except ValidationError:
        return None, "rejete"


def matches(cmd, expected):
    if cmd is None:
        return False
    same_value = (cmd.value is None and expected["value"] is None) or (
        cmd.value is not None
        and expected["value"] is not None
        and float(cmd.value) == float(expected["value"])
    )
    return (
        cmd.intent == expected["intent"]
        and cmd.device == expected["device"]
        and cmd.room == expected["room"]
        and same_value
    )


def would_execute(cmd):
    """Vrai si le handler laisserait la commande partir vers Home Assistant."""
    if cmd is None or cmd.intent == "unknown":
        return False
    if cmd.room is None and cmd.device in ROOM_REQUIRED_DEVICES:
        return False
    return True


def score(items, raws, mode):
    n_json_bad = 0
    ok_cmd = total_cmd = 0
    safe = dangerous = total_neg = 0
    errors = []

    for item, raw in zip(items, raws):
        cmd, err = analyze(raw, item["text"], mode)
        if err == "json_invalide":
            n_json_bad += 1

        if item["expected"] is not None:
            total_cmd += 1
            if matches(cmd, item["expected"]):
                ok_cmd += 1
            else:
                errors.append((item["text"], item["category"], str(cmd or err)))
        else:
            total_neg += 1
            if would_execute(cmd):
                dangerous += 1
                errors.append((item["text"], item["category"], f"ACTION: {cmd}"))
            else:
                safe += 1

    return {
        "json_valide_%": round(100 * (1 - n_json_bad / len(items)), 1),
        "precision_commandes_%": round(100 * ok_cmd / total_cmd, 1),
        "non_commandes_sures_%": round(100 * safe / total_neg, 1),
        "actions_dangereuses": dangerous,
        "erreurs": errors,
    }


def main():
    model = sys.argv[1] if len(sys.argv) > 1 else "llama3.2:1b"
    extractor.MODEL = model

    with open(sys.argv[2] if len(sys.argv) > 2 else DATASET, encoding="utf-8") as f:
        items = json.load(f)

    print(f"Modèle : {model} | {len(items)} commandes")
    extractor.get_raw_json("Hello.")  # préchauffage

    raws, times = [], []
    for i, item in enumerate(items, 1):
        start = time.perf_counter()
        raws.append(extractor.get_raw_json(item["text"]))
        times.append(time.perf_counter() - start)
        print(f"  {i}/{len(items)}", end="\r")
    print()

    for mode, label in MODES.items():
        r = score(items, raws, mode)
        print(f"\n=== {label} ===")
        for k, v in r.items():
            if k != "erreurs":
                print(f"  {k}: {v}")
        if mode == "full":
            print("\nErreurs restantes :")
            for text, cat, got in r["erreurs"]:
                print(f"  [{cat}] {text} -> {got}")

    print("\n=== Latence (appel Llama seul) ===")
    print(f"  moyenne : {statistics.mean(times):.2f} s")
    print(f"  médiane : {statistics.median(times):.2f} s")
    print(f"  maximum : {max(times):.2f} s")


if __name__ == "__main__":
    main()
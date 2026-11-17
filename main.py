"""Voice-to-action smart home: listen -> understand -> validate -> Home Assistant.

Usage (from the project folder, with .venv active):
    python main.py                      speak when asked (microphone)
    python main.py --text "Turn off the kitchen light"   no microphone, typed sentence
    python main.py --model small        choose the Whisper model (tiny, base, small)
Every command's timings are appended to results/latency_log.csv for the report.
"""
import argparse
import csv
import time
from datetime import datetime
from pathlib import Path

from ha.client import execute
from nlu.pipeline import understand

LOG_FILE = Path("results") / "latency_log.csv"
DEFAULT_ROOM = {"thermostat": "living_room"}  # only one thermostat exists, so no room needed
FIELDS = ["time", "model", "heard", "intent", "device", "room", "value",
          "ok", "stt_s", "nlu_s", "ha_s", "total_s", "message"]


def log_row(row: dict):
    LOG_FILE.parent.mkdir(exist_ok=True)
    is_new = not LOG_FILE.exists()
    with open(LOG_FILE, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        if is_new:
            writer.writeheader()
        writer.writerow(row)


def process(text: str, stt_s: float, model: str):
    """Text -> understand + validate -> Home Assistant. Prints and logs the result."""
    t0 = time.perf_counter()
    command, error = understand(text)
    nlu_s = time.perf_counter() - t0

    if command and command.room is None and command.device in DEFAULT_ROOM:
        command.room = DEFAULT_ROOM[command.device]

    ha_s = 0.0
    if command is None:
        ok, message = False, f"Not understood ({error}). Please repeat."
    elif command.intent == "unknown":
        ok, message = False, "That is not a smart-home command."
    elif command.room is None:
        ok, message = False, "Which room? Please say the room name too."
    else:
        t1 = time.perf_counter()
        result = execute(command.model_dump())
        ha_s = time.perf_counter() - t1
        ok, message = result["ok"], result["message"]

    total_s = stt_s + nlu_s + ha_s
    print(f"  heard   : {text!r}")
    print(f"  command : {command.model_dump() if command else None}")
    print(f"  result  : {'OK' if ok else 'FAILED'} - {message}")
    print(f"  timing  : speech {stt_s:.2f}s + language {nlu_s:.2f}s + home {ha_s:.2f}s = {total_s:.2f}s")

    d = command.model_dump() if command else {}
    log_row({"time": datetime.now().isoformat(timespec="seconds"), "model": model,
             "heard": text, "intent": d.get("intent"), "device": d.get("device"),
             "room": d.get("room"), "value": d.get("value"), "ok": ok,
             "stt_s": round(stt_s, 3), "nlu_s": round(nlu_s, 3),
             "ha_s": round(ha_s, 3), "total_s": round(total_s, 3), "message": message})


def main():
    parser = argparse.ArgumentParser(description="Voice-controlled smart home")
    parser.add_argument("--text", help="skip the microphone and use this sentence")
    parser.add_argument("--model", default="base", choices=["tiny", "base", "small"])
    parser.add_argument("--seconds", type=int, default=5, help="recording length")
    args = parser.parse_args()

    if args.text:
        process(args.text, 0.0, args.model)
        return

    from stt.listen import listen  # imported here so --text works without a microphone

    print("Press Enter to speak, or type q then Enter to quit.")
    while True:
        if input("> ").strip().lower() == "q":
            break
        text, stt_s = listen(args.seconds, args.model)
        if not text:
            print("  heard nothing, please try again")
            continue
        process(text, stt_s, args.model)


if __name__ == "__main__":
    main()
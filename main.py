"""Voice-to-action smart home: listen -> understand -> validate -> Home Assistant.

Usage (from the project folder, with .venv active):
    python main.py                       speak when asked (microphone, English)
    python main.py --lang fr             speak French
    python main.py --lang auto           let Whisper detect the language
    python main.py --model small         Whisper model: tiny, base or small
    python main.py --text "Allume la lumière du salon"   no microphone, typed sentence
Every command's timings are appended to results/latency_log.csv for the report.
"""
import argparse
import csv
import time
from datetime import datetime
from pathlib import Path

from ha.client import execute
from nlu.handler import handle

LOG_FILE = Path("results") / "latency_log.csv"
DEFAULT_ROOM = {"thermostat": "living_room"}  # only one thermostat exists, so no room needed
FIELDS = ["time", "model", "lang", "heard", "status", "intent", "device", "room", "value",
          "ok", "stt_s", "nlu_s", "ha_s", "total_s", "message"]
FALLBACK_MESSAGE = {
    "need_room": "Which room? Please say the room name too.",
    "unknown": "That is not a smart-home command.",
    "error": "Not understood. Please repeat.",
}


def as_dict(cmd):
    """handle() may give a dict or a Pydantic object: always work with a dict."""
    if cmd is None:
        return None
    return cmd.model_dump() if hasattr(cmd, "model_dump") else dict(cmd)


def log_row(row: dict):
    LOG_FILE.parent.mkdir(exist_ok=True)
    if LOG_FILE.exists():  # an older log with other columns is kept under another name
        header = LOG_FILE.read_text(encoding="utf-8").split("\n", 1)[0].strip()
        if header != ",".join(FIELDS):
            LOG_FILE.replace(LOG_FILE.with_name("latency_log_old.csv"))
    is_new = not LOG_FILE.exists()
    with open(LOG_FILE, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        if is_new:
            writer.writeheader()
        writer.writerow(row)


def process(text: str, stt_s: float, model: str, lang: str):
    """Text -> handle() (understand + validate) -> Home Assistant. Prints and logs the result."""
    t0 = time.perf_counter()
    result = handle(text)
    nlu_s = time.perf_counter() - t0

    status = result.get("status")
    command = as_dict(result.get("command"))
    message = result.get("message") or ""

    # only one thermostat exists, so a missing room is not a problem
    if status == "need_room" and command and command.get("device") in DEFAULT_ROOM:
        command["room"] = DEFAULT_ROOM[command["device"]]
        status = "ok"

    ha_s = 0.0
    if status == "ok" and command:
        t1 = time.perf_counter()
        res = execute(command)
        ha_s = time.perf_counter() - t1
        ok, message = res["ok"], res["message"]
    else:
        ok = False
        message = message or FALLBACK_MESSAGE.get(status, "Not understood. Please repeat.")

    total_s = stt_s + nlu_s + ha_s
    print(f"  heard   : {text!r}")
    print(f"  status  : {status}")
    print(f"  command : {command}")
    print(f"  result  : {'OK' if ok else 'FAILED'} - {message}")
    print(f"  timing  : speech {stt_s:.2f}s + language {nlu_s:.2f}s + home {ha_s:.2f}s = {total_s:.2f}s")

    d = command or {}
    log_row({"time": datetime.now().isoformat(timespec="seconds"), "model": model, "lang": lang,
             "heard": text, "status": status, "intent": d.get("intent"), "device": d.get("device"),
             "room": d.get("room"), "value": d.get("value"), "ok": ok,
             "stt_s": round(stt_s, 3), "nlu_s": round(nlu_s, 3),
             "ha_s": round(ha_s, 3), "total_s": round(total_s, 3), "message": message})


def main():
    parser = argparse.ArgumentParser(description="Voice-controlled smart home")
    parser.add_argument("--text", help="skip the microphone and use this sentence")
    parser.add_argument("--model", default="base", choices=["tiny", "base", "small"])
    parser.add_argument("--lang", default="en", choices=["en", "fr", "auto"],
                        help="speech language (en, fr, or auto = detect)")
    parser.add_argument("--seconds", type=int, default=5, help="recording length")
    args = parser.parse_args()

    if args.text:
        process(args.text, 0.0, args.model, args.lang)
        return

    from stt.listen import listen  # imported here so --text works without a microphone

    language = None if args.lang == "auto" else args.lang
    print("Press Enter to speak, or type q then Enter to quit.")
    while True:
        if input("> ").strip().lower() == "q":
            break
        text, stt_s = listen(args.seconds, args.model, language)
        if not text:
            print("  heard nothing, please try again")
            continue
        process(text, stt_s, args.model, args.lang)


if __name__ == "__main__":
    main()
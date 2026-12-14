"""SMART HOME AI - local web dashboard for the voice-to-action project.

This is only a thin web adapter around the code that already exists:
    nlu.handler.handle(text)   -> understanding + validation (the ONLY NLU)
    ha.client.execute(command) -> Home Assistant call (the ONLY executor)
    stt.listen.listen(...)     -> Faster-Whisper speech-to-text (the ONLY STT)
    main.py helpers            -> same thermostat default-room rule and CSV latency log

Run from the project folder (with .venv active):
    pip install flask
    python web/app.py              then open http://127.0.0.1:5000
Options:  --port 5000  --model base|tiny|small
Everything stays on this computer: the server only listens on 127.0.0.1.
"""
import argparse
import os
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)  # same working folder as `python main.py` (results/latency_log.csv, .env)

import requests  # noqa: E402
from flask import Flask, jsonify, request, send_from_directory  # noqa: E402

from ha import client as ha_client  # noqa: E402
from ha.client import execute  # noqa: E402
from main import DEFAULT_ROOM, FALLBACK_MESSAGE, as_dict, log_row  # noqa: E402
from nlu.handler import handle  # noqa: E402

STATIC_DIR = Path(__file__).with_name("static")
app = Flask(__name__, static_folder=None)

WHISPER_MODEL = "base"
_listen_lock = threading.Lock()  # one microphone recording at a time

# Optional: let a dashboard opened from another origin reach this local server.
# Empty by default = only the page served by this server itself can send commands.
ALLOWED_ORIGINS = {o.strip() for o in os.getenv("DASHBOARD_ALLOWED_ORIGINS", "").split(",") if o.strip()}


@app.after_request
def cors(resp):
    origin = request.headers.get("Origin")
    if origin and origin in ALLOWED_ORIGINS:
        resp.headers["Access-Control-Allow-Origin"] = origin
        resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
        resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        resp.headers["Access-Control-Allow-Private-Network"] = "true"
        resp.headers["Vary"] = "Origin"
    resp.headers["Cache-Control"] = "no-store"
    return resp


# ---------------------------------------------------------------- helpers

def stt_status():
    """Is the existing Faster-Whisper module importable (faster_whisper + sounddevice)?"""
    try:
        import stt.listen  # noqa: F401
        return {"available": True, "error": None}
    except Exception as e:  # missing package, no audio backend, ...
        return {"available": False, "error": f"{type(e).__name__}: {e}"}


def ha_check():
    try:
        r = requests.get(f"{ha_client.HA_URL}/api/", headers=ha_client.HEADERS, timeout=3)
        return {"reachable": r.status_code == 200, "status_code": r.status_code,
                "message": "connected" if r.status_code == 200 else f"HTTP {r.status_code}"}
    except requests.RequestException as e:
        return {"reachable": False, "status_code": None, "message": f"unreachable: {type(e).__name__}"}


def run_command(text: str, stt_s: float = 0.0, lang: str = "text", model: str = "-"):
    """Same flow as main.process(), but returns the result instead of printing it."""
    t0 = time.perf_counter()
    try:
        result = handle(text)
    except Exception as e:  # e.g. local Ollama not running
        result = {"status": "error", "command": None,
                  "message": "Le moteur NLU local ne répond pas.",
                  "detail": f"{type(e).__name__}: {e}"}
    nlu_s = time.perf_counter() - t0

    nlu_status = result.get("status")
    status = nlu_status
    command = as_dict(result.get("command"))
    nlu_message = result.get("message") or ""
    defaulted_room = False

    # main.py rule: only one thermostat exists, so a missing room is not a problem.
    # handle() already returns "ok" (not "need_room") for a thermostat without room,
    # so the default is applied in both cases; otherwise execute() gets room=None.
    if (status in ("need_room", "ok") and command and command.get("room") is None
            and command.get("device") in DEFAULT_ROOM):
        command["room"] = DEFAULT_ROOM[command["device"]]
        status = "ok"
        defaulted_room = True

    ha_s = 0.0
    execution = None
    if status == "ok" and command:
        t1 = time.perf_counter()
        execution = execute(command)  # {"ok": bool, "message": str}
        ha_s = time.perf_counter() - t1
        ok, message = bool(execution["ok"]), execution["message"]
    else:
        ok = False
        message = nlu_message or FALLBACK_MESSAGE.get(status, "Not understood. Please repeat.")

    total_s = stt_s + nlu_s + ha_s
    d = command or {}
    try:
        log_row({"time": time.strftime("%Y-%m-%dT%H:%M:%S"), "model": model, "lang": lang,
                 "heard": text, "status": status, "intent": d.get("intent"), "device": d.get("device"),
                 "room": d.get("room"), "value": d.get("value"), "ok": ok,
                 "stt_s": round(stt_s, 3), "nlu_s": round(nlu_s, 3),
                 "ha_s": round(ha_s, 3), "total_s": round(total_s, 3), "message": message})
    except OSError:
        pass  # the log is for the report only; never break a command because of it

    return {
        "text": text,
        "status": status,               # ok | need_room | unknown | error
        "nlu_status": nlu_status,       # what handle() itself returned
        "nlu_message": nlu_message,     # handle()'s own message
        "detail": result.get("detail"),
        "command": command,
        "defaulted_room": defaulted_room,
        "executed": execution is not None,
        "execution": execution,         # Home Assistant's answer, or None if not sent
        "ok": ok,
        "message": message,             # final message, exactly as main.py would print
        "timings": {"stt_s": round(stt_s, 3), "nlu_s": round(nlu_s, 3),
                    "ha_s": round(ha_s, 3), "total_s": round(total_s, 3)},
    }


# ---------------------------------------------------------------- routes

@app.get("/")
def index():
    return send_from_directory(STATIC_DIR, "index.html")


@app.get("/<path:name>")
def static_files(name):
    return send_from_directory(STATIC_DIR, name)


@app.get("/api/health")
def health():
    return jsonify({"backend": "ok", "home_assistant": ha_check(), "stt": stt_status(),
                    "whisper_model": WHISPER_MODEL})


@app.get("/api/devices")
def devices():
    """Devices configured in ha.client.ENTITY_MAP, with live state from Home Assistant.
    If Home Assistant cannot be read, state is null: nothing is guessed."""
    states, error = {}, None
    try:
        r = requests.get(f"{ha_client.HA_URL}/api/states", headers=ha_client.HEADERS, timeout=3)
        if r.status_code == 200:
            states = {s["entity_id"]: s for s in r.json()}
        else:
            error = f"Home Assistant HTTP {r.status_code}"
    except (requests.RequestException, ValueError) as e:
        error = f"Home Assistant unreachable: {type(e).__name__}"

    items = []
    for (device, room), entity_id in ha_client.ENTITY_MAP.items():
        s = states.get(entity_id)
        items.append({"device": device, "room": room, "entity_id": entity_id,
                      "available": s is not None,
                      "state": s["state"] if s else None,
                      "attributes": s.get("attributes", {}) if s else {}})
    return jsonify({"devices": items, "error": error,
                    "default_room": DEFAULT_ROOM})


@app.post("/api/command")
def command():
    data = request.get_json(silent=True) or {}
    text = str(data.get("text", ""))[:500]
    return jsonify(run_command(text))


@app.post("/api/listen")
def listen_route():
    data = request.get_json(silent=True) or {}
    lang = data.get("lang", "en")
    if lang not in ("en", "fr", "auto"):
        lang = "en"
    seconds = max(2, min(int(data.get("seconds", 5) or 5), 10))

    st = stt_status()
    if not st["available"]:
        return jsonify({"error": "Speech-to-text is not available", "detail": st["error"]}), 503
    if not _listen_lock.acquire(blocking=False):
        return jsonify({"error": "Already recording"}), 409
    try:
        from stt.listen import listen
        text, stt_s = listen(seconds, WHISPER_MODEL, None if lang == "auto" else lang)
    except Exception as e:
        return jsonify({"error": "Recording or transcription failed",
                        "detail": f"{type(e).__name__}: {e}"}), 500
    finally:
        _listen_lock.release()

    if not text:
        return jsonify({"heard": "", "stt_s": round(stt_s, 3), "result": None})
    return jsonify({"heard": text, "stt_s": round(stt_s, 3),
                    "result": run_command(text, stt_s, lang, WHISPER_MODEL)})


def main():
    global WHISPER_MODEL
    parser = argparse.ArgumentParser(description="SMART HOME AI local dashboard")
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument("--model", default="base", choices=["tiny", "base", "small"])
    args = parser.parse_args()
    WHISPER_MODEL = args.model
    print(f"SMART HOME AI dashboard on http://127.0.0.1:{args.port}  (Ctrl+C to stop)")
    app.run(host="127.0.0.1", port=args.port, threaded=True, debug=False)


if __name__ == "__main__":
    main()

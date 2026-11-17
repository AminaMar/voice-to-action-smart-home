"""Quick end-to-end test of YOUR half: voice -> text -> command -> (fake) Home Assistant.
The parse() here is a crude keyword stand-in for Person B's Llama parser."""
import re

from ha.client import execute

ROOMS = {"living room": "living_room", "bedroom": "bedroom", "kitchen": "kitchen"}
DEVICES = {"light": "light", "lamp": "light", "fan": "fan", "plug": "switch",
           "switch": "switch", "thermostat": "thermostat", "heating": "thermostat"}


def parse(text: str) -> dict:
    t = text.lower()
    cmd = {"intent": "unknown", "device": None, "room": None, "value": None}
    for word, dev in DEVICES.items():
        if word in t:
            cmd["device"] = dev
            break
    for word, room in ROOMS.items():
        if word in t:
            cmd["room"] = room
            break
    num = re.search(r"\d+", t)
    if num:
        cmd["value"] = int(num.group())
    if cmd["value"] is not None and cmd["device"] == "light":
        cmd["intent"] = "set_brightness"
    elif cmd["value"] is not None and cmd["device"] == "thermostat":
        cmd["intent"] = "set_temperature"
    elif "off" in t.split() or "turn off" in t or "switch off" in t:
        cmd["intent"] = "turn_off"
    elif "on" in t.split() or "turn on" in t or "switch on" in t:
        cmd["intent"] = "turn_on"
    return cmd


def run(text: str):
    cmd = parse(text)
    print("command:", cmd)
    if cmd["intent"] == "unknown" or cmd["device"] is None or cmd["room"] is None:
        print("result : not understood, please repeat")
        return
    print("result :", execute(cmd))


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:          # python -m tests.try_voice_to_ha "turn off the kitchen light"
        run(" ".join(sys.argv[1:]))
    else:                          # use the microphone
        from stt.listen import listen
        text, secs = listen()
        print(f"heard  : {text!r} ({secs:.2f}s)")
        run(text)
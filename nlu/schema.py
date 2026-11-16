from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, ValidationError, model_validator

Intent = Literal["turn_on", "turn_off", "set_brightness", "set_temperature", "unknown"]
Device = Literal["light", "fan", "thermostat", "switch"]
Room = Literal["living_room", "bedroom", "kitchen"]


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid")

    intent: Intent
    device: Optional[Device] = None
    room: Optional[Room] = None
    value: Optional[float] = None

    @model_validator(mode="after")
    def check_coherence(self):
        if self.intent in ("turn_on", "turn_off") and self.device is None:
            raise ValueError("device est obligatoire pour turn_on / turn_off")

        if self.intent == "set_brightness":
            if self.device != "light":
                raise ValueError("set_brightness exige device = light")
            if self.value is None or not 0 <= self.value <= 100:
                raise ValueError("set_brightness exige une value entre 0 et 100")

        if self.intent == "set_temperature":
            if self.device != "thermostat":
                raise ValueError("set_temperature exige device = thermostat")
            if self.value is None or not 5 <= self.value <= 35:
                raise ValueError("set_temperature exige une value entre 5 et 35")

        return self


if __name__ == "__main__":
    tests = [
        '{"intent": "turn_off", "device": "light", "room": "living_room", "value": null}',
        '{"intent": "set_temperature", "device": "thermostat", "room": "living_room", "value": 22}',
        '{"intent": "set_temperature", "device": "light", "room": "kitchen", "value": 9000}',
        '{"intent": "set_brightness", "device": "light", "room": "bedroom", "value": 150}',
        '{"intent": "turn_on", "device": null, "room": "kitchen", "value": null}',
        '{"intent": "turn_on", "device": "light", "room": null, "value": null}',
        '{"intent": "unknown", "device": null, "room": null, "value": null}',
        '{"intent": "turn_on", "device": "light", "room": "living_room"',
    ]
    for raw in tests:
        try:
            cmd = Command.model_validate_json(raw)
            print("OK     ", cmd)
        except ValidationError as e:
            print("REJETÉ ", e.errors()[0]["msg"])
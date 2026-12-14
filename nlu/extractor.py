import requests

from nlu.prompts import SYSTEM_PROMPT

OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL = "llama3.2:1b"



def get_raw_json(text: str) -> str:
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": text},
        ],
        "format": "json",
        "stream": False,
        "options": {"temperature": 0,"seed": 42},
    }
    response = requests.post(OLLAMA_URL, json=payload, timeout=120)
    response.raise_for_status()
    return response.json()["message"]["content"]


if __name__ == "__main__":
    phrases = [
        "Turn off the bedroom light.",
        "Éteins la lumière de la cuisine.",
        "Mets le thermostat à 23 degrés.",
        "Allume la lumière.",
        "Tell me a joke.",
    ]
    for p in phrases:
        print(p)
        print("  ->", get_raw_json(p))
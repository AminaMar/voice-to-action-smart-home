import requests

OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL = "llama3.2:1b"


def ask_ollama(user_text: str) -> str:
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": "You are a helpful assistant. Answer in one short sentence."},
            {"role": "user", "content": user_text},
        ],
        "stream": False,
    }
    response = requests.post(OLLAMA_URL, json=payload, timeout=120)
    response.raise_for_status()
    data = response.json()
    return data["message"]["content"]


if __name__ == "__main__":
    import time

    for i in range(3):
        start = time.perf_counter()
        answer = ask_ollama("Say hello.")
        elapsed = time.perf_counter() - start
        print(f"Appel {i + 1}: {elapsed:.2f} s -> {answer}")
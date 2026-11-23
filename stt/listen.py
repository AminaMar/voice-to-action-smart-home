from stt.record import record
from stt.transcribe import transcribe


def listen(seconds=5, model="base", language="en"):
    """Record from the microphone and return (text, seconds_taken).
    language: "en", "fr", or None for automatic detection."""
    audio = record(seconds)
    return transcribe(audio, model, language)


if __name__ == "__main__":
    print(listen())
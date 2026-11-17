from stt.record import record
from stt.transcribe import transcribe


def listen(seconds=5, model="base"):
    """Record from the microphone and return (text, seconds_taken)."""
    audio = record(seconds)
    return transcribe(audio, model)


if __name__ == "__main__":
    print(listen())
import time
from faster_whisper import WhisperModel

_models = {}

def get_model(size="base"):
    if size not in _models:
        _models[size] = WhisperModel(size, device="cpu", compute_type="int8")
    return _models[size]

def transcribe(audio, size="base", language="en"):
    """audio: a file path or a float32 numpy array at 16 kHz.
    language: "en", "fr", ... or None for automatic detection.
    Returns (text, seconds_taken). Model loading is not counted."""
    model = get_model(size)
    start = time.perf_counter()
    segments, _ = model.transcribe(
        audio, language=language, vad_filter=True, beam_size=1)
    text = " ".join(s.text.strip() for s in segments).strip()
    return text, time.perf_counter() - start

if __name__ == "__main__":
    for size in ("tiny", "base", "small"):
        get_model(size)                # load once, not timed
        transcribe("test.wav", size)   # warm-up run, not reported
        text, secs = transcribe("test.wav", size)
        print(f"{size:5} {secs:5.2f}s  {text!r}")
import sounddevice as sd
import soundfile as sf

SAMPLE_RATE = 16000  # Whisper expects 16 kHz mono

def record(seconds=5, path=None):
    print(f"Speak now ({seconds}s)...")
    audio = sd.rec(int(seconds * SAMPLE_RATE), samplerate=SAMPLE_RATE,
                   channels=1, dtype="float32")
    sd.wait()
    audio = audio.flatten()
    if path:
        sf.write(path, audio, SAMPLE_RATE)
    return audio

if __name__ == "__main__":
    record(5, "test.wav")
    print("Saved test.wav")
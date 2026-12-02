import io
import wave

LIVE_INPUT_RATE = 16000  # Gemini Live input: 16-bit PCM, 16 kHz, mono
LIVE_OUTPUT_RATE = 24000  # Gemini Live output: 16-bit PCM, 24 kHz, mono


def pcm_to_wav(pcm: bytes, rate: int = LIVE_OUTPUT_RATE, channels: int = 1) -> bytes:
    """Wrap raw PCM audio in a WAV container when a non-streaming adapter needs it."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()

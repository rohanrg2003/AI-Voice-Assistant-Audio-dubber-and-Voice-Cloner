"""Speech-to-text with Whisper on Hugging Face."""

from app.config import STT_MODEL, STT_PROVIDER
from app.hf_client import get_client


def speech_to_text(audio_bytes: bytes) -> str:
    result = get_client(STT_PROVIDER).automatic_speech_recognition(audio_bytes, model=STT_MODEL)
    return result.text.strip()

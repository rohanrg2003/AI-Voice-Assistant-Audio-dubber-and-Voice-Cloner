"""Speech-to-text with Whisper large-v3 on Groq (free tier)."""

from app.config import STT_LANGUAGE, STT_MODEL
from app.groq_client import post


def _guess_extension(data: bytes) -> str:
    """Groq reads the format from the file name, so detect it from the bytes."""
    if data[:4] == b"RIFF":
        return "wav"
    if data[:4] == b"OggS":
        return "ogg"
    if data[:4] == b"\x1aE\xdf\xa3":
        return "webm"
    if data[4:8] == b"ftyp":
        return "m4a"
    if data[:4] == b"fLaC":
        return "flac"
    return "mp3"


def speech_to_text(audio_bytes: bytes) -> str:
    data = {"model": STT_MODEL, "response_format": "json", "temperature": "0"}
    if STT_LANGUAGE:
        data["language"] = STT_LANGUAGE  # a language hint makes Kannada far more accurate
    result = post(
        "/audio/transcriptions",
        files={"file": (f"audio.{_guess_extension(audio_bytes)}", audio_bytes)},
        data=data,
    )
    return result["text"].strip()

"""Text-to-speech in your cloned voice, via ElevenLabs.

Enable with USE_CLONED_VOICE=true, ELEVEN_API_KEY and ELEVEN_VOICE_ID in .env.
"""

import requests

from app.config import ELEVEN_API_KEY, ELEVEN_VOICE_ID, REQUEST_TIMEOUT

_session = requests.Session()  # reuses the connection between replies


def text_to_speech_cloned(text: str) -> bytes:
    """Returns MP3 bytes."""
    if not (ELEVEN_API_KEY and ELEVEN_VOICE_ID):
        raise RuntimeError("Set ELEVEN_API_KEY and ELEVEN_VOICE_ID to use the cloned voice.")

    response = _session.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{ELEVEN_VOICE_ID}",
        headers={"xi-api-key": ELEVEN_API_KEY, "Accept": "audio/mpeg"},
        json={
            "text": text,
            "model_id": "eleven_multilingual_v2",
            "voice_settings": {"stability": 0.45, "similarity_boost": 0.75},
        },
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    return response.content

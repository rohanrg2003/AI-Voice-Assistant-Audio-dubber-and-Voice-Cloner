"""Text-to-speech. Uses gTTS by default, or the ElevenLabs cloned voice when enabled."""

import logging
from io import BytesIO

from gtts import gTTS

from app.config import ELEVEN_VOICE_ID, TTS_LANG, USE_CLONED_VOICE


def _gtts(text: str) -> bytes:
    buf = BytesIO()  # in memory: no temp files left on disk
    gTTS(text=text, lang=TTS_LANG).write_to_fp(buf)
    return buf.getvalue()


def text_to_speech(text: str) -> bytes:
    """Returns MP3 bytes."""
    if USE_CLONED_VOICE and ELEVEN_VOICE_ID:
        from app.tts_cloned import text_to_speech_cloned

        try:
            return text_to_speech_cloned(text)
        except Exception as exc:  # fall back to gTTS so the user still hears a reply
            logging.warning("Cloned voice failed, using gTTS instead: %s", exc)
    return _gtts(text)

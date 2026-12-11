"""Central settings, read once from environment variables (or a .env file)."""

import os

from dotenv import load_dotenv

load_dotenv()


def _flag(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


# Hugging Face (speech-to-text + LLM)
HF_API_KEY = os.getenv("HF_API_KEY")
STT_MODEL = os.getenv("STT_MODEL", "openai/whisper-large-v3")
# Auto-routing can pick a provider with no speech-to-text, so pin one.
STT_PROVIDER = os.getenv("STT_PROVIDER", "hf-inference")
LLM_MODEL = os.getenv("LLM_MODEL", "Qwen/Qwen2.5-72B-Instruct")
LLM_MAX_TOKENS = int(os.getenv("LLM_MAX_TOKENS", "400"))
LLM_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", "0.6"))

# How many past messages are sent to the LLM (keeps requests small and fast)
HISTORY_WINDOW = int(os.getenv("HISTORY_WINDOW", "10"))

# Text-to-speech
TTS_LANG = os.getenv("TTS_LANG", "kn")
USE_CLONED_VOICE = _flag("USE_CLONED_VOICE")
ELEVEN_API_KEY = os.getenv("ELEVEN_API_KEY")
ELEVEN_VOICE_ID = os.getenv("ELEVEN_VOICE_ID")

REQUEST_TIMEOUT = float(os.getenv("REQUEST_TIMEOUT", "60"))

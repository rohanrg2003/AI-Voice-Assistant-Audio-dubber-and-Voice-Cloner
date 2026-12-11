"""Central settings, read once from environment variables (or a .env file)."""

import os

from dotenv import load_dotenv

load_dotenv(override=True)  # the project .env wins over system variables


def _flag(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


# Hugging Face: free, only used to download the voice models
HF_API_KEY = os.getenv("HF_API_KEY")
if HF_API_KEY:
    os.environ.setdefault("HF_TOKEN", HF_API_KEY)  # used by huggingface_hub downloads

# Groq, free tier (speech-to-text + LLM): https://console.groq.com/keys
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
STT_MODEL = os.getenv("STT_MODEL", "whisper-large-v3")
STT_LANGUAGE = os.getenv("STT_LANGUAGE", "kn")  # empty = auto-detect
LLM_MODEL = os.getenv("LLM_MODEL", "openai/gpt-oss-120b")
# Used if the main model is retired or unavailable (Groq retires models often).
LLM_FALLBACK_MODEL = os.getenv("LLM_FALLBACK_MODEL", "qwen/qwen3.8-27b")
# How much the model "thinks" before answering; low keeps voice replies fast.
LLM_REASONING_EFFORT = os.getenv("LLM_REASONING_EFFORT", "low")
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

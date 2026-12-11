"""One shared Hugging Face client, reused for every request (connection pooling)."""

from functools import lru_cache

from huggingface_hub import InferenceClient

from app.config import HF_API_KEY, REQUEST_TIMEOUT


@lru_cache(maxsize=1)
def get_client() -> InferenceClient:
    if not HF_API_KEY:
        raise RuntimeError("HF_API_KEY is not set. Add it to your .env file.")
    return InferenceClient(token=HF_API_KEY, timeout=REQUEST_TIMEOUT)

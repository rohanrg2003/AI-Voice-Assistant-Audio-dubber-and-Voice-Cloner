"""Minimal client for Groq's free API (OpenAI-compatible), shared by STT and LLM."""

import requests

from app.config import GROQ_API_KEY, REQUEST_TIMEOUT

BASE_URL = "https://api.groq.com/openai/v1"

_session = requests.Session()  # reuses the connection between requests


def _headers() -> dict:
    if not GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY is not set. Get a free key at https://console.groq.com/keys")
    return {"Authorization": f"Bearer {GROQ_API_KEY}"}


def post(path: str, **kwargs) -> dict:
    response = _session.post(f"{BASE_URL}{path}", headers=_headers(), timeout=REQUEST_TIMEOUT, **kwargs)
    if not response.ok:
        try:
            detail = response.json()["error"]["message"]
        except Exception:
            detail = response.text[:300]
        raise RuntimeError(f"Groq API error {response.status_code}: {detail}")
    return response.json()

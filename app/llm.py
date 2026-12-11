"""Generates the assistant's reply with a chat model on Groq (free tier)."""

import logging

from app.config import (
    LLM_FALLBACK_MODEL,
    LLM_MAX_TOKENS,
    LLM_MODEL,
    LLM_REASONING_EFFORT,
    LLM_TEMPERATURE,
)
from app.groq_client import post
from app.memory import recent_messages

SYSTEM_PROMPT = (
    "You are a friendly, helpful voice assistant. "
    "Always reply in Kannada (ಕನ್ನಡ) script, even if the user mixes in English. "
    "Your reply will be read aloud, so keep it short (2-4 sentences), "
    "conversational, and free of markdown, lists, emojis or code."
)


def get_llm_response(history: list[dict], system_prompt: str = SYSTEM_PROMPT) -> str:
    """`history` must already end with the latest user message."""
    messages = [{"role": "system", "content": system_prompt}, *recent_messages(history)]
    try:
        return _complete(LLM_MODEL, messages, LLM_REASONING_EFFORT)
    except RuntimeError as exc:
        if not LLM_FALLBACK_MODEL or LLM_FALLBACK_MODEL == LLM_MODEL or "404" not in str(exc):
            raise
        logging.warning("%s unavailable, using %s: %s", LLM_MODEL, LLM_FALLBACK_MODEL, exc)
        return _complete(LLM_FALLBACK_MODEL, messages, None)


def _complete(model: str, messages: list[dict], reasoning_effort: str | None) -> str:
    body = {
        "model": model,
        "messages": messages,
        "max_tokens": LLM_MAX_TOKENS,
        "temperature": LLM_TEMPERATURE,
    }
    if reasoning_effort:
        body["reasoning_effort"] = reasoning_effort
    result = post("/chat/completions", json=body)
    return result["choices"][0]["message"]["content"].strip()

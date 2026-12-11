"""Generates the assistant's reply with a chat model on Groq (free tier)."""

from app.config import LLM_MAX_TOKENS, LLM_MODEL, LLM_TEMPERATURE
from app.groq_client import post
from app.memory import recent_messages

SYSTEM_PROMPT = (
    "You are a friendly, helpful voice assistant. "
    "Always reply in Kannada (ಕನ್ನಡ) script, even if the user mixes in English. "
    "Your reply will be read aloud, so keep it short (2-4 sentences), "
    "conversational, and free of markdown, lists, emojis or code."
)


def get_llm_response(history: list[dict]) -> str:
    """`history` must already end with the latest user message."""
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, *recent_messages(history)]
    result = post(
        "/chat/completions",
        json={
            "model": LLM_MODEL,
            "messages": messages,
            "max_tokens": LLM_MAX_TOKENS,
            "temperature": LLM_TEMPERATURE,
        },
    )
    return result["choices"][0]["message"]["content"].strip()

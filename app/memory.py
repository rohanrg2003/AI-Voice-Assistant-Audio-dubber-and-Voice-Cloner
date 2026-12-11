"""Conversation memory kept in Streamlit's session state."""

from app.config import HISTORY_WINDOW


def init_memory(state) -> None:
    if "chat_history" not in state:
        state.chat_history = []


def add_user_message(state, text: str) -> None:
    state.chat_history.append({"role": "user", "content": text})


def add_assistant_message(state, text: str, audio: bytes | None = None) -> None:
    state.chat_history.append({"role": "assistant", "content": text, "audio": audio})


def recent_messages(history: list[dict], window: int = HISTORY_WINDOW) -> list[dict]:
    """Last `window` messages, stripped to the fields the LLM API accepts."""
    return [{"role": m["role"], "content": m["content"]} for m in history[-window:]]


def clear_memory(state) -> None:
    state.chat_history = []

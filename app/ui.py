"""Streamlit interface. Start it with:  streamlit run app/main.py"""

import hashlib

import streamlit as st

from app.config import GROQ_API_KEY, USE_CLONED_VOICE
from app.llm import get_llm_response
from app.memory import add_assistant_message, add_user_message, clear_memory, init_memory
from app.stt import speech_to_text
from app.tts import text_to_speech


@st.cache_data(show_spinner=False, max_entries=50)
def _transcribe(audio_bytes: bytes) -> str:
    # Cached by content: the same recording is never sent to the API twice.
    return speech_to_text(audio_bytes)


@st.cache_data(show_spinner=False, max_entries=50)
def _speak(text: str) -> bytes:
    return text_to_speech(text)


def _handle_turn(user_text: str) -> None:
    """Runs one full turn: store the user message, get a reply, voice it."""
    add_user_message(st.session_state, user_text)
    with st.chat_message("user"):
        st.markdown(user_text)

    with st.chat_message("assistant"):
        try:
            with st.spinner("Thinking..."):
                reply = get_llm_response(st.session_state.chat_history)
        except Exception:
            st.session_state.chat_history.pop()  # don't keep an unanswered message
            raise
        st.markdown(reply)
        audio = None
        try:
            with st.spinner("Generating voice..."):
                audio = _speak(reply)
            st.audio(audio, format="audio/mp3", autoplay=True)
        except Exception as exc:
            st.warning(f"Couldn't generate the spoken reply: {exc}")

    add_assistant_message(st.session_state, reply, audio)


def _render_history() -> None:
    for msg in st.session_state.chat_history:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("audio"):
                st.audio(msg["audio"], format="audio/mp3")


def run() -> None:
    st.set_page_config(page_title="Kannada AI Voice Assistant", page_icon="🎙")
    st.title("🎙 Kannada AI Voice Assistant")

    init_memory(st.session_state)
    st.session_state.setdefault("processed_audio", set())

    with st.sidebar:
        st.caption(f"Voice: {'cloned (ElevenLabs)' if USE_CLONED_VOICE else 'gTTS'}")
        if st.button("Clear conversation"):
            clear_memory(st.session_state)
            st.session_state.processed_audio.clear()
            st.rerun()

    if not GROQ_API_KEY:
        st.error(
            "GROQ_API_KEY is not set. Get a free key at https://console.groq.com/keys "
            "and add it to a .env file in the project folder."
        )
        st.stop()

    _render_history()

    # Voice input: record with the mic or upload a file.
    recorded = st.audio_input("🎤 Record your question (Kannada)")
    uploaded = st.file_uploader("…or upload audio", type=["wav", "mp3", "m4a", "ogg", "webm"])
    typed = st.chat_input("…or type your message")

    try:
        if typed:
            _handle_turn(typed)
            return

        source = recorded or uploaded
        if source is None:
            return
        audio_bytes = source.getvalue()
        digest = hashlib.sha256(audio_bytes).hexdigest()
        if digest in st.session_state.processed_audio:
            return  # already answered; Streamlit re-runs the script on every click

        with st.spinner("Transcribing audio..."):
            user_text = _transcribe(audio_bytes)
        st.session_state.processed_audio.add(digest)
        if not user_text:
            st.warning("I couldn't hear any speech in that audio. Please try again.")
            return
        _handle_turn(user_text)
    except Exception as exc:
        st.error(f"Something went wrong: {exc}")

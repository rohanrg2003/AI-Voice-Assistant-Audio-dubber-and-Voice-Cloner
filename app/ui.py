import streamlit as st
from app.llm import get_llm_response
from app.memory import init_memory, add_user_message, add_assistant_message
from app.tts import text_to_speech
from app.stt import speech_to_text

st.set_page_config(page_title="Kannada AI Voice Assistant", page_icon="🎙")

st.title("🎙 Kannada AI Voice Assistant")

init_memory(st.session_state)

st.subheader("🎧 Speak to the Assistant")

audio_file = st.file_uploader(
    "Upload your voice (Kannada)",
    type=["wav", "mp3", "m4a"]
)

if audio_file:
    st.audio(audio_file)

    with st.spinner("Transcribing audio..."):
        user_text = speech_to_text(audio_file)

    st.markdown(f"**🧑 You said:** {user_text}")
    add_user_message(st.session_state, user_text)

    with st.spinner("Thinking..."):
        reply = get_llm_response(user_text, st.session_state.chat_history)

    add_assistant_message(st.session_state, reply)

    st.markdown(f"**🤖 Assistant:** {reply}")

    audio_out = text_to_speech(reply)
    st.audio(audio_out)

st.subheader("💬 Conversation History")
for msg in st.session_state.chat_history:
    if msg["role"] == "user":
        st.markdown(f"**🧑 You:** {msg['content']}")
    else:
        st.markdown(f"**🤖 Assistant:** {msg['content']}")

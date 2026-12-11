# Kannada AI Voice Assistant

Talk to an AI assistant in Kannada. Record or upload your voice (or type), and it
replies in Kannada text and speech, optionally in your own cloned voice.

**Pipeline:** voice → Whisper large-v3 speech-to-text (Groq) → Llama 3.3 70B (Groq)
→ text-to-speech (gTTS, or an ElevenLabs cloned voice).

Everything in the default setup is free: Groq has a free tier (no card needed) and gTTS
needs no key.

## Setup

```bash
python -m venv venv
venv\Scripts\activate            # Windows  (macOS/Linux: source venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env           # then put your free GROQ_API_KEY in .env
streamlit run app/main.py
```

## Using your cloned voice

1. Put a recording of the target voice in `data/raw/input_audio.wav`.
2. If other people talk in it, isolate one speaker:
   ```bash
   pip install -r scripts/requirements.txt
   python scripts/speaker_seperation.py --list
   python scripts/speaker_seperation.py --speaker SPEAKER_00
   ```
   This writes `data/processed/voice.wav`.
   (Free: needs `HF_API_KEY` and the model's terms accepted on huggingface.co.)
3. Upload that file to ElevenLabs (Voices → Instant Voice Clone) and copy the voice ID.
   Voice cloning needs a paid ElevenLabs plan; without it the app uses free gTTS.
4. In `.env`, set `USE_CLONED_VOICE=true`, `ELEVEN_API_KEY` and `ELEVEN_VOICE_ID`.

If the cloned voice fails, the app falls back to gTTS and logs a warning.

## Project layout

| File | Purpose |
|---|---|
| `app/main.py` | Entry point for `streamlit run` |
| `app/ui.py` | Streamlit interface |
| `app/config.py` | Settings from `.env` |
| `app/stt.py` | Speech-to-text (Whisper) |
| `app/llm.py` | Kannada replies from the chat model |
| `app/groq_client.py` | Shared Groq API client |
| `app/memory.py` | Conversation history |
| `app/tts.py`, `app/tts_cloned.py` | Text-to-speech (gTTS / ElevenLabs) |
| `scripts/speaker_seperation.py` | Extract one speaker from a recording |

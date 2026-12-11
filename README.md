# Amma: a Kannada voice companion

Talk to Amma hands-free, like Alexa, and she replies in Kannada in her own voice,
cloned from a family voice note.

Tap the orb once. It listens, notices when you stop speaking, and Amma answers.
Then it listens again. Tap while she speaks to interrupt, or type instead with the
keyboard button.

**How it works**

| Step | What | Where it runs | Cost |
|---|---|---|---|
| Hearing | Whisper large-v3 speech-to-text | Groq API | Free tier |
| Thinking | GPT-OSS 120B, speaking as Amma | Groq API | Free tier |
| Amma's voice | IndicF5 voice cloning (AI4Bharat) | This computer's GPU | Free |
| Voice setup | Speaker splitting (Silero VAD + ECAPA), Resemble Enhance | This computer | Free |

Recordings, voices and conversations stay on this computer. Only the text of what
is said, and the audio of each question, go to Groq.

## Start

Double-click **start.bat**, or run:

```bash
venv\Scripts\activate
python -m app
```

Then open **http://localhost:8000**. The first start takes about a minute while
Amma's voice model loads; the page says when it's ready.

## Set up Amma's voice (http://localhost:8000/setup)

1. **Voice note:** uses `data/raw/voice_note.*`, or choose another recording.
   Press **Split voices**.
2. **Who is who:** listen to each speaker and press **This is Amma** on her
   clearest short clip.
3. **Amma's voice:** compare **Clear** (enhanced) and **Original** (as recorded)
   and keep the one that sounds most like her.
4. **About Amma:** what she called her daughter, how she spoke, things she loved.
   This shapes how she talks.

## Install from scratch

Needs Python 3.10+, ffmpeg on PATH, and an NVIDIA GPU with 4 GB+ (it also runs on
CPU, slowly).

```bash
python -m venv venv
venv\Scripts\activate
pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu128
pip install -r requirements.txt
pip install resemble-enhance --no-deps
copy .env.example .env      # then add GROQ_API_KEY and HF_API_KEY
```

- `GROQ_API_KEY`: free at https://console.groq.com/keys
- `HF_API_KEY`: a free "Read" token from https://huggingface.co/settings/tokens,
  after accepting the terms at https://huggingface.co/ai4bharat/IndicF5

## Project layout

| Path | Purpose |
|---|---|
| `app/server.py` | Web server and API |
| `app/persona.py` | How Amma speaks (built from the setup page's "About Amma") |
| `app/voice/separation.py` | Split a recording by speaker |
| `app/voice/reference.py` | Pick and cut the best clips of a speaker |
| `app/voice/cloner.py` | IndicF5 voice cloning on the GPU |
| `app/stt.py`, `app/llm.py`, `app/groq_client.py` | Groq speech-to-text and replies |
| `app/tts.py` | gTTS fallback voice (used until a voice is chosen) |
| `web/` | The website: `index.html` (Amma) and `setup.html` |
| `scripts/enhance_voice.py` | Restore phone-quality audio to full bandwidth |
| `data/` | Recordings, voices and settings. Private: never committed |

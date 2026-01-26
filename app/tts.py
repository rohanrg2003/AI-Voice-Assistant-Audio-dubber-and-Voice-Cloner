import requests
import os

HF_API_KEY = os.getenv("HF_API_KEY")
WHISPER_MODEL = "openai/whisper-small"

API_URL = f"https://api-inference.huggingface.co/models/{WHISPER_MODEL}"
HEADERS = {"Authorization": f"Bearer {HF_API_KEY}"}

def speech_to_text(audio_file):
    audio_bytes = audio_file.read()

    response = requests.post(
        API_URL,
        headers=HEADERS,
        data=audio_bytes
    )

    response.raise_for_status()
    return response.json()["text"]



import requests
import os
import tempfile

ELEVEN_API_KEY = os.getenv("ELEVEN_API_KEY")
VOICE_ID = "PASTE_VOICE_ID_HERE"  # will fill later

def text_to_speech_cloned(text):
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE_ID}"

    headers = {
        "xi-api-key": ELEVEN_API_KEY,
        "Content-Type": "application/json"
    }

    payload = {
        "text": text,
        "model_id": "eleven_multilingual_v2",
        "voice_settings": {
            "stability": 0.45,
            "similarity_boost": 0.75
        }
    }

    response = requests.post(url, headers=headers, json=payload)
    response.raise_for_status()

    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".mp3")
    with open(tmp.name, "wb") as f:
        f.write(response.content)

    return tmp.name
USE_CLONED_VOICE = False

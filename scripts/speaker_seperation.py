import os
from pyannote.audio import Pipeline
from pydub import AudioSegment

HF_API_KEY = os.getenv("HF_API_KEY")

# Load diarization pipeline
pipeline = Pipeline.from_pretrained(
    "pyannote/speaker-diarization",
    use_auth_token=HF_API_KEY
)

# Load input audio
audio = AudioSegment.from_file("input_audio.wav")

# Run diarization
diarization = pipeline("input_audio.wav")

# CHANGE THIS after checking speakers
TARGET_SPEAKER = "SPEAKER_0"

output_audio = AudioSegment.empty()

for turn, _, speaker in diarization.itertracks(yield_label=True):
    if speaker == TARGET_SPEAKER:
        start_ms = int(turn.start * 1000)
        end_ms = int(turn.end * 1000)
        output_audio += audio[start_ms:end_ms]

# Export final cleaned voice
output_audio.export("voice.wav", format="wav")

print("✅ Extracted voice.wav")

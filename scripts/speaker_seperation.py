"""Extract one speaker's voice from a recording, to use as a voice-cloning sample.

Usage (from the project root):
    python scripts/speaker_seperation.py --list            # see who speaks, and for how long
    python scripts/speaker_seperation.py --speaker SPEAKER_00

Reads data/raw/input_audio.wav and writes data/processed/voice.wav.
Needs: pip install -r scripts/requirements.txt, HF_API_KEY in .env, and the
pyannote/speaker-diarization-3.1 model terms accepted on huggingface.co.
"""

import argparse
import os
from collections import defaultdict
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INPUT = ROOT / "data" / "raw" / "input_audio.wav"
DEFAULT_OUTPUT = ROOT / "data" / "processed" / "voice.wav"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--list", action="store_true", help="list speakers and their total talk time")
    group.add_argument("--speaker", help="speaker label to extract, e.g. SPEAKER_00")
    args = parser.parse_args()

    if not args.input.is_file() or args.input.stat().st_size == 0:
        raise SystemExit(f"Input audio missing or empty: {args.input}")

    # Heavy imports only after the arguments are checked.
    from pyannote.audio import Pipeline
    from pydub import AudioSegment

    load_dotenv(ROOT / ".env")
    pipeline = Pipeline.from_pretrained(
        "pyannote/speaker-diarization-3.1", use_auth_token=os.getenv("HF_API_KEY")
    )
    diarization = pipeline(str(args.input))
    turns = list(diarization.itertracks(yield_label=True))

    if args.list:
        totals = defaultdict(float)
        for turn, _, speaker in turns:
            totals[speaker] += turn.end - turn.start
        for speaker, seconds in sorted(totals.items(), key=lambda kv: -kv[1]):
            print(f"{speaker}: {seconds:.1f}s")
        return

    audio = AudioSegment.from_file(args.input)
    segments = [
        audio[int(t.start * 1000) : int(t.end * 1000)] for t, _, s in turns if s == args.speaker
    ]
    if not segments:
        raise SystemExit(f"No speech found for {args.speaker}. Run with --list to see the labels.")

    output = sum(segments[1:], segments[0])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    output.export(args.output, format="wav")
    print(f"Extracted {len(output) / 1000:.1f}s of {args.speaker} to {args.output}")


if __name__ == "__main__":
    main()

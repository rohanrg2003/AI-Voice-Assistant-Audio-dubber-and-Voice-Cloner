"""Split a recording into its speakers from the command line (the website's setup page does the same).

Usage (from the project root):
    python scripts/speaker_seperation.py data/raw/voice_note.amr
    python scripts/speaker_seperation.py my_call.m4a --speakers 3 --out data/processed/split

Writes speaker_1.wav, speaker_2.wav, ... and segments.json. Free and local: no gated models.
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", type=Path)
    ap.add_argument("--speakers", type=int, default=2)
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "processed" / "split")
    args = ap.parse_args()

    from app.voice.separation import separate

    result = separate(args.input, args.out, n_speakers=args.speakers)
    for s in result["speakers"]:
        print(f"Speaker {s['id']}: {s['seconds']}s in {s['turns']} turns -> {args.out / s['file']}")


if __name__ == "__main__":
    main()

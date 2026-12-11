"""Saved voices: data/voices/<name>/ref.wav + meta.json (reference words, source clip)."""

from __future__ import annotations

import json
from pathlib import Path

VOICES_DIR = Path(__file__).resolve().parents[2] / "data" / "voices"
ACTIVE = "amma"


def voice_dir(name: str = ACTIVE) -> Path:
    return VOICES_DIR / name


def get_voice(name: str = ACTIVE) -> dict | None:
    d = voice_dir(name)
    meta, ref = d / "meta.json", d / "ref.wav"
    if not (meta.is_file() and ref.is_file()):
        return None
    return json.loads(meta.read_text(encoding="utf-8")) | {"ref_audio": str(ref)}


def save_voice(meta: dict, name: str = ACTIVE) -> dict:
    d = voice_dir(name)
    d.mkdir(parents=True, exist_ok=True)
    (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return get_voice(name)

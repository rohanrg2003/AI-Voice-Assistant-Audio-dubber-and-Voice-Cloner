"""Pick the best reference clips of one speaker for voice cloning."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import soundfile as sf

from app.voice.separation import SR, load_audio

# 5-8 s is plenty for cloning; longer clips make every reply slower to generate
MIN_S, MAX_S = 4.5, 8.0
GUARD_S = 0.35  # trim this much at each edge, away from the other speaker


def _candidates(segments: list[dict], speaker: int) -> list[tuple[float, float]]:
    """Runs of one speaker's turns (joined across tiny pauses), trimmed at the edges."""
    runs: list[list[float]] = []
    for s in sorted(segments, key=lambda s: s["start"]):
        if s["speaker"] != speaker:
            continue
        if runs and s["start"] - runs[-1][1] < 0.6:
            runs[-1][1] = s["end"]
        else:
            runs.append([s["start"], s["end"]])
    out = []
    for a, b in runs:
        a, b = a + GUARD_S, b - GUARD_S
        while b - a >= MIN_S:
            out.append((a, min(b, a + MAX_S)))
            a += MAX_S
    return out


def _score(clip: np.ndarray) -> float:
    """Prefer clips with steady, loud speech and a quiet background."""
    frame = int(0.03 * SR)
    n = len(clip) // frame
    if n < 10:
        return -1
    rms = np.sqrt((clip[: n * frame].reshape(n, frame) ** 2).mean(1) + 1e-10)
    db = 20 * np.log10(rms)
    snr = np.percentile(db, 90) - np.percentile(db, 10)
    voiced = (db > np.percentile(db, 90) - 25).mean()
    clipped = (np.abs(clip) > 0.98).mean()
    return snr * 0.5 + voiced * 20 + min(len(clip) / SR, 10) - clipped * 500


def _embed(clip: np.ndarray) -> np.ndarray:
    import torch

    from app.voice.separation import _encoder

    enc = _encoder()
    with torch.no_grad():
        e = enc.encode_batch(torch.from_numpy(clip)[None].to(enc.device)).squeeze().cpu().numpy()
    return e / np.linalg.norm(e)


def best_clips(source: str | Path, segments_json: str | Path, speaker: int, top: int = 3) -> list[dict]:
    """Rank clips by audio quality and by purity: sounding like this speaker, not the others."""
    segments = json.loads(Path(segments_json).read_text(encoding="utf-8"))["segments"]
    audio = load_audio(source)
    speakers = sorted({s["speaker"] for s in segments})

    def centroid(k):
        parts = [audio[int(s["start"] * SR): int(s["end"] * SR)] for s in segments if s["speaker"] == k]
        return _embed(np.concatenate(parts)) if parts else None

    cents = {k: centroid(k) for k in speakers}
    scored = []
    for a, b in _candidates(segments, speaker):
        clip = audio[int(a * SR): int(b * SR)]
        e = _embed(clip)
        own = float(e @ cents[speaker])
        other = max((float(e @ c) for k, c in cents.items() if k != speaker and c is not None), default=0.0)
        purity = own - other
        scored.append({"start": round(a, 2), "end": round(b, 2), "purity": round(purity, 3),
                       "score": round(_score(clip) + 60 * purity, 2)})
    return sorted(scored, key=lambda c: -c["score"])[:top]


def export_clip(source: str | Path, start: float, end: float, out: str | Path, sr: int = 24000) -> Path:
    """Cut [start, end] from the original recording at the cloning model's sample rate."""
    audio = load_audio(source, sr=sr)[int(start * sr): int(end * sr)]
    fade = int(0.02 * sr)
    audio[:fade] *= np.linspace(0, 1, fade)
    audio[-fade:] *= np.linspace(1, 0, fade)
    audio = audio / (np.abs(audio).max() + 1e-9) * 0.9
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    sf.write(out, audio.astype(np.float32), sr)
    return out

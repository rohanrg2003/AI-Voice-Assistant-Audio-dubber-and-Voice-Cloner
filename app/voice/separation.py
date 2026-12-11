"""Split a recording into its speakers (no gated models needed).

Pipeline: ffmpeg decode -> Silero VAD (where is speech?) -> ECAPA voice
fingerprints on short overlapping windows -> cluster into N speakers ->
smooth into segments -> one WAV per speaker.
"""

from __future__ import annotations

import json
import logging
import subprocess
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import soundfile as sf

SR = 16000
WIN_S = 1.5  # fingerprint window
HOP_S = 0.5  # window step
MIN_SEG_S = 0.6  # shorter turns are merged into their neighbours
GAP_S = 0.25  # silence inserted between a speaker's segments in the output


@dataclass
class Segment:
    speaker: int
    start: float
    end: float

    @property
    def duration(self) -> float:
        return self.end - self.start


def load_audio(path: str | Path, sr: int = SR) -> np.ndarray:
    """Decode any format ffmpeg understands (amr, opus, m4a...) to mono float32."""
    out = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
        capture_output=True,
        check=True,
    ).stdout
    return np.frombuffer(out, dtype=np.float32).copy()


@lru_cache(maxsize=1)
def _vad_model():
    from silero_vad import load_silero_vad

    return load_silero_vad()


@lru_cache(maxsize=1)
def _encoder():
    import torch
    from speechbrain.inference.speaker import EncoderClassifier
    from speechbrain.utils.fetching import LocalStrategy

    device = "cuda" if torch.cuda.is_available() else "cpu"
    return EncoderClassifier.from_hparams(
        source="speechbrain/spkrec-ecapa-voxceleb",
        savedir=str(Path.home() / ".cache" / "speechbrain" / "ecapa"),
        run_opts={"device": device},
        local_strategy=LocalStrategy.COPY,  # Windows blocks symlinks without admin
    )


def speech_regions(audio: np.ndarray) -> list[tuple[float, float]]:
    import torch
    from silero_vad import get_speech_timestamps

    ts = get_speech_timestamps(
        torch.from_numpy(audio), _vad_model(), sampling_rate=SR,
        min_silence_duration_ms=250, speech_pad_ms=60,
    )
    return [(t["start"] / SR, t["end"] / SR) for t in ts]


def _windows(regions: list[tuple[float, float]]) -> list[tuple[float, float]]:
    wins = []
    for start, end in regions:
        if end - start < WIN_S:
            wins.append((start, end))
            continue
        t = start
        while t + WIN_S <= end:
            wins.append((t, t + WIN_S))
            t += HOP_S
        if end - (t - HOP_S + WIN_S) > HOP_S / 2:
            wins.append((end - WIN_S, end))
    return wins


def _embed(audio: np.ndarray, wins: list[tuple[float, float]]) -> np.ndarray:
    import torch

    enc = _encoder()
    n = int(WIN_S * SR)
    batch, lens = [], []
    for s, e in wins:
        chunk = audio[int(s * SR) : int(s * SR) + n][: int((e - s) * SR)]
        lens.append(len(chunk) / n)
        batch.append(np.pad(chunk, (0, n - len(chunk))))
    embs = []
    with torch.no_grad():
        for i in range(0, len(batch), 64):
            x = torch.from_numpy(np.stack(batch[i : i + 64])).to(enc.device)
            l = torch.tensor(lens[i : i + 64], dtype=torch.float32).to(enc.device)
            embs.append(enc.encode_batch(x, l).squeeze(1).cpu().numpy())
    e = np.concatenate(embs)
    return e / np.linalg.norm(e, axis=1, keepdims=True)


def _cluster(emb: np.ndarray, n_speakers: int) -> np.ndarray:
    from sklearn.cluster import KMeans, SpectralClustering

    if len(emb) <= n_speakers:
        return np.arange(len(emb))
    try:
        affinity = np.clip(emb @ emb.T, 0, 1)
        affinity = (affinity + affinity.T) / 2
        return SpectralClustering(
            n_clusters=n_speakers, affinity="precomputed", random_state=0, assign_labels="cluster_qr"
        ).fit_predict(affinity)
    except Exception:
        logging.exception("Spectral clustering failed; using k-means")
        return KMeans(n_clusters=n_speakers, n_init=20, random_state=0).fit_predict(emb)


def _to_segments(regions, wins, labels, n_speakers) -> list[Segment]:
    """Vote per 50 ms frame, then merge runs into segments."""
    step = 0.05
    total = max(e for _, e in regions)
    votes = np.zeros((int(total / step) + 2, n_speakers))
    for (s, e), lab in zip(wins, labels):
        votes[int(s / step) : int(e / step), lab] += 1
    speech = np.zeros(len(votes), dtype=bool)
    for s, e in regions:
        speech[int(s / step) : int(e / step)] = True

    segs: list[Segment] = []
    for i in np.flatnonzero(speech & (votes.sum(1) > 0)):
        spk = int(votes[i].argmax())
        t = i * step
        if segs and segs[-1].speaker == spk and t - segs[-1].end <= step * 1.5:
            segs[-1].end = t + step
        else:
            segs.append(Segment(spk, t, t + step))

    # absorb very short turns into the neighbour (usually clustering noise)
    changed = True
    while changed and len(segs) > 1:
        changed = False
        for i, seg in enumerate(segs):
            if seg.duration < MIN_SEG_S:
                j = i - 1 if i > 0 else i + 1
                segs[j] = Segment(segs[j].speaker, min(segs[j].start, seg.start), max(segs[j].end, seg.end))
                del segs[i]
                changed = True
                break
    merged: list[Segment] = []
    for seg in segs:
        if merged and merged[-1].speaker == seg.speaker and seg.start - merged[-1].end < 0.3:
            merged[-1].end = seg.end
        else:
            merged.append(seg)
    return merged


def separate(path: str | Path, out_dir: str | Path, n_speakers: int = 2) -> dict:
    """Split `path` into speakers. Writes speaker_N.wav + segments.json to out_dir."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    audio = load_audio(path)
    regions = speech_regions(audio)
    if not regions:
        raise ValueError("No speech found in this recording.")
    wins = _windows(regions)
    labels = _cluster(_embed(audio, wins), n_speakers)
    segments = _to_segments(regions, wins, labels, n_speakers)

    # Speaker 1 = whoever talks most
    talk = {k: sum(s.duration for s in segments if s.speaker == k) for k in range(n_speakers)}
    order = sorted(talk, key=talk.get, reverse=True)
    remap = {old: new for new, old in enumerate(order)}
    for s in segments:
        s.speaker = remap[s.speaker]

    gap = np.zeros(int(GAP_S * SR), dtype=np.float32)
    speakers = []
    for k in range(n_speakers):
        own = [s for s in segments if s.speaker == k]
        parts = []
        for s in own:
            parts += [audio[int(s.start * SR) : int(s.end * SR)], gap]
        clip = np.concatenate(parts) if parts else np.zeros(SR, dtype=np.float32)
        wav = out_dir / f"speaker_{k + 1}.wav"
        sf.write(wav, clip, SR)
        speakers.append({
            "id": k + 1,
            "file": wav.name,
            "seconds": round(sum(s.duration for s in own), 1),
            "turns": len(own),
        })

    result = {
        "source": Path(path).name,
        "duration": round(len(audio) / SR, 1),
        "speakers": speakers,
        "segments": [asdict(s) | {"speaker": s.speaker + 1} for s in segments],
    }
    (out_dir / "segments.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result

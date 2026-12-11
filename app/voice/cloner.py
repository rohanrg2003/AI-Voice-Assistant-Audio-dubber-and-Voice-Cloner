"""Speak any Kannada text in a cloned voice, using IndicF5 (free, runs on the local GPU).

The model is loaded once and kept in GPU memory. A "voice" is a short reference
clip (5-15 s of one person speaking) plus the exact words spoken in it.
"""

from __future__ import annotations

import glob
import io
import os
import sys
import threading
from functools import lru_cache
from pathlib import Path

import numpy as np
import soundfile as sf

os.environ.setdefault("WANDB_MODE", "disabled")

REPO_ID = "ai4bharat/IndicF5"
OUT_SR = 24000
_lock = threading.Lock()  # one generation at a time on the GPU


def _model_dir() -> str:
    from huggingface_hub import snapshot_download

    from app.config import HF_API_KEY

    hits = glob.glob(os.path.expanduser(f"~/.cache/huggingface/hub/models--{REPO_ID.replace('/', '--')}/snapshots/*/"))
    return hits[0] if hits else snapshot_download(REPO_ID, token=HF_API_KEY)


def _sf_load(path, *args, **kwargs):
    """torchaudio.load replacement: new torchaudio needs torchcodec just to read a WAV."""
    import torch

    data, sr = sf.read(str(path), dtype="float32", always_2d=True)
    return torch.from_numpy(data.T.copy()), sr


@lru_cache(maxsize=1)
def _load():
    """Build the IndicF5 model and vocoder and load the weights (no torch.compile)."""
    import torch
    import torchaudio
    from safetensors.torch import load_file

    torchaudio.load = _sf_load

    path = _model_dir()
    if path not in sys.path:
        sys.path.insert(0, path)
    from f5_tts.infer.utils_infer import load_vocoder
    from f5_tts.model import CFM, DiT
    from f5_tts.model.utils import get_tokenizer

    device = "cuda" if torch.cuda.is_available() else "cpu"
    vocab_map, vocab_size = get_tokenizer(os.path.join(path, "checkpoints", "vocab.txt"), "custom")
    model = CFM(
        transformer=DiT(dim=1024, depth=22, heads=16, ff_mult=2, text_dim=512, conv_layers=4,
                        text_num_embeds=vocab_size, mel_dim=100),
        mel_spec_kwargs=dict(n_fft=1024, hop_length=256, win_length=1024, n_mel_channels=100,
                             target_sample_rate=OUT_SR, mel_spec_type="vocos"),
        odeint_kwargs=dict(method="euler"),
        vocab_char_map=vocab_map,
    )
    vocoder = load_vocoder(vocoder_name="vocos", is_local=False, device="cpu")

    weights = load_file(os.path.join(path, "model.safetensors"), device="cpu")

    def part(prefix):
        return {k[len(prefix):]: v for k, v in weights.items() if k.startswith(prefix)}

    state = {k: v for k, v in part("ema_model._orig_mod.").items()
             if k not in ("initted", "step") and not k.startswith("mel_spec.")}
    model.load_state_dict(state, strict=False)
    voc_state = part("vocoder._orig_mod.")
    if voc_state:
        vocoder.load_state_dict(voc_state, strict=False)
    del weights

    model = model.to(device).eval()
    vocoder = vocoder.to(device).eval()
    return model, vocoder, device


def warm_up() -> None:
    """Load the model now (takes a while the first time) instead of on the first reply."""
    _load()


def is_available() -> bool:
    try:
        import f5_tts  # noqa: F401
    except ImportError:
        try:
            sys.path.insert(0, _model_dir())
            import f5_tts  # noqa: F401
        except Exception:
            return False
    return True


def synthesize(text: str, ref_audio: str | Path, ref_text: str, nfe_step: int = 32,
               speed: float = 1.0) -> tuple[np.ndarray, int]:
    """Returns (float32 waveform, sample rate) of `text` spoken in the reference voice."""
    from f5_tts.infer.utils_infer import infer_process, preprocess_ref_audio_text

    import torch

    model, vocoder, device = _load()
    with _lock, torch.inference_mode():
        ref_path, ref_txt = preprocess_ref_audio_text(str(ref_audio), ref_text, show_info=lambda *_: None)
        wave, sr, _ = infer_process(
            ref_path, ref_txt, text, model, vocoder, mel_spec_type="vocos",
            show_info=lambda *_: None, progress=_NoProgress, nfe_step=nfe_step,
            speed=speed, device=device,
        )
    wave = np.asarray(wave, dtype=np.float32)
    peak = float(np.abs(wave).max() or 1.0)
    return (wave / peak * 0.9).astype(np.float32), sr


def synthesize_wav_bytes(text: str, ref_audio: str | Path, ref_text: str, **kw) -> bytes:
    wave, sr = synthesize(text, ref_audio, ref_text, **kw)
    buf = io.BytesIO()
    sf.write(buf, wave, sr, format="WAV")
    return buf.getvalue()


class _NoProgress:
    """Silences the tqdm progress bars inside infer_process."""

    @staticmethod
    def tqdm(it, *a, **k):
        return it

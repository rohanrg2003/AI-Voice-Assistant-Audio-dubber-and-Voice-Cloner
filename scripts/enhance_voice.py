"""Restore a phone-quality voice clip to full bandwidth with Resemble Enhance (free, local GPU).

Usage:  python scripts/enhance_voice.py IN.wav OUT.wav [--denoise-only]

Runs as its own process: resemble-enhance imports its training stack (DeepSpeed),
which is stubbed out here and must not leak into the main app.
"""

import argparse
import importlib.machinery
import os
import sys
import types
from pathlib import Path


def _stub_deepspeed() -> None:
    def mod(name):
        m = types.ModuleType(name)
        m.__spec__ = importlib.machinery.ModuleSpec(name, None)
        m.__path__ = []
        sys.modules[name] = m
        return m

    ds = mod("deepspeed")
    acc = mod("deepspeed.accelerator")
    acc.get_accelerator = lambda: None
    ds.accelerator = acc
    ds.DeepSpeedConfig = object
    ds.DeepSpeedEngine = object
    ds.init_distributed = lambda *a, **k: None
    mod("deepspeed.runtime")
    eng = mod("deepspeed.runtime.engine")
    eng.DeepSpeedEngine = object
    utils = mod("deepspeed.runtime.utils")
    utils.clip_grad_norm_ = lambda *a, **k: None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("inp")
    ap.add_argument("out")
    ap.add_argument("--denoise-only", action="store_true")
    ap.add_argument("--nfe", type=int, default=64)
    ap.add_argument("--lambd", type=float, default=0.9, help="denoise strength before enhancing (0-1)")
    ap.add_argument("--tau", type=float, default=0.5, help="prior temperature (0-1)")
    args = ap.parse_args()

    _stub_deepspeed()
    import pathlib

    import soundfile as sf
    import torch

    # The checkpoint was saved on Linux and stores PosixPath objects.
    if os.name == "nt":
        pathlib.PosixPath = pathlib.WindowsPath
    torch.serialization.add_safe_globals([pathlib.PosixPath, pathlib.WindowsPath])

    # resemble-enhance calls float() on fsolve's 1-element array, an error in NumPy 2.
    import scipy.optimize

    _fsolve = scipy.optimize.fsolve
    scipy.optimize.fsolve = lambda *a, **k: _fsolve(*a, **k).item()
    from huggingface_hub import snapshot_download

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from app.config import HF_API_KEY
    from resemble_enhance.enhancer.inference import denoise, enhance

    repo = snapshot_download("ResembleAI/resemble-enhance", allow_patterns=["enhancer_stage2/*"], token=HF_API_KEY)
    run_dir = Path(repo) / "enhancer_stage2"
    device = "cuda" if torch.cuda.is_available() else "cpu"

    wav, sr = sf.read(args.inp, dtype="float32", always_2d=True)
    dwav = torch.from_numpy(wav.mean(1))
    if args.denoise_only:
        out, out_sr = denoise(dwav, sr, device, run_dir=run_dir)
    else:
        out, out_sr = enhance(dwav, sr, device, nfe=args.nfe, solver="midpoint",
                              lambd=args.lambd, tau=args.tau, run_dir=run_dir)
    out = out.cpu().numpy()
    out = out / (abs(out).max() + 1e-9) * 0.9
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    sf.write(args.out, out, out_sr)
    print(f"enhanced {args.inp} -> {args.out} ({out_sr} Hz, {len(out) / out_sr:.1f}s)")


if __name__ == "__main__":
    main()

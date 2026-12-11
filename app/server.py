"""Web server for the voice assistant.  Start with:  python -m app"""

from __future__ import annotations

import json
import logging
import re
import shutil
import subprocess
import sys
import threading
import time
from collections import OrderedDict
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app import persona
from app.llm import get_llm_response
from app.memory import recent_messages
from app.stt import speech_to_text
from app.tts import text_to_speech
from app.voice import store

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
DATA = ROOT / "data"
SPLIT = DATA / "processed" / "split"
NFE_STEPS = 16  # voice quality/speed trade-off; 16 is ~2x real time on an RTX 4050
NFE_FIRST = 10  # the short opening phrase: fewer steps so Amma starts speaking sooner

log = logging.getLogger("amma")
app = FastAPI(title="Amma")
app.mount("/static", StaticFiles(directory=WEB), name="static")

# --------------------------------------------------------------------------- state

history: list[dict] = []
model_state = {"status": "loading", "error": None}
_speech_cache: OrderedDict[tuple, tuple[bytes, str]] = OrderedDict()


def _warm_up() -> None:
    try:
        from app.voice import cloner

        t = time.time()
        cloner.warm_up()
        voice = store.get_voice()
        if voice:  # first generation is slow; do it now, not on her first question
            cloner.synthesize("ನಮಸ್ಕಾರ", voice["ref_audio"], voice["ref_text"], nfe_step=8)
        model_state["status"] = "ready"
        log.warning("Voice model ready in %.0fs", time.time() - t)
    except Exception as exc:  # the app still works, with the gTTS voice
        model_state.update(status="error", error=str(exc))
        log.exception("Voice model failed to load")


@app.on_event("startup")
def _startup() -> None:
    threading.Thread(target=_warm_up, daemon=True).start()


# --------------------------------------------------------------------------- pages


@app.get("/")
def index():
    return FileResponse(WEB / "index.html")


@app.get("/setup")
def setup_page():
    return FileResponse(WEB / "setup.html")


@app.get("/media/{path:path}")
def media(path: str):
    """Audio produced by the setup steps (local only, never data/raw)."""
    base = (DATA / "processed").resolve()
    target = (base / path).resolve()
    if base not in target.parents or not target.is_file():
        raise HTTPException(404)
    return FileResponse(target, headers={"Cache-Control": "no-store"})


@app.get("/voices/{name}/{file}")
def voice_media(name: str, file: str):
    target = (store.VOICES_DIR / name / file).resolve()
    if store.VOICES_DIR.resolve() not in target.parents or not target.is_file():
        raise HTTPException(404)
    return FileResponse(target, headers={"Cache-Control": "no-store"})


# --------------------------------------------------------------------------- conversation


def split_sentences(text: str) -> list[str]:
    """First sentence alone (so Amma starts speaking quickly), then the rest in one piece.

    Every piece costs a fixed amount of GPU work for the reference clip, so fewer,
    longer pieces finish sooner overall; the rest is ready before the first ends.
    """
    parts = [p.strip() for p in re.split(r"(?<=[.!?।|])\s+", text) if p.strip()]
    if not parts:
        return [text]
    first, rest = parts[0], parts[1:]
    while rest and len(first) < 20:  # don't start with a single word
        first += " " + rest.pop(0)
    return [first] + ([" ".join(rest)] if rest else [])


def _reply(user_text: str) -> dict:
    history.append({"role": "user", "content": user_text})
    t = time.time()
    try:
        reply = get_llm_response(history, system_prompt=persona.system_prompt())
        log.warning("timing: reply %.2fs", time.time() - t)
    except Exception:
        history.pop()
        raise
    history.append({"role": "assistant", "content": reply})
    del history[:-40]
    return {"heard": user_text, "reply": reply, "sentences": split_sentences(reply)}


@app.post("/api/talk")
def talk(audio: UploadFile = File(...)):
    data = audio.file.read()
    if len(data) < 2000:
        return {"heard": ""}
    t = time.time()
    heard = speech_to_text(data)
    log.warning("timing: speech-to-text %.2fs", time.time() - t)
    if not heard or len(heard.strip(" .,!?")) < 2:
        return {"heard": ""}
    return _reply(heard)


class TextIn(BaseModel):
    text: str
    first: bool = False  # the opening phrase of a reply (generated faster)


@app.post("/api/text")
def text_message(body: TextIn):
    if not body.text.strip():
        raise HTTPException(400, "Empty message")
    return _reply(body.text.strip())


@app.post("/api/reset")
def reset():
    history.clear()
    return {"ok": True}


def _speak(text: str, voice: dict | None = None, nfe: int = NFE_STEPS) -> tuple[bytes, str]:
    voice = voice if voice is not None else store.get_voice()
    key = (text, voice and voice["ref_audio"], voice and voice.get("ref_text"), voice and voice.get("variant"), nfe)
    if key in _speech_cache:
        _speech_cache.move_to_end(key)
        return _speech_cache[key]
    if voice and model_state["status"] == "ready":
        from app.voice import cloner

        result = (cloner.synthesize_wav_bytes(text, voice["ref_audio"], voice["ref_text"], nfe_step=nfe), "audio/wav")
    else:
        result = (text_to_speech(text), "audio/mpeg")
    _speech_cache[key] = result
    while len(_speech_cache) > 64:
        _speech_cache.popitem(last=False)
    return result


@app.post("/api/speak")
def speak(body: TextIn):
    t = time.time()
    audio, mime = _speak(body.text.strip(), nfe=NFE_FIRST if body.first else NFE_STEPS)
    log.warning("timing: voice %.2fs (%s, first=%s)", time.time() - t, mime, body.first)
    return Response(audio, media_type=mime, headers={"Cache-Control": "no-store"})


@app.get("/api/status")
def status():
    voice = store.get_voice()
    return {
        "model": model_state["status"],
        "model_error": model_state["error"],
        "voice": voice and {k: v for k, v in voice.items() if k != "ref_audio"},
        "profile": persona.load_profile(),
        "split": _load_split(),
    }


# --------------------------------------------------------------------------- setup: split a recording


def _load_split() -> dict | None:
    f = SPLIT / "result.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None


def _build_split(source: Path, n_speakers: int) -> dict:
    from app.voice.reference import best_clips, export_clip
    from app.voice.separation import separate

    if SPLIT.exists():
        shutil.rmtree(SPLIT)
    result = separate(source, SPLIT, n_speakers=n_speakers)
    for spk in result["speakers"]:
        spk["url"] = f"/media/split/{spk['file']}"
        spk["clips"] = []
        for i, c in enumerate(best_clips(source, SPLIT / "segments.json", spk["id"], top=3)):
            out = export_clip(source, c["start"], c["end"], SPLIT / "clips" / f"s{spk['id']}_c{i + 1}.wav")
            spk["clips"].append({**c, "score": float(c["score"]), "url": f"/media/split/clips/{out.name}"})
    result["source_path"] = str(source)
    (SPLIT / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


@app.post("/api/split")
def split_upload(file: UploadFile | None = File(None), n_speakers: int = Form(2), use_existing: bool = Form(False)):
    raw = DATA / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    if use_existing or file is None:
        previous = _load_split()
        candidates = [Path(previous["source_path"])] if previous else []
        candidates += sorted(raw.glob("voice_note.*"))
        source = next((c for c in candidates if c.is_file() and c.stat().st_size > 0), None)
        if not source:
            raise HTTPException(400, "Upload a voice note first.")
    else:
        suffix = Path(file.filename or "note.wav").suffix.lower() or ".wav"
        source = raw / f"upload_{int(time.time())}{suffix}"
        source.write_bytes(file.file.read())
    if not 2 <= n_speakers <= 4:
        raise HTTPException(400, "Between 2 and 4 speakers.")
    return _build_split(source, n_speakers)


# --------------------------------------------------------------------------- setup: choose the voice


class ChooseIn(BaseModel):
    speaker: int
    clip: int = 0  # index into that speaker's best clips
    enhance: bool = True


def _enhance(src: Path, dst: Path) -> bool:
    cmd = [sys.executable, str(ROOT / "scripts" / "enhance_voice.py"), str(src), str(dst)]
    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)
    if proc.returncode != 0:
        log.warning("Voice enhancement failed: %s", proc.stderr[-800:])
    return proc.returncode == 0 and dst.is_file()


@app.post("/api/voice/choose")
def choose_voice(body: ChooseIn):
    from app.voice.reference import export_clip

    split = _load_split()
    if not split:
        raise HTTPException(400, "Split a recording first.")
    spk = next((s for s in split["speakers"] if s["id"] == body.speaker), None)
    if not spk or not spk["clips"]:
        raise HTTPException(400, "That speaker has no usable clip.")
    clip = spk["clips"][max(0, min(body.clip, len(spk["clips"]) - 1))]

    d = store.voice_dir()
    d.mkdir(parents=True, exist_ok=True)
    plain = export_clip(split["source_path"], clip["start"], clip["end"], d / "ref_plain.wav")
    ref_text = speech_to_text(plain.read_bytes())
    enhanced = body.enhance and _enhance(plain, d / "ref_enhanced.wav")
    variant = "enhanced" if enhanced else "plain"
    shutil.copyfile(d / f"ref_{variant}.wav", d / "ref.wav")
    _speech_cache.clear()
    return store.save_voice({
        "speaker": body.speaker, "clip": clip, "ref_text": ref_text,
        "variant": variant, "has_enhanced": bool(enhanced), "created": int(time.time()),
    })


class VoiceUpdate(BaseModel):
    ref_text: str | None = None
    variant: str | None = None  # "plain" or "enhanced"


@app.post("/api/voice/update")
def update_voice(body: VoiceUpdate):
    voice = store.get_voice()
    if not voice:
        raise HTTPException(400, "Choose a voice first.")
    meta = {k: v for k, v in voice.items() if k != "ref_audio"}
    if body.ref_text is not None and body.ref_text.strip():
        meta["ref_text"] = body.ref_text.strip()
    if body.variant in ("plain", "enhanced"):
        src = store.voice_dir() / f"ref_{body.variant}.wav"
        if not src.is_file():
            raise HTTPException(400, f"No {body.variant} version of this voice.")
        shutil.copyfile(src, store.voice_dir() / "ref.wav")
        meta["variant"] = body.variant
    _speech_cache.clear()
    return store.save_voice(meta)


class PreviewIn(BaseModel):
    text: str
    variant: str | None = None


@app.post("/api/voice/preview")
def preview_voice(body: PreviewIn):
    voice = store.get_voice()
    if not voice:
        raise HTTPException(400, "Choose a voice first.")
    if model_state["status"] != "ready":
        raise HTTPException(503, "The voice model is still loading. Try again in a minute.")
    if body.variant in ("plain", "enhanced"):
        voice = voice | {"ref_audio": str(store.voice_dir() / f"ref_{body.variant}.wav"), "variant": body.variant}
    audio, mime = _speak(body.text.strip() or "ನಮಸ್ಕಾರ", voice)
    return Response(audio, media_type=mime, headers={"Cache-Control": "no-store"})


# --------------------------------------------------------------------------- profile


@app.get("/api/profile")
def get_profile():
    return persona.load_profile()


@app.post("/api/profile")
def set_profile(body: dict):
    return persona.save_profile(body)

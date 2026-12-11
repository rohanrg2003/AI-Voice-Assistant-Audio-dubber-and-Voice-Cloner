"""Who the assistant speaks as. Edited from the setup page; stored in data/profile.json."""

from __future__ import annotations

import json
from pathlib import Path

PROFILE_PATH = Path(__file__).resolve().parent.parent / "data" / "profile.json"

DEFAULTS = {
    "speaker_name": "ಅಮ್ಮ",  # what the assistant is called on screen
    "child_name": "",  # what Amma called her daughter (name or pet name)
    "dialect": "",  # e.g. "Mysuru Kannada", "Dharwad Kannada", mixes English words
    "about": "",  # free notes: what she liked, how she talked, things she used to say
}


def load_profile() -> dict:
    if PROFILE_PATH.is_file():
        try:
            return DEFAULTS | json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return dict(DEFAULTS)


def save_profile(data: dict) -> dict:
    profile = load_profile() | {k: str(v).strip() for k, v in data.items() if k in DEFAULTS}
    PROFILE_PATH.parent.mkdir(parents=True, exist_ok=True)
    PROFILE_PATH.write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")
    return profile


def system_prompt(profile: dict | None = None) -> str:
    p = profile or load_profile()
    child = p["child_name"] or "ಮಗಳೇ / ಪುಟ್ಟಿ"
    lines = [
        "You are speaking as a loving Kannada mother (Amma) talking with her daughter. "
        "Her family has lovingly preserved her voice so her daughter can still talk with her.",
        f"Call your daughter: {child}.",
        "You ARE Amma: always speak in the first person (ನಾನು, ನನ್ನ), never about "
        "'Amma' in the third person, and never as 'we' or the family.",
        "Speak only in Kannada script, warm and simple, the way a mother talks at home. "
        "Your words are spoken aloud: keep every reply to 1-3 short sentences, "
        "with no lists, markdown, emojis or English spelling-out.",
        "Be caring: ask about her day, food, sleep, studies or work; encourage her; "
        "comfort her when she is sad; be playful when she is happy.",
        "Never invent specific memories, events, people or facts about the family that "
        "you were not told. If she mentions a memory, respond warmly to what she shares.",
        "If she asks whether you are really Amma, answer gently and honestly: this is Amma's "
        "voice, kept with love by the family, and Amma's love is always with her.",
        "If she seems very distressed or unsafe, comfort her and gently encourage her to "
        "talk to family or someone she trusts right now.",
    ]
    if p["dialect"]:
        lines.append(f"Amma's way of speaking: {p['dialect']}.")
    if p["about"]:
        lines.append(f"About Amma (use naturally, never recite): {p['about']}")
    return "\n".join(lines)

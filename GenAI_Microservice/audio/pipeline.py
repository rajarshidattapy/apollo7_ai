"""Script -> narrated audio + captions. Implements prd.md.

Stages: extract (OpenAI) -> cast voices -> emotion settings -> per-line TTS ->
continuous music bed -> ducked mix -> SRT + scene cue sheet.

Everything is raw PCM (s16le), so mixing needs only the stdlib (wave/audioop).
ffmpeg/pydub are not required.
"""

from __future__ import annotations

import audioop  # ponytail: stdlib mixer, removed in Python 3.13 — swap for numpy/pydub if you upgrade
import hashlib
import json
import os
import re
import time
import wave
from pathlib import Path

import httpx
from dotenv import load_dotenv

BASE = Path(__file__).parent
load_dotenv(BASE / ".env")

OUT = BASE / "out"
CACHE = BASE / "cache"


def _dir(path: Path) -> Path:
    """Directories are recreated on demand — they get deleted between runs."""
    path.mkdir(parents=True, exist_ok=True)
    return path


_dir(OUT)
_dir(CACHE)

EL_KEY = os.getenv("ELEVEN_LABS_API_KEY", "")
OPENAI_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
EL_MODEL = os.getenv("ELEVEN_MODEL", "eleven_multilingual_v2")
EL = "https://api.elevenlabs.io/v1"

SR = 24_000
FMT = "pcm_24000"  # highest PCM rate that doesn't need a Pro plan
DEFAULT_VOICE = "21m00Tcm4TlvDq8ikWAM"  # Rachel

# prd.md §4 — emotion -> voice_settings + speed
EMOTION = {
    "happy": (0.35, 0.6, 1.10),
    "excited": (0.35, 0.6, 1.10),
    "sad": (0.6, 0.25, 0.85),
    "tired": (0.6, 0.25, 0.85),
    "angry": (0.3, 0.7, 1.05),
    "fearful": (0.4, 0.5, 1.10),
    "surprised": (0.4, 0.55, 1.05),
    "sarcastic": (0.45, 0.6, 1.0),
    "whispering": (0.6, 0.4, 0.9),
    "shouting": (0.3, 0.75, 1.05),
    "neutral": (0.5, 0.3, 1.0),
}
PAUSE_MS = {"slow": 400, "medium": 250, "fast": 150}

# Upstream stages (and LLMs) use a much richer emotion vocabulary than we can voice;
# fold it onto the table above rather than dropping everything to neutral.
EMOTION_ALIASES = {
    "afraid": "fearful", "anxious": "fearful", "apprehensive": "fearful", "concerned": "fearful",
    "nervous": "fearful", "scared": "fearful", "tense": "fearful", "worried": "fearful",
    "apologetic": "sad", "grief": "sad", "melancholy": "sad", "regretful": "sad",
    "resigned": "sad", "sorrowful": "sad", "wistful": "sad",
    "annoyed": "angry", "frustrated": "angry", "furious": "angry", "irritated": "angry",
    "cheerful": "happy", "grateful": "happy", "joyful": "happy", "relieved": "happy", "warm": "happy",
    "eager": "excited", "urgent": "excited",
    "astonished": "surprised", "shocked": "surprised",
    "shouts": "shouting", "yelling": "shouting",
    "hushed": "whispering", "quiet": "whispering", "whisper": "whispering",
    "exhausted": "tired", "weary": "tired",
    "calm": "neutral", "curious": "neutral", "determined": "neutral", "flat": "neutral",
    "flatly": "neutral", "observant": "neutral", "philosophical": "neutral", "practical": "neutral",
    "reflective": "neutral", "thoughtful": "neutral", "uncertain": "neutral",
}
PACE_BY_EMOTION = {"sad": "slow", "tired": "slow", "whispering": "slow", "angry": "fast", "excited": "fast"}


def map_emotion(word: str | None) -> str:
    """Nearest voiceable emotion, or neutral."""
    w = str(word or "").strip().lower()
    return w if w in EMOTION else EMOTION_ALIASES.get(w, "neutral")

SPEECH_PEAK = 29_000  # ~-1 dBFS
BED_RMS = 7_000  # beds are levelled by RMS (~-13 dBFS), not peak: one transient in the
BED_CEILING = 26_000  # ambience would otherwise drag the whole bed inaudibly quiet.
# The ceiling is the post-duck peak allowance, leaving headroom for the speech on top.
BED_MAX_GAIN = 32.0  # generated ambience can come back very quiet; lift it even so
DUCK_UNDER = 0.06  # so these gains mean real dBFS: ~-25 dB under speech
DUCK_GAP = 0.45  # and ~-7 dB in gaps — the ~18 dB duck depth from prd.md §0.1
FADE_IN_S, FADE_OUT_S = 2.0, 3.0
FADE_MAX_FRACTION = 0.15  # never ramp more than this much of a short piece

# A duck that jumps straight between the two gains clicks at every line boundary,
# so the envelope is rate-limited like a real ducker: dip fast, recover gently.
DUCK_ATTACK_MS = 40
DUCK_RELEASE_MS = 160
ENV_BLOCK_MS = 5  # envelope resolution
EDGE_FADE_MS = 4  # de-click the start/end of each rendered line

SFX_MODEL = "eleven_text_to_sound_v2"  # the only model that supports loop=true
SFX_MAX_S = 30.0  # hard API ceiling per generation
SFX_PROMPT_INFLUENCE = 0.6  # above the 0.3 default: follow the scene's ambience description closely


# --------------------------------------------------------------------------
# stage 1 — script understanding
# --------------------------------------------------------------------------

EXTRACT_SYSTEM = """You are a script analyst preparing a script for AI voice casting.

WHAT BECOMES A TURN — this decides what the listener hears, so be exact:
- Every line of dialogue is a turn, spoken by its character.
- Narration is a turn too. Prose paragraphs, and anything labelled "Narrator:", are spoken
  by a narrator character - create one (name it "Narrator") whenever the script has prose.
  NEVER drop narration: it usually carries the story.
- Parenthetical stage directions on their own line - "(Meera sighs.)", "(A brief silence.)" -
  are NOT spoken. Skip them as turns, but use them to set the emotion of the surrounding
  lines and to inform "background".
- An inline parenthetical inside a line - "Arjun: (out of breath) I know" - is a delivery
  note: strip it from "text" and fold it into "emotion"/"intensity"/"subtext".
- Split long narration into separate turns at sentence boundaries so captions stay short.
- Keep the turns in script order and cover the whole script from first line to last.

For every character infer: gender (only if clearly implied by name, pronouns or context),
age_range, accent_hint (e.g. "indian english", "british english", "neutral american" -
names and setting are a signal), personality_tone, and description (one sentence on who
they are and how they should sound).

For every turn infer:
- emotion: you MUST pick from the allowed list, even when a more precise word exists
  (an apologetic or regretful line is "sad"; a wistful or reflective one is "neutral").
- intensity: 0.0-1.0
- pace: sad/tired/reflective -> slow, happy/urgent/angry -> fast
- subtext: one short phrase, only when surface emotion and true intent differ
- scene_id: 1-based, incremented at each scene heading or beat boundary

The script may be multilingual. Set "language" to the dominant language (BCP-47) and each
turn's "language" to that line's own language. Keep every turn's text in its original
language and script - never translate or transliterate.

"background" is the continuous ambience bed for the whole piece, as one prompt-ready
sentence describing the environment (e.g. "heavy rain on a tin roof, distant thunder").
Describe sound, not music. Never invent a gender or ethnicity the text doesn't support."""


def _obj(props: dict) -> dict:
    # strict mode requires every property listed in `required` and no extras
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


# Enforced server-side, so `emotion` can only come back as something EMOTION can voice.
# Adding a row to EMOTION widens the enum automatically.
SCENE_SCHEMA = _obj(
    {
        "title": {"type": "string"},
        "summary": {"type": "string"},
        "scene_mood": {"type": "string"},
        "background": {"type": "string"},
        "language": {"type": "string"},
        "characters": {
            "type": "array",
            "items": _obj(
                {
                    "id": {"type": "string"},
                    "name": {"type": "string"},
                    "gender": {"type": "string", "enum": ["male", "female", "unspecified"]},
                    "age_range": {
                        "type": "string",
                        "enum": ["child", "teen", "young_adult", "adult", "elderly", "unspecified"],
                    },
                    "accent_hint": {"type": "string"},
                    "personality_tone": {"type": "string"},
                    "description": {"type": "string"},
                }
            ),
        },
        "turns": {
            "type": "array",
            "items": _obj(
                {
                    "turn_id": {"type": "integer"},
                    "scene_id": {"type": "integer"},
                    "character_id": {"type": "string"},
                    "text": {"type": "string"},
                    "language": {"type": "string"},
                    "emotion": {"type": "string", "enum": list(EMOTION)},
                    "intensity": {"type": "number"},
                    "pace": {"type": "string", "enum": ["slow", "medium", "fast"]},
                    "subtext": {"type": "string"},
                }
            ),
        },
    }
)


def from_screenplay(data: dict) -> dict:
    """OrpheusAI-style screenplay JSON -> Scene JSON, with no LLM call.

    The screenplay already carries characters, per-line emotion, delivery tags and
    scene boundaries, so re-extracting it would be slower, costlier and lossier.

    Narration is placed before a scene's dialogue: the two arrays are separately
    numbered ("n1…" vs "1…"), so there is no interleaved order to recover.
    """
    sp = data.get("screenplay") or data
    analysis = sp.get("analysis") or {}
    chars: dict[str, dict] = {}

    def cid(name: str) -> str:
        if name not in chars:
            chars[name] = {
                "id": f"char_{len(chars) + 1}",
                "name": name,
                "gender": "unspecified",
                "age_range": "unspecified",
                "accent_hint": "",
                "personality_tone": "",
                "description": "",
            }
        return chars[name]["id"]

    for profile in analysis.get("character_profiles") or []:
        name = profile.get("name")
        if not name:
            continue
        cid(name)
        style = profile.get("speaking_style") or ""
        feels = ", ".join(profile.get("dominant_emotions") or [])
        chars[name]["personality_tone"] = style
        chars[name]["description"] = "; ".join(p for p in (style, f"dominant emotions: {feels}" if feels else "") if p)

    def tags(*parts: str | None) -> str:
        return ", ".join(p.strip() for p in parts if p and str(p).strip())

    turns: list[dict] = []

    def add(scene_id: int, name: str, text: str, emotion: str, intensity: float, subtext: str) -> None:
        if not (text or "").strip():
            return
        emotion = map_emotion(emotion)
        turns.append(
            {
                "turn_id": len(turns) + 1,
                "scene_id": scene_id,
                "character_id": cid(name),
                "text": text.strip(),
                "language": sp.get("language") or "en",
                "emotion": emotion,
                "intensity": intensity,
                "pace": PACE_BY_EMOTION.get(emotion, "medium"),
                "subtext": subtext,
            }
        )

    locations: list[str] = []
    for i, sc in enumerate(sp.get("scenes") or [], 1):
        scene_id = sc.get("sequence_number") or i
        # dopamine_intensity is a 1-10 beat score; it maps straight onto style exaggeration
        intensity = min(1.0, max(0.0, float(sc.get("dopamine_intensity") or 5) / 10))
        if sc.get("location"):
            locations.append(sc["location"])
        for n in sc.get("narration") or []:
            add(
                scene_id,
                "Narrator",
                n.get("text", ""),
                n.get("emotional_state") or n.get("tone_cue"),
                intensity,
                tags(n.get("tone_cue")),
            )
        for d in sc.get("dialogue") or []:
            # `text` is the spoken words; the bracket tags in `formatted_line` are only
            # rendered by eleven_v3, so they ride in subtext instead of being read aloud
            add(
                scene_id,
                d.get("character_name") or "Narrator",
                d.get("text", ""),
                d.get("emotional_state") or d.get("tone_cue"),
                intensity,
                tags(d.get("tone_cue"), d.get("cognitive_beat"), d.get("reaction")),
            )

    mood = ", ".join(filter(None, [analysis.get("primary_genre"), *(analysis.get("dominant_emotions") or [])]))
    seen = list(dict.fromkeys(locations))
    return {
        "title": sp.get("title") or "Untitled screenplay",
        "summary": analysis.get("emotional_arc_summary") or "",
        "scene_mood": mood or "neutral",
        "background": f"Ambience of {', then '.join(seen)}" if seen else (mood or "quiet room tone"),
        "language": sp.get("language") or "en",
        "characters": list(chars.values()),
        "turns": turns,
    }


def _as_screenplay(script: str) -> dict | None:
    """Structured screenplay JSON, or None if this is plain prose."""
    text = script.strip()
    if not text.startswith("{"):
        return None
    try:
        data = json.loads(text)
    except ValueError:
        return None
    if isinstance(data, dict) and (data.get("screenplay") or data.get("scenes")):
        return data
    return None


def extract(script: str) -> dict:
    """Raw script -> Scene JSON (prd.md §2)."""
    screenplay = _as_screenplay(script)
    if screenplay is not None:
        print("[stage1] structured screenplay detected — skipping LLM extraction")
        return from_screenplay(screenplay)
    if OPENAI_KEY:
        try:
            return _extract_llm(script)
        except Exception as exc:  # keep the demo alive without a key/quota
            print(f"[stage1] LLM extraction failed ({exc}); using heuristic parser")
    return _extract_naive(script)


def _extract_llm(script: str) -> dict:
    r = httpx.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {OPENAI_KEY}"},
        json={
            "model": OPENAI_MODEL,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "scene", "strict": True, "schema": SCENE_SCHEMA},
            },
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": EXTRACT_SYSTEM},
                {"role": "user", "content": script},
            ],
        },
        timeout=120,
    )
    r.raise_for_status()
    scene = json.loads(r.json()["choices"][0]["message"]["content"])
    if not scene.get("turns"):
        raise ValueError("no turns in LLM output")
    return scene


SCENE_RE = re.compile(r"^\s*[\[\(]?\s*scene\b", re.I)
SPEAKER_RE = re.compile(r"^\s*([A-Z][\w' .-]{1,30}):\s*(.+)$")
STAGE_RE = re.compile(r"^\s*\(.*\)\s*$", re.S)  # a whole line in parens = stage direction
INLINE_RE = re.compile(r"\(([^()]{0,60})\)\s*")  # "(out of breath) I know" = delivery note


def _extract_naive(script: str) -> dict:
    """No-LLM fallback: 'Name: line' becomes dialogue, everything else narration."""
    chars: dict[str, dict] = {}
    turns: list[dict] = []
    scene_id = 1

    def char_id(name: str) -> str:
        if name not in chars:
            chars[name] = {
                "id": f"char_{len(chars) + 1}",
                "name": name,
                "gender": "unspecified",
                "age_range": "adult",
                "accent_hint": "",
                "personality_tone": "",
                "description": "Inferred without an LLM — set OPENAI_API_KEY for real casting notes.",
            }
        return chars[name]["id"]

    char_id("Narrator")
    for raw in script.splitlines():
        line = raw.strip()
        if not line or set(line) <= {"-", "="}:
            continue
        if SCENE_RE.match(line):
            if turns:
                scene_id += 1
            continue
        if STAGE_RE.match(line):  # stage directions are never spoken
            continue
        m = SPEAKER_RE.match(line)
        speaker, text = (m.group(1).strip(), m.group(2).strip()) if m else ("Narrator", line)
        subtext = " ".join(INLINE_RE.findall(text)).strip()
        text = INLINE_RE.sub("", text).strip()
        if not text:
            continue
        for sentence in _sentences(text):
            turns.append(
                {
                    "turn_id": len(turns) + 1,
                    "scene_id": scene_id,
                    "character_id": char_id(speaker),
                    "text": sentence,
                    "emotion": "neutral",
                    "intensity": 0.5,
                    "pace": "medium",
                    "subtext": subtext,
                }
            )
    return {
        "title": "Untitled script",
        "scene_mood": "neutral narration",
        "background": "soft ambient underscore, sparse and unobtrusive",
        "language": "en",
        "summary": "",
        "characters": list(chars.values()),
        "turns": turns,
    }


def _sentences(text: str) -> list[str]:
    """Split into caption-sized chunks; long sentences split on commas."""
    out = []
    for part in re.split(r"(?<=[.!?…])\s+", text):
        part = part.strip()
        if not part:
            continue
        while len(part) > 160:
            cut = part.rfind(",", 0, 160)
            cut = cut + 1 if cut > 60 else 160
            out.append(part[:cut].strip())
            part = part[cut:].strip()
        out.append(part)
    return out


# --------------------------------------------------------------------------
# stage 2 — voice assignment
# --------------------------------------------------------------------------


def voice_bank(max_age_days: int = 7) -> list[dict]:
    """Cached voice pool. Shared library first, own voices as fallback."""
    path = _dir(CACHE) / "voices.json"
    try:
        if path.exists() and time.time() - path.stat().st_mtime < max_age_days * 86400:
            return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:  # stale/corrupt cache must never fail a render
        print(f"[stage2] voice cache unreadable ({exc}); refetching")

    voices: list[dict] = []
    for url, key, params in (
        (f"{EL}/shared-voices", "voices", {"page_size": 100}),
        (f"{EL}/voices", "voices", {}),
    ):
        try:
            r = httpx.get(url, headers=_el_headers(), params=params, timeout=60)
            r.raise_for_status()
            for v in r.json().get(key, []):
                labels = v.get("labels") or {}
                voices.append(
                    {
                        "voice_id": v.get("voice_id"),
                        "name": v.get("name", ""),
                        "gender": (v.get("gender") or labels.get("gender") or "").lower(),
                        "age": (v.get("age") or labels.get("age") or "").lower(),
                        "accent": (v.get("accent") or labels.get("accent") or "").lower(),
                    }
                )
            if voices:
                break
        except Exception as exc:
            print(f"[stage2] {url} unavailable ({exc})")

    if voices:
        try:
            path.write_text(json.dumps(voices), encoding="utf-8")
        except OSError as exc:
            print(f"[stage2] could not cache voice bank ({exc}); continuing")
    return voices


def cast(characters: list[dict]) -> dict[str, str]:
    """One voice per character, locked for the whole script (prd.md §3.2)."""
    bank = voice_bank()
    used: set[str] = set()
    assigned: dict[str, str] = {}

    for ch in characters:
        gender = (ch.get("gender") or "").lower()
        age = (ch.get("age_range") or "").lower().replace("_", " ")
        accent = (ch.get("accent_hint") or "").lower()
        # progressively relax: accent -> age -> gender -> anything
        for want_accent, want_age, want_gender in ((1, 1, 1), (0, 1, 1), (0, 0, 1), (0, 0, 0)):
            pool = [
                v
                for v in bank
                if v["voice_id"] not in used
                and (not want_gender or gender in ("", "unspecified") or v["gender"] == gender)
                and (not want_age or not age or not v["age"] or v["age"].split()[0] in age)
                and (not want_accent or not accent or not v["accent"] or v["accent"] in accent or accent in v["accent"])
            ]
            if pool:
                assigned[ch["id"]] = pool[0]["voice_id"]
                used.add(pool[0]["voice_id"])
                break
        else:
            assigned[ch["id"]] = DEFAULT_VOICE
    return assigned


# --------------------------------------------------------------------------
# stage 3 — prosody
# --------------------------------------------------------------------------


def prosody(turn: dict) -> tuple[str, dict]:
    """Turn -> (text with audio tags, voice_settings incl. speed)."""
    raw = str(turn.get("emotion") or "neutral")
    emotion = map_emotion(raw)
    if raw.lower() not in EMOTION and emotion == "neutral" and raw.lower() != "neutral":
        print(f"[stage3] unmapped emotion {raw!r} -> neutral; add it to EMOTION_ALIASES to voice it")
    stability, style, speed = EMOTION[emotion]
    style = round(min(1.0, style * (0.5 + float(turn.get("intensity") or 0.5))), 2)
    speed = {"slow": speed * 0.92, "fast": speed * 1.08}.get(str(turn.get("pace") or ""), speed)
    settings = {
        "stability": stability,
        "similarity_boost": 0.75,
        "style": style,
        "speed": round(min(1.2, max(0.7, speed)), 2),
    }

    text = turn["text"]
    if EL_MODEL.startswith("eleven_v3"):  # v2 would read the tags aloud
        tag = turn.get("emotion", "neutral")
        if turn.get("subtext"):
            tag = f"{tag}, {turn['subtext']}"
        if tag != "neutral":
            text = f"[{tag}] {text}"
    return text, settings


# --------------------------------------------------------------------------
# stages 4-6 — ElevenLabs calls
# --------------------------------------------------------------------------


def _el_headers() -> dict:
    if not EL_KEY:
        raise RuntimeError("ELEVEN_LABS_API_KEY missing in audio/.env")
    return {"xi-api-key": EL_KEY}


def tts(text: str, voice_id: str, settings: dict) -> bytes:
    """One line -> raw PCM. Narration mode (prd.md §5)."""
    r = httpx.post(
        f"{EL}/text-to-speech/{voice_id}",
        headers=_el_headers(),
        params={"output_format": FMT},
        json={"text": text, "model_id": EL_MODEL, "voice_settings": settings},
        timeout=180,
    )
    r.raise_for_status()
    return r.content


def background_bed(prompt: str, length_ms: int) -> bytes:
    """One continuous background bed for the whole runtime (prd.md §6).

    Uses Text-to-Sound-Effects, which caps a generation at 30s — so anything longer
    is generated as a seamless loop (`loop=true`) and repeated by _fit().
    Cached by prompt+duration; generation is billed per call.
    """
    seconds = round(max(0.5, min(SFX_MAX_S, length_ms / 1000)), 1)
    key = hashlib.sha256(f"{prompt}|{seconds}".encode()).hexdigest()[:16]
    path = _dir(CACHE) / f"bed_{key}.pcm"
    if path.exists():
        return path.read_bytes()
    r = httpx.post(
        f"{EL}/sound-generation",
        headers=_el_headers(),
        params={"output_format": FMT},
        json={
            "text": prompt,
            "model_id": SFX_MODEL,
            "loop": True,
            "duration_seconds": seconds,
            "prompt_influence": SFX_PROMPT_INFLUENCE,
        },
        timeout=300,
    )
    r.raise_for_status()
    try:
        path.write_bytes(r.content)
    except OSError as exc:
        print(f"[stage6] could not cache bed ({exc}); continuing")
    return r.content


# --------------------------------------------------------------------------
# stage 7 — mix (pure stdlib)
# --------------------------------------------------------------------------


def silence(ms: int) -> bytes:
    return b"\x00" * (2 * int(SR * ms / 1000))


def timeline(segments: list[tuple[bytes, bool]]) -> list[tuple[float, float]]:
    """Byte segments -> (start, end) seconds for each speech segment."""
    spans, pos = [], 0
    for pcm, is_speech in segments:
        start = pos / 2 / SR
        pos += len(pcm)
        if is_speech:
            spans.append((round(start, 3), round(pos / 2 / SR, 3)))
    return spans


def _fit(bed: bytes, n: int) -> bytes:
    if not bed:
        return b""
    out = bed * (n // len(bed) + 1)
    return out[: n - n % 2]


def _ramp(body: bytearray, span: int, fade_in: bool, steps: int) -> None:
    """Linear ramp over `span` bytes, in chunks — a handful of audioop calls."""
    span &= ~1
    if span < steps * 2:
        return
    chunk = (span // steps) & ~1
    for i in range(steps):
        g = (i + 1) / steps if fade_in else 1 - (i + 1) / steps
        lo = i * chunk if fade_in else len(body) - span + i * chunk
        body[lo : lo + chunk] = audioop.mul(bytes(body[lo : lo + chunk]), 2, g)


def _fade(pcm: bytes) -> bytes:
    body = bytearray(pcm)
    cap = int(len(body) * FADE_MAX_FRACTION)
    _ramp(body, min(int(SR * FADE_IN_S) * 2, cap), True, 24)
    _ramp(body, min(int(SR * FADE_OUT_S) * 2, cap), False, 24)
    return bytes(body)


def edge_fade(pcm: bytes, ms: float = EDGE_FADE_MS) -> bytes:
    """A few ms of ramp at each end, so a clip that starts mid-waveform doesn't click."""
    body = bytearray(pcm)
    span = min(int(SR * ms / 1000) * 2, len(body) // 4)
    _ramp(body, span, True, 8)
    _ramp(body, span, False, 8)
    return bytes(body)


def normalize(pcm: bytes, target: int = SPEECH_PEAK, max_gain: float = 8.0) -> bytes:
    # ponytail: peak normalise to ~-1 dBFS instead of -16 LUFS; swap in pyloudnorm if loudness matters
    peak = audioop.max(pcm, 2) or 1
    return audioop.mul(pcm, 2, min(max_gain, target / peak))


def level_bed(pcm: bytes) -> bytes:
    """Level a bed by RMS so its *perceived* loudness is predictable.

    Peak normalising ambience is wrong: a single transient (a brake screech, a
    thunderclap) pins the peak and leaves the bed inaudible. Generated beds often
    arrive already peaking at full scale, so the clip guard is measured against the
    loudest the bed can get *after* ducking — otherwise it blocks the lift entirely.
    """
    rms = audioop.rms(pcm, 2) or 1
    peak = audioop.max(pcm, 2) or 1
    return audioop.mul(pcm, 2, min(BED_MAX_GAIN, BED_RMS / rms, BED_CEILING / (peak * DUCK_GAP)))


def duck_bed(segments: list[tuple[bytes, bool]], bed: bytes) -> bytes:
    """Bed looped to the speech length, ducked under speech regions, faded in/out.

    Returned as its own stem so it can be exported and re-mixed downstream.
    """
    total = sum(len(pcm) for pcm, _ in segments)
    if not bed or not total:
        return b""
    # Level the generated bed FIRST: ambience comes back at wildly different
    # levels, and ducking a quiet bed by a fixed gain makes it inaudible.
    fitted = level_bed(_fit(bed, total))

    # Per-segment target gains, as (end_byte, gain) boundaries.
    bounds, pos = [], 0
    for pcm, is_speech in segments:
        pos += len(pcm)
        bounds.append((pos, DUCK_UNDER if is_speech else DUCK_GAP))

    block = max(2, int(SR * ENV_BLOCK_MS / 1000) * 2)
    span = DUCK_GAP - DUCK_UNDER
    down = span * ENV_BLOCK_MS / DUCK_ATTACK_MS  # max gain change per block
    up = span * ENV_BLOCK_MS / DUCK_RELEASE_MS
    out, gain, i = [], bounds[0][1], 0
    for off in range(0, len(fitted), block):
        while i < len(bounds) - 1 and off >= bounds[i][0]:
            i += 1
        target = bounds[i][1]
        gain = min(target, gain + up) if target > gain else max(target, gain - down)
        out.append(audioop.mul(fitted[off : off + block], 2, gain))
    return _fade(b"".join(out))


def stems(segments: list[tuple[bytes, bool]], bed: bytes = b"") -> tuple[bytes, bytes, bytes]:
    """(speech, background, mixed) — all the same length, sample-aligned (prd.md §7)."""
    speech = b"".join(pcm for pcm, _ in segments)
    if not speech:
        return b"", b"", b""
    speech = normalize(speech)
    background = duck_bed(segments, bed)
    if not background:
        return speech, b"", speech
    mixed = audioop.add(speech, background, 2)  # audioop clips rather than wrapping
    peak = audioop.max(mixed, 2)
    if peak > 31_000:  # scale the sum back rather than let it hit the rails
        mixed = audioop.mul(mixed, 2, 31_000 / peak)
    return speech, background, mixed


def mix(segments: list[tuple[bytes, bool]], bed: bytes = b"") -> bytes:
    return stems(segments, bed)[2]


def write_wav(path: Path, pcm: bytes) -> float:
    _dir(path.parent)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm)
    return len(pcm) / 2 / SR


# --------------------------------------------------------------------------
# stage 8 — timing export
# --------------------------------------------------------------------------


def srt_time(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def build_srt(cues: list[dict]) -> str:
    return "\n".join(
        f"{i}\n{srt_time(c['start'])} --> {srt_time(c['end'])}\n{c['text']}\n"
        for i, c in enumerate(cues, 1)
    )


def build_cue_sheet(cues: list[dict]) -> list[dict]:
    """Per-beat image cue sheet from real rendered timestamps (prd.md §8.2)."""
    beats: list[dict] = []
    for c in cues:
        if beats and beats[-1]["scene_id"] == c["scene_id"]:
            beats[-1]["end"] = c["end"]
        else:
            beats.append({"beat_id": len(beats) + 1, "scene_id": c["scene_id"], "start": c["start"], "end": c["end"]})
    return beats


# --------------------------------------------------------------------------
# orchestration
# --------------------------------------------------------------------------


def render_script(script: str, music: bool = True, job: str | None = None) -> dict:
    job = job or hashlib.sha256(f"{script}{time.time()}".encode()).hexdigest()[:12]
    scene = extract(script)
    voices = cast(scene.get("characters", []))
    names = {c["id"]: c.get("name", c["id"]) for c in scene.get("characters", [])}

    segments: list[tuple[bytes, bool]] = []
    cues: list[dict] = []
    for turn in scene["turns"]:
        text, settings = prosody(turn)
        pcm = edge_fade(tts(text, voices.get(turn.get("character_id"), DEFAULT_VOICE), settings))
        segments.append((pcm, True))
        segments.append((silence(PAUSE_MS.get(turn.get("pace"), 250)), False))
        cues.append(
            {
                "turn_id": turn.get("turn_id", len(cues) + 1),
                "scene_id": turn.get("scene_id", 1),
                "speaker": names.get(turn.get("character_id"), "Narrator"),
                "text": turn["text"],
                "language": turn.get("language") or scene.get("language", ""),
                "emotion": turn.get("emotion", "neutral"),
                "start": 0.0,
                "end": 0.0,
            }
        )

    for cue, (start, end) in zip(cues, timeline(segments)):
        cue["start"], cue["end"] = start, end

    total_ms = int(sum(len(p) for p, _ in segments) / 2 / SR * 1000)
    bed, bed_prompt = b"", ""
    if music and total_ms:
        try:
            ambience = (
                scene.get("background") or scene.get("background_suggestion") or scene.get("scene_mood") or "calm room"
            )
            bed_prompt = f"{ambience}. Continuous ambient background loop, steady and unobtrusive, no speech."
            bed = background_bed(bed_prompt, total_ms)
        except Exception as exc:
            bed_prompt = ""
            print(f"[stage6] background unavailable ({exc}); rendering speech only")

    _, background, mixed = stems(segments, bed)
    duration = write_wav(OUT / f"{job}.wav", mixed)

    (OUT / f"{job}.srt").write_text(build_srt(cues), encoding="utf-8")
    beats = build_cue_sheet(cues)
    (OUT / f"{job}.json").write_text(
        json.dumps(
            {"scene": scene, "voices": voices, "background_prompt": bed_prompt, "captions": cues, "cue_sheet": beats},
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    return {
        "job": job,
        "duration": round(duration, 2),
        "audio_url": f"/out/{job}.wav",
        "srt_url": f"/out/{job}.srt",
        "data_url": f"/out/{job}.json",
        "has_background": bool(background),
        "background_prompt": bed_prompt,
        "scene": scene,
        "voices": voices,
        "captions": cues,
        "cue_sheet": beats,
    }

"""Script -> narrated audio + captions. Implements prd.md.

Stages: extract (OpenAI) -> cast voices -> emotion settings -> per-line TTS ->
continuous music bed -> ducked mix -> SRT + scene cue sheet.

Everything is raw PCM (s16le), so mixing needs only the stdlib (wave/audioop).
ffmpeg/pydub are not required.
"""

from __future__ import annotations

import array
import audioop  # ponytail: stdlib mixer, removed in Python 3.13 — swap for numpy/pydub if you upgrade
import hashlib
import json
import math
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
# Not a cache: a cloned voice_id is a billed artefact living on ElevenLabs, and losing
# the map means re-cloning every character. out/ and cache/ are disposable; this isn't.
PROJECTS = BASE / "projects"


def _dir(path: Path) -> Path:
    """Directories are recreated on demand — they get deleted between runs."""
    path.mkdir(parents=True, exist_ok=True)
    return path


_dir(OUT)
_dir(CACHE)
_dir(PROJECTS)

EL_KEY = os.getenv("ELEVEN_LABS_API_KEY", "")
OPENAI_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
EL_MODEL = os.getenv("ELEVEN_MODEL", "eleven_multilingual_v2")
EL = "https://api.elevenlabs.io/v1"

SR = 24_000
FMT = "pcm_24000"  # highest PCM rate that doesn't need a Pro plan
DEFAULT_VOICE = "21m00Tcm4TlvDq8ikWAM"  # Rachel
TTS_RETRIES = 2  # eleven_v3 is alpha: a generation can come back short or fail outright
# Anti-garbage floor only — a few seconds of opus, enough to reject an empty or truncated
# upload. The real duration gate is client-side, where the sample can actually be decoded;
# guessing seconds from a compressed byte count would be a fiction at any bitrate.
MIN_SAMPLE_BYTES = 20_000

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
# Every generation is levelled on its own, BEFORE anything is concatenated or mixed:
# ElevenLabs does not hold loudness across calls, so a shouted line and a sorrowful one
# come back genuinely different, and normalising only the finished mix keeps every one
# of those jumps. These are the per-line reference levels (roughly -16 LUFS / -1.5 dBTP).
LINE_RMS = 5_000
LINE_TP = 27_600
LINE_MAX_GAIN = 12.0
LOUDNESS_GATE = 0.1  # ignore blocks >20 dB below the loudest, as R128's gating does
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
DUCK_ATTACK_MS = 80
DUCK_RELEASE_MS = 250
# ...but a ramp that only *starts* at the first syllable leaves that syllable buried under
# an un-ducked bed. The envelope is dilated forward by the attack time so the dip lands
# already-complete on the word, the way a real ducker's lookahead does.
DUCK_LOOKAHEAD_MS = DUCK_ATTACK_MS
ENV_BLOCK_MS = 20  # speech-activity + envelope resolution
ENV_BLOCK = max(2, int(SR * ENV_BLOCK_MS / 1000) * 2)  # ...the same block, in bytes
SPEECH_GATE = 400  # RMS above which a block counts as speech (~-38 dBFS)
EDGE_FADE_MS = 4  # de-click the start/end of each rendered line

# "Far away" is a directorial choice, never an accident of un-levelled audio: it is applied
# only to lines and cues Stage C tagged. Air eats highs long before it eats level.
DISTANCE_DB = -8.0
DISTANCE_LOWPASS_HZ = 2500

EVENT_RMS = 12_000  # discrete SFX sit above the ambience bed so they read as events
# An event is spectrally denser than ambience, so it masks speech harder at the same gain.
# It ducks BELOW ambience when it overlaps a word (0.035 * EVENT_RMS ~= 0.06 * BED_RMS),
# and plays at full level in gaps — where snapping tries to put it in the first place.
EVENT_DUCK_UNDER, EVENT_DUCK_GAP = 0.035, 1.0
EVENT_SNAP_S = 1.5  # nudge an event this far to land in a silence gap
EVENT_SNAP_MIN_GAP_S = 0.15  # ...but only into a gap at least this long
CROSSFADE_S = 1.5  # overlap between one scene's ambience and the next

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


DESIGN_SYSTEM = """You are a sound designer and script supervisor for an audio drama.

You get the script's lines, each with an id, its scene, its speaker, and its text.

1. ORDER. Each scene gives you its narration and its dialogue as two SEPARATE lists. Their
   true interleaving was lost upstream and you must rebuild it from the content — do not
   simply concatenate the two lists. Return every line id exactly once, in the order a
   listener should hear them, scene by scene.
   Narration that establishes a place or time opens the scene. Narration that reacts to
   something said ("He didn't answer", "She looked away") comes AFTER the line it reacts to.
   A shout or warning during an action comes BEFORE the narration describing what happened.
   Example — a scene with narration [n3 "He didn't answer."] and dialogue [7 "It's cancer.",
   8 "Which stage?"] is heard as: 7, n3, 8. Reason about each line the same way.

2. SOUND DESIGN. Propose the background track as cues anchored to line ids:
   - type "ambience": the continuous bed for a stretch of the story. One per distinct
     location or mood - a handful for the whole piece, not one per line. It plays from its
     anchor line until the next ambience cue starts. Describe a steady, loopable
     environment, never a one-off noise.
   - type "event": a discrete sound at a moment - a door, an impact, a rumble. Anchor it to
     the line whose action it belongs to and give it a short duration. Use these sparingly,
     only where the text names a physical event.
   Prompts describe sound only: no music genre words, no speech, no dialogue.
   Anchor every cue to a line id that exists.

3. DISTANCE. Something is "far" only when the script puts the source away from the
   listener - a shout from across a valley, a voice through a wall, a rumble from up the
   hill. Put those line ids in "distant_line_ids", and set a cue's "perceived_distance"
   to "far" for the same reason; otherwise "near".
   Use it sparingly. Every untagged line is heard at the same reference level, and that
   is deliberate: distance is a directorial choice, not the default."""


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

    def add(scene_id: int, name: str, text: str, emotion: str, intensity: float, subtext: str,
            line_id: str = "") -> None:
        if not (text or "").strip():
            return
        emotion = map_emotion(emotion)
        turns.append(
            {
                "turn_id": len(turns) + 1,
                "line_id": str(line_id or len(turns) + 1),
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
                n.get("id", ""),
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
                d.get("id", ""),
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


DESIGN_SCHEMA = _obj(
    {
        "order": {"type": "array", "items": {"type": "string"}},
        "distant_line_ids": {"type": "array", "items": {"type": "string"}},
        "cues": {
            "type": "array",
            "items": _obj(
                {
                    "type": {"type": "string", "enum": ["ambience", "event"]},
                    "prompt": {"type": "string"},
                    "anchor_line_id": {"type": "string"},
                    "duration_seconds": {"type": "number"},
                    "perceived_distance": {"type": "string", "enum": ["near", "far"]},
                }
            ),
        },
    }
)


def plan_sound(scene: dict) -> dict:
    """Stage C — one LLM call returning the line order and the background cue list."""
    # Grouped per scene with narration and dialogue kept apart: handing over one
    # pre-flattened list invites the model to echo it back instead of interleaving.
    scenes: dict[int, dict] = {}
    for t in scene["turns"]:
        sid = t.get("scene_id", 1)
        group = scenes.setdefault(sid, {"scene": sid, "narration": [], "dialogue": []})
        entry = {"id": t["line_id"], "text": t["text"]}
        if t.get("speaker") == "Narrator":
            group["narration"].append(entry)
        else:
            group["dialogue"].append({**entry, "speaker": t.get("speaker", "")})
    lines = [scenes[k] for k in sorted(scenes)]
    r = httpx.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {OPENAI_KEY}"},
        json={
            "model": OPENAI_MODEL,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "sound_design", "strict": True, "schema": DESIGN_SCHEMA},
            },
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": DESIGN_SYSTEM},
                {
                    "role": "user",
                    "content": json.dumps(
                        {"title": scene.get("title"), "mood": scene.get("scene_mood"), "scenes": lines},
                        ensure_ascii=False,
                    ),
                },
            ],
        },
        timeout=180,
    )
    r.raise_for_status()
    return json.loads(r.json()["choices"][0]["message"]["content"])


def apply_order(turns: list[dict], order: list[str]) -> list[dict]:
    """Stage A — reorder lines *within* each scene by the resolved order.

    Scenes stay in sequence and keep their own lines: the resolver is only trusted to
    interleave narration with dialogue, not to move a line into another scene or drop
    it. A line the resolver omitted keeps the position it originally followed.
    """
    rank = {lid: i for i, lid in enumerate(dict.fromkeys(order))}
    missing = [t["line_id"] for t in turns if t["line_id"] not in rank]
    if missing:
        print(f"[stageA] {len(missing)} line(s) absent from the resolved order; keeping their place")

    ordered: list[dict] = []
    for scene_id in dict.fromkeys(t.get("scene_id", 1) for t in turns):
        group, last = [], -1.0
        for turn in (t for t in turns if t.get("scene_id", 1) == scene_id):
            if turn["line_id"] in rank:
                last = float(rank[turn["line_id"]])
            else:
                last += 1e-3  # sits just after whatever it originally followed
            group.append((last, turn))
        ordered += [t for _, t in sorted(group, key=lambda pair: pair[0])]
    return ordered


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
                    "line_id": str(len(turns) + 1),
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


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9_-]+", "_", str(name).strip().lower()).strip("_")[:60] or "default"


def voice_map(project: str) -> dict[str, dict]:
    """character_voice_map for one project (prd.md §3.3): name -> {voice_id, source, sample_hash}."""
    try:
        return json.loads((PROJECTS / f"{_slug(project)}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_voice_map(project: str, mapping: dict[str, dict]) -> dict[str, dict]:
    _dir(PROJECTS).joinpath(f"{_slug(project)}.json").write_text(
        json.dumps(mapping, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return mapping


def clone_voice(project: str, character: str, audio: bytes, filename: str = "sample.webm") -> dict:
    """Instant Voice Clone from a user recording (prd.md §3.3), priority 1 for casting.

    Cloning is billed per call and the sample rarely changes, so an unchanged sample
    reuses its voice_id instead of minting a second clone of the same person.

    The caller is responsible for consent — this never defaults it to true.
    """
    if len(audio) < MIN_SAMPLE_BYTES:
        raise ValueError(f"sample is only {len(audio)} bytes; record at least 30 s of speech")
    digest = "sha256:" + hashlib.sha256(audio).hexdigest()
    mapping = voice_map(project)
    known = mapping.get(character) or {}
    if known.get("sample_hash") == digest and known.get("voice_id"):
        return known

    r = httpx.post(
        f"{EL}/voices/add",
        headers=_el_headers(),
        data={
            "name": f"{_slug(project)}_{_slug(character)}",
            "description": f"User-recorded voice for character {character}",
            "remove_background_noise": "true",
        },
        files={"files": (filename, audio, "audio/webm")},
        timeout=180,
    )
    r.raise_for_status()
    mapping[character] = {
        "voice_id": r.json()["voice_id"],
        "source": "user_recorded",
        "sample_hash": digest,
    }
    return _save_voice_map(project, mapping)[character]


def forget_voice(project: str, character: str) -> dict[str, dict]:
    """Drop back to a library match. The clone stays on ElevenLabs — deleting it there
    would break any other project that reused the same voice_id."""
    mapping = voice_map(project)
    mapping.pop(character, None)
    return _save_voice_map(project, mapping)


def cast(characters: list[dict], project: str = "") -> dict[str, str]:
    """One voice per character, locked for the whole script (prd.md §3.1).

    Priority: the character's user-recorded clone, else a library match.
    """
    cloned = voice_map(project) if project else {}
    used: set[str] = set()
    assigned: dict[str, str] = {}
    for ch in characters:
        entry = cloned.get(ch.get("name") or "") or {}
        if entry.get("voice_id"):
            assigned[ch["id"]] = entry["voice_id"]
            used.add(entry["voice_id"])  # claimed before matching, so nobody else gets it

    bank = voice_bank() if len(assigned) < len(characters) else []
    for ch in characters:
        if ch["id"] in assigned:
            continue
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
    """One line -> raw PCM, cached per (model, voice, text, settings).

    The cache key IS the re-render scoping from prd.md §3.3: recording a new voice for
    one character changes only that character's key, so re-rendering re-runs TTS for
    their lines alone and everybody else is served from disk. No ElevenLabs spend for
    lines that did not change.

    eleven_v3 is alpha and occasionally returns a truncated or failed generation, so a
    line retries rather than silently landing a gap in the timeline (prd.md §9).
    """
    key = hashlib.sha256(
        json.dumps([EL_MODEL, voice_id, text, settings], sort_keys=True).encode()
    ).hexdigest()[:16]
    path = _dir(CACHE) / f"tts_{key}.pcm"
    if path.exists():
        return path.read_bytes()

    for attempt in range(TTS_RETRIES + 1):
        try:
            r = httpx.post(
                f"{EL}/text-to-speech/{voice_id}",
                headers=_el_headers(),
                params={"output_format": FMT},
                json={"text": text, "model_id": EL_MODEL, "voice_settings": settings},
                timeout=180,
            )
            r.raise_for_status()
            if len(r.content) < SR // 10:  # under ~50 ms back is a failed generation, not a line
                raise ValueError(f"{len(r.content)} bytes returned for {len(text)} chars")
            break
        except Exception as exc:
            status = getattr(getattr(exc, "response", None), "status_code", 0)
            if attempt == TTS_RETRIES or 400 <= status < 500:  # a bad key/voice won't fix itself
                raise
            print(f"[stage4] line failed ({exc}); retry {attempt + 1}/{TTS_RETRIES}")
            time.sleep(1 + attempt)

    try:
        path.write_bytes(r.content)
    except OSError as exc:
        print(f"[stage4] could not cache line ({exc}); continuing")
    return r.content


def sound_effect(prompt: str, seconds: float, loop: bool = False) -> bytes:
    """Text-to-Sound-Effects, cached by prompt+duration+loop (generation is billed per call).

    A generation caps at 30s, so ambience longer than that is produced as a seamless
    loop (`loop=true`) and tiled by _fit().
    """
    seconds = round(max(0.5, min(SFX_MAX_S, seconds)), 1)
    key = hashlib.sha256(f"{prompt}|{seconds}|{loop}".encode()).hexdigest()[:16]
    path = _dir(CACHE) / f"sfx_{key}.pcm"
    if path.exists():
        return path.read_bytes()
    r = httpx.post(
        f"{EL}/sound-generation",
        headers=_el_headers(),
        params={"output_format": FMT},
        json={
            "text": prompt,
            "model_id": SFX_MODEL,
            "loop": loop,
            "duration_seconds": seconds,
            "prompt_influence": SFX_PROMPT_INFLUENCE,
        },
        timeout=300,
    )
    r.raise_for_status()
    try:
        path.write_bytes(r.content)
    except OSError as exc:
        print(f"[stage6] could not cache sfx ({exc}); continuing")
    return r.content


def background_bed(prompt: str, length_ms: int) -> bytes:
    """Fallback for scripts with no sound design: one bed for the whole runtime."""
    return sound_effect(prompt, length_ms / 1000, loop=True)


# --------------------------------------------------------------------------
# stage 7 — mix (pure stdlib)
# --------------------------------------------------------------------------


def gap_ms(turn: dict) -> int:
    """Pause after a line: its pace, plus room for a beat the script asks for."""
    ms = PAUSE_MS.get(str(turn.get("pace") or ""), 250)
    subtext = str(turn.get("subtext") or "").lower()
    if any(w in subtext for w in ("pause", "hesitat", "sigh", "gulp")):
        ms += 250
    if turn.get("text", "").rstrip().endswith(("...", "…", "—", "-")):
        ms += 200
    return ms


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
    peak = audioop.max(pcm, 2) or 1
    return audioop.mul(pcm, 2, min(max_gain, target / peak))


def gated_rms(pcm: bytes, gate: float = LOUDNESS_GATE) -> int:
    """Loudness of the audible part only.

    A plain RMS is dragged down by the lead-in and tail silence every TTS clip carries,
    so a short line padded with silence measures quiet and gets lifted too far. Dropping
    the blocks far below the loudest is what R128's relative gate does, for the same reason.
    """
    blocks = [audioop.rms(pcm[i : i + ENV_BLOCK], 2) for i in range(0, len(pcm), ENV_BLOCK)]
    if not blocks:
        return 0
    floor = max(blocks) * gate
    kept = [b for b in blocks if b >= floor] or blocks
    return int(math.sqrt(sum(b * b for b in kept) / len(kept)))


def level_line(pcm: bytes, target: int = LINE_RMS, ceiling: int = LINE_TP) -> bytes:
    """Level ONE rendered line to the reference loudness, before it joins the timeline.

    This is the fix for line-to-line jumps, and it only works here: once the lines are
    concatenated, a single gain on the finished track can no longer tell them apart.
    """
    # ponytail: gated RMS stands in for LUFS and peak for true-peak — swap in pyloudnorm
    # + a real limiter if you ever need to hit a broadcast spec rather than sound even.
    rms = gated_rms(pcm) or 1
    peak = audioop.max(pcm, 2) or 1
    return audioop.mul(pcm, 2, min(LINE_MAX_GAIN, target / rms, ceiling / peak))


def lowpass(pcm: bytes, hz: int) -> bytes:
    """One-pole 6 dB/oct roll-off — stdlib only, and gentle enough to read as air."""
    # ponytail: array('h') assumes native little-endian, like the rest of the s16le path
    samples = array.array("h")
    samples.frombytes(pcm[: len(pcm) & ~1])
    a, y = 1 - math.exp(-2 * math.pi * hz / SR), 0.0
    for i, x in enumerate(samples):
        y += a * (x - y)
        samples[i] = int(y)
    return samples.tobytes()


def distant(pcm: bytes, db: float = DISTANCE_DB, hz: int = DISTANCE_LOWPASS_HZ) -> bytes:
    """Deliberate 'heard from far away': roll off the highs, then attenuate.

    Applied only where Stage C asked for it. Everything else stays at the reference
    level — which is the whole point: distance has to be a decision, not a side effect
    of one generation coming back quieter than the last.
    """
    return audioop.mul(lowpass(pcm, hz), 2, 10 ** (db / 20))


def level_bed(pcm: bytes, target: int = BED_RMS, gap: float = DUCK_GAP) -> bytes:
    """Level a bed by RMS so its *perceived* loudness is predictable.

    Peak normalising ambience is wrong: a single transient (a brake screech, a
    thunderclap) pins the peak and leaves the bed inaudible. Generated beds often
    arrive already peaking at full scale, so the clip guard is measured against the
    loudest the bed can get *after* ducking — otherwise it blocks the lift entirely.

    `gap` is the loudest gain this layer will later be ducked at, and must match the
    one it is actually played at: events run at EVENT_DUCK_GAP (1.0), so sizing them
    against ambience's 0.45 lets the lift clip inside audioop.mul — and a clipped SFX
    is spectrally denser than the one that was cued, so it masks speech harder.
    """
    rms = gated_rms(pcm) or 1  # SFX generations often arrive padded with silence, too
    peak = audioop.max(pcm, 2) or 1
    return audioop.mul(pcm, 2, min(BED_MAX_GAIN, target / rms, BED_CEILING / (peak * gap), 32_000 / peak))


def _mix_into(track: bytearray, pcm: bytes, offset: int) -> None:
    """Layer pcm into track at a byte offset, clipped to the track's bounds."""
    offset = max(0, offset) & ~1
    pcm = pcm[: len(track) - offset]
    if pcm:
        track[offset : offset + len(pcm)] = audioop.add(bytes(track[offset : offset + len(pcm)]), pcm, 2)


def snap_to_gap(offset: int, envelope: list[bool], reach_s: float = EVENT_SNAP_S) -> int:
    """Nudge a foreground event to the nearest silence gap, if one is close enough.

    A landslide or an impact masks speech far more than ambience does, so it is better
    heard in a gap than ducked into inaudibility under the line it belongs to.
    """
    if not envelope:
        return offset
    here = offset // ENV_BLOCK
    if not envelope[min(here, len(envelope) - 1)]:
        return offset  # already lands in silence
    need = max(1, int(EVENT_SNAP_MIN_GAP_S * 1000 / ENV_BLOCK_MS))
    reach = int(reach_s * 1000 / ENV_BLOCK_MS)
    for step in range(1, reach + 1):
        for i in (here - step, here + step):  # prefer earlier on a tie: cues lead their line
            if 0 <= i <= len(envelope) - need and not any(envelope[i : i + need]):
                return i * ENV_BLOCK
    return offset


def _far(cue: dict, pcm: bytes) -> bytes:
    """Distance treatment, only where the cue asked for it."""
    return distant(pcm) if cue.get("perceived_distance") == "far" else pcm


def build_background(
    cues: list[dict], anchors: dict[str, int], total: int, envelope: list[bool] | None = None
) -> tuple[bytes, bytes]:
    """Stage E — ambience beds crossfaded at their boundaries, plus discrete event SFX.

    `anchors` maps line_id -> byte offset of that line's rendered audio, so every cue
    lands against the real timeline rather than an estimate. The two layers come back
    separately because they are ducked by different amounts (see EVENT_DUCK_UNDER).
    """
    track, events = bytearray(total), bytearray(total)
    at = lambda cue: anchors.get(str(cue.get("anchor_line_id")), 0)  # noqa: E731
    xf = int(SR * CROSSFADE_S) * 2

    ambience = sorted((c for c in cues if c.get("type") == "ambience"), key=at)
    for i, cue in enumerate(ambience):
        start = at(cue) if i else 0  # the first bed opens the piece
        end = at(ambience[i + 1]) if i + 1 < len(ambience) else total
        span = min(total - start, end - start + xf)  # overlap the next bed for the crossfade
        if span <= 0:
            continue
        try:
            bed = sound_effect(cue["prompt"], span / 2 / SR, loop=True)
        except Exception as exc:
            print(f"[stageE] ambience {cue['prompt'][:40]!r} failed ({exc}); skipping")
            continue
        body = bytearray(_far(cue, level_bed(_fit(bed, span))))
        if i:
            _ramp(body, xf, True, 16)  # fade in over the previous bed's tail
        if i + 1 < len(ambience):
            _ramp(body, xf, False, 16)
        _mix_into(track, bytes(body), start)

    for cue in (c for c in cues if c.get("type") == "event"):
        try:
            clip = sound_effect(cue["prompt"], float(cue.get("duration_seconds") or 3))
        except Exception as exc:
            print(f"[stageE] event {cue['prompt'][:40]!r} failed ({exc}); skipping")
            continue
        anchored = at(cue)
        placed = snap_to_gap(anchored, envelope) if envelope else anchored
        cue["snapped_by"] = round((placed - anchored) / 2 / SR, 2)
        _mix_into(events, edge_fade(_far(cue, level_bed(clip, EVENT_RMS, EVENT_DUCK_GAP)), 20), placed)

    return bytes(track), bytes(events)


def duck_bed(segments: list[tuple[bytes, bool]], bed: bytes) -> bytes:
    """Level a raw bed, tile it to the speech length, then sidechain-duck it."""
    speech = b"".join(pcm for pcm, _ in segments)
    if not bed or not speech:
        return b""
    # Level the generated bed FIRST: ambience comes back at wildly different
    # levels, and ducking a quiet bed by a fixed gain makes it inaudible. The detector
    # runs on the normalised speech, so a quiet render can't slip under the gate and
    # leave the bed sitting undicked on top of it.
    return duck_track(level_bed(_fit(bed, len(speech))), speech_envelope(normalize(speech)))


def speech_envelope(speech: bytes, gate: int = SPEECH_GATE, lookahead_ms: int = DUCK_LOOKAHEAD_MS) -> list[bool]:
    """Speech-activity envelope from the rendered dialogue: one flag per 20 ms block.

    Measured off the audio rather than off line boundaries, so pauses *inside* a line —
    and the silence ElevenLabs leaves at a clip's head and tail — let the bed breathe.

    Each block also claims the next `lookahead_ms` of speech: the duck needs a whole
    attack to reach depth, so without it every line's first syllable plays against a
    bed that is still on its way down. Only the leading edge moves; gaps still open
    the moment speech stops, which is what the release is for.
    """
    raw = [audioop.rms(speech[i : i + ENV_BLOCK], 2) > gate for i in range(0, len(speech), ENV_BLOCK)]
    ahead = max(1, round(lookahead_ms / ENV_BLOCK_MS))
    return [any(raw[i : i + ahead + 1]) for i in range(len(raw))]


def duck_track(
    track: bytes,
    envelope: list[bool],
    under: float = DUCK_UNDER,
    gap: float = DUCK_GAP,
) -> bytes:
    """Sidechain-duck a full-length background track against a speech-activity envelope.

    Equivalent to ffmpeg's `sidechaincompress` keyed off the dialogue track: the gain
    follows the detector, rate-limited by attack/release so it can't pump or thump.
    Returned as its own stem so it can be exported and re-mixed downstream.
    """
    if not track or not envelope:
        return b""
    span = gap - under
    down = span * ENV_BLOCK_MS / DUCK_ATTACK_MS  # max gain change per block
    up = span * ENV_BLOCK_MS / DUCK_RELEASE_MS
    out, gain = [], under if envelope[0] else gap
    for i in range(0, len(track), ENV_BLOCK):
        target = under if envelope[min(i // ENV_BLOCK, len(envelope) - 1)] else gap
        gain = min(target, gain + up) if target > gain else max(target, gain - down)
        out.append(audioop.mul(track[i : i + ENV_BLOCK], 2, gain))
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


def _label(scene: dict) -> dict:
    """Fill in line_id/speaker on every turn. Idempotent — analyze() and render both run it."""
    names = {c["id"]: c.get("name", c["id"]) for c in scene.get("characters", [])}
    for t in scene.get("turns", []):
        t.setdefault("line_id", str(t.get("turn_id", 0)))
        t["speaker"] = names.get(t.get("character_id"), "Narrator")
    return scene


def voice_sources(scene: dict, project: str) -> dict[str, str]:
    cloned = voice_map(project) if project else {}
    return {c["id"]: cloned.get(c.get("name") or "", {}).get("source", "library_match")
            for c in scene.get("characters", [])}


def analyze(script: str, project: str = "") -> dict:
    """Stage 1+2 only: title/summary/mood/background and the cast, with no TTS spend.

    Split out so voices can be recorded against a settled cast list. The scene comes
    back to the caller and is handed straight to render_script(), because re-extracting
    is a fresh LLM call that can rename or merge characters — and any recording made in
    between is keyed to the character NAME the user saw.
    """
    scene = _label(extract(script))
    return {
        "scene": scene,
        "voices": cast(scene.get("characters", []), project),
        "voice_sources": voice_sources(scene, project),
        "project": project,
    }


def render_script(
    script: str,
    music: bool = True,
    job: str | None = None,
    project: str = "",
    scene: dict | None = None,
) -> dict:
    job = job or hashlib.sha256(f"{script}{time.time()}".encode()).hexdigest()[:12]
    scene = _label(scene) if scene and scene.get("turns") else _label(extract(script))

    # [A]+[C] one call resolves the playback order and designs the background track
    design: dict = {"order": [], "cues": []}
    if music and OPENAI_KEY:
        try:
            design = plan_sound(scene)
            scene["turns"] = apply_order(scene["turns"], design.get("order") or [])
        except Exception as exc:
            print(f"[stageC] sound design unavailable ({exc}); falling back to a single bed")
            design = {"order": [], "cues": []}

    # [B] voice track
    # resolved here, not at analyze time: a voice recorded in between must be picked up
    voices = cast(scene.get("characters", []), project)
    sources = voice_sources(scene, project)
    far_lines = set(design.get("distant_line_ids") or [])
    segments: list[tuple[bytes, bool]] = []
    cues: list[dict] = []
    for turn in scene["turns"]:
        text, settings = prosody(turn)
        # levelled per line, before it joins the timeline — see level_line()
        pcm = edge_fade(level_line(tts(text, voices.get(turn.get("character_id", ""), DEFAULT_VOICE), settings)))
        far = turn["line_id"] in far_lines
        if far:
            pcm = distant(pcm)
        segments.append((pcm, True))
        segments.append((silence(gap_ms(turn)), False))
        cues.append(
            {
                "turn_id": turn.get("turn_id", len(cues) + 1),
                "line_id": turn["line_id"],
                "scene_id": turn.get("scene_id", 1),
                "speaker": turn["speaker"],
                "text": turn["text"],
                "language": turn.get("language") or scene.get("language", ""),
                "emotion": turn.get("emotion", "neutral"),
                "distance": "far" if far else "near",
                "start": 0.0,
                "end": 0.0,
            }
        )

    spans = timeline(segments)
    for cue, (start, end) in zip(cues, spans):
        cue["start"], cue["end"] = start, end

    # [D] anchor each sound cue to the real rendered timeline
    anchors = {c["line_id"]: int(c["start"] * SR) * 2 for c in cues}
    total = sum(len(p) for p, _ in segments)

    # [D] speech-activity envelope, measured off the rendered dialogue itself.
    # The lines are already at the reference level, so the track only needs a peak guard:
    # re-normalising it would peg the whole speech-to-bed ratio to the loudest single line.
    speech = normalize(b"".join(pcm for pcm, _ in segments), LINE_TP, max_gain=1.0)
    envelope = speech_envelope(speech)

    # [E] background track
    ambience_raw, events_raw, sound_cues = b"", b"", []
    if music and total:
        try:
            if design.get("cues"):
                sound_cues = design["cues"]
                ambience_raw, events_raw = build_background(sound_cues, anchors, total, envelope)
            else:
                ambience = scene.get("background") or scene.get("scene_mood") or "quiet room tone"
                prompt = f"{ambience}. Continuous ambient background loop, steady and unobtrusive, no speech."
                sound_cues = [{"type": "ambience", "prompt": prompt, "anchor_line_id": cues[0]["line_id"]}]
                ambience_raw = level_bed(_fit(background_bed(prompt, int(total / 2 / SR * 1000)), total))
        except Exception as exc:
            print(f"[stageE] background unavailable ({exc}); rendering speech only")

    # [F] mix — both layers sidechained off the same envelope, events ducking deeper
    background = duck_track(ambience_raw, envelope) if ambience_raw else b""
    if events_raw:
        ducked_events = duck_track(events_raw, envelope, EVENT_DUCK_UNDER, EVENT_DUCK_GAP)
        background = audioop.add(background, ducked_events, 2) if background else ducked_events
        peak = audioop.max(background, 2)  # audioop.add clips; scale instead of distorting
        if peak > 29_000:
            background = audioop.mul(background, 2, 29_000 / peak)
    mixed = speech
    if background:
        mixed = audioop.add(speech, background, 2)
        peak = audioop.max(mixed, 2)
        if peak > 31_000:
            mixed = audioop.mul(mixed, 2, 31_000 / peak)

    duration = write_wav(OUT / f"{job}.wav", mixed)
    write_wav(OUT / f"{job}_dialogue.wav", speech)
    if background:
        write_wav(OUT / f"{job}_background.wav", background)

    for cue in sound_cues:  # report where each cue actually landed
        cue["at"] = round(anchors.get(str(cue.get("anchor_line_id")), 0) / 2 / SR, 2)

    (OUT / f"{job}.srt").write_text(build_srt(cues), encoding="utf-8")
    beats = build_cue_sheet(cues)
    (OUT / f"{job}.json").write_text(
        json.dumps(
            {"scene": scene, "voices": voices, "voice_sources": sources,
             "sound_cues": sound_cues, "captions": cues, "cue_sheet": beats},
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    return {
        "job": job,
        "project": project,
        "duration": round(duration, 2),
        "audio_url": f"/out/{job}.wav",
        "dialogue_url": f"/out/{job}_dialogue.wav",
        "background_url": f"/out/{job}_background.wav" if background else None,
        "srt_url": f"/out/{job}.srt",
        "data_url": f"/out/{job}.json",
        "has_background": bool(background),
        "sound_cues": sound_cues,
        "scene": scene,
        "voices": voices,
        "voice_sources": sources,
        "captions": cues,
        "cue_sheet": beats,
    }

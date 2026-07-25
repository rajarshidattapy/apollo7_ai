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
OUT.mkdir(exist_ok=True)
CACHE.mkdir(exist_ok=True)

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

DUCK_UNDER = 0.05  # bed gain under speech (~-26 dB)
DUCK_GAP = 0.40  # bed gain in gaps (~-8 dB); 18 dB duck depth, per prd.md §0.1
FADE_IN_S, FADE_OUT_S = 2.0, 3.0


# --------------------------------------------------------------------------
# stage 1 — script understanding
# --------------------------------------------------------------------------

EXTRACT_SYSTEM = """You are a script analyst preparing a screenplay for AI voice casting.
For every character infer: gender (male/female/unspecified - only if clearly implied by
name, pronouns or dialogue context), age_range (child/teen/young_adult/adult/elderly),
accent_hint (e.g. "indian english", "british english", "neutral american"),
personality_tone.

For every line infer:
- emotion: one of [neutral, happy, sad, angry, fearful, surprised, sarcastic, whispering, shouting]
- intensity: 0.0-1.0
- pace: slow | medium | fast (sad/tired -> slow, happy/urgent -> fast)
- subtext: one short phrase, only if surface emotion and true intent differ
- scene_id: integer, incremented at each scene/beat boundary

Never invent a gender or ethnicity the text doesn't support - default to "unspecified".
Output strict JSON matching:
{"scene_mood": str, "background_suggestion": str, "language": "en",
 "characters": [{"id": "char_1", "name": str, "gender": str, "age_range": str,
                 "accent_hint": str, "personality_tone": str}],
 "turns": [{"turn_id": int, "scene_id": int, "character_id": "char_1", "text": str,
            "emotion": str, "intensity": float, "pace": str, "subtext": str}]}
No prose outside JSON."""


def extract(script: str) -> dict:
    """Raw script -> Scene JSON (prd.md §2)."""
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
            "response_format": {"type": "json_object"},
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
        m = SPEAKER_RE.match(line)
        speaker, text = (m.group(1).strip(), m.group(2).strip()) if m else ("Narrator", line)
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
                    "subtext": "",
                }
            )
    return {
        "scene_mood": "neutral narration",
        "background_suggestion": "soft ambient underscore",
        "language": "en",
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
    path = CACHE / "voices.json"
    if path.exists() and time.time() - path.stat().st_mtime < max_age_days * 86400:
        return json.loads(path.read_text(encoding="utf-8"))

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
        path.write_text(json.dumps(voices), encoding="utf-8")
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
    stability, style, speed = EMOTION.get(turn.get("emotion", "neutral"), EMOTION["neutral"])
    style = round(min(1.0, style * (0.5 + float(turn.get("intensity", 0.5)))), 2)
    speed = {"slow": speed * 0.92, "fast": speed * 1.08}.get(turn.get("pace"), speed)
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


def music_bed(prompt: str, length_ms: int) -> bytes:
    """One continuous bed for the whole runtime (prd.md §6), cached by prompt+length."""
    key = hashlib.sha256(f"{prompt}|{length_ms // 5000}".encode()).hexdigest()[:16]
    path = CACHE / f"bed_{key}.pcm"
    if path.exists():
        return path.read_bytes()
    r = httpx.post(
        f"{EL}/music",
        headers=_el_headers(),
        params={"output_format": FMT},
        json={"prompt": prompt, "music_length_ms": max(10_000, min(length_ms, 300_000))},
        timeout=300,
    )
    r.raise_for_status()
    path.write_bytes(r.content)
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


def _fade(pcm: bytes, steps: int = 24) -> bytes:
    """Linear fade in/out, applied in chunks so it stays a handful of audioop calls."""
    body = bytearray(pcm)
    for seconds, fade_in in ((FADE_IN_S, True), (FADE_OUT_S, False)):
        span = min(int(SR * seconds) * 2, len(body) // 2)
        if span < steps * 2:
            continue
        chunk = (span // steps) & ~1
        for i in range(steps):
            g = (i + 1) / steps if fade_in else 1 - (i + 1) / steps
            lo = i * chunk if fade_in else len(body) - span + i * chunk
            body[lo : lo + chunk] = audioop.mul(bytes(body[lo : lo + chunk]), 2, g)
    return bytes(body)


def mix(segments: list[tuple[bytes, bool]], bed: bytes = b"") -> bytes:
    """Stitch speech and lay the ducked bed underneath (prd.md §7)."""
    speech = b"".join(pcm for pcm, _ in segments)
    if not speech:
        return b""
    if bed:
        fitted = _fit(bed, len(speech))
        ducked, pos = [], 0
        for pcm, is_speech in segments:
            n = len(pcm)
            ducked.append(audioop.mul(fitted[pos : pos + n], 2, DUCK_UNDER if is_speech else DUCK_GAP))
            pos += n
        speech = audioop.add(speech, _fade(b"".join(ducked)), 2)
    # ponytail: peak normalise to ~-1 dBFS instead of -16 LUFS; swap in pyloudnorm if loudness matters
    peak = audioop.max(speech, 2) or 1
    return audioop.mul(speech, 2, min(4.0, 29_000 / peak))


def write_wav(path: Path, pcm: bytes) -> float:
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
        pcm = tts(text, voices.get(turn.get("character_id"), DEFAULT_VOICE), settings)
        segments.append((pcm, True))
        segments.append((silence(PAUSE_MS.get(turn.get("pace"), 250)), False))
        cues.append(
            {
                "turn_id": turn.get("turn_id", len(cues) + 1),
                "scene_id": turn.get("scene_id", 1),
                "speaker": names.get(turn.get("character_id"), "Narrator"),
                "text": turn["text"],
                "start": 0.0,
                "end": 0.0,
            }
        )

    for cue, (start, end) in zip(cues, timeline(segments)):
        cue["start"], cue["end"] = start, end

    total_ms = int(sum(len(p) for p, _ in segments) / 2 / SR * 1000)
    bed = b""
    if music and total_ms:
        try:
            prompt = (
                f"{scene.get('background_suggestion') or scene.get('scene_mood', 'calm')} "
                "underscore, sparse, slow tempo, loops well, no vocals"
            )
            bed = music_bed(prompt, total_ms)
        except Exception as exc:
            print(f"[stage6] music bed unavailable ({exc}); rendering speech only")

    duration = write_wav(OUT / f"{job}.wav", mix(segments, bed))
    (OUT / f"{job}.srt").write_text(build_srt(cues), encoding="utf-8")
    beats = build_cue_sheet(cues)
    (OUT / f"{job}.json").write_text(
        json.dumps({"scene": scene, "voices": voices, "captions": cues, "cue_sheet": beats}, indent=2),
        encoding="utf-8",
    )

    return {
        "job": job,
        "duration": round(duration, 2),
        "audio_url": f"/out/{job}.wav",
        "srt_url": f"/out/{job}.srt",
        "data_url": f"/out/{job}.json",
        "has_music": bool(bed),
        "scene": scene,
        "voices": voices,
        "captions": cues,
        "cue_sheet": beats,
    }

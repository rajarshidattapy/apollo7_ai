# Script-to-Audio Pipeline — PRD

**Goal:** ingest a raw script (or an OrpheusAI-style structured screenplay JSON) → resolve voice/emotion per line → synthesize narrated/dialogue audio with a continuous ducked music bed → export timing data for caption + static-image video assembly, using ElevenLabs end-to-end.

**Non-goal (v1):** real-time/streaming generation, live voice cloning of specific people, multi-language *switching mid-scene*, full video/motion generation (v1 targets the Pocket-FM-style static-image-plus-captions format, not animated video).

## 0.1 Reference pattern (observed from a real Pocket FM short)

Analyzed a sample output (`Happy_Father_s_Day_from_Pocket_FM.mp4`, 94s, 360×640) to ground the design instead of guessing at the target format:

- **Single narrator-led delivery**, not necessarily overlapping multi-character dialogue — captions read as one continuous VO track. The pipeline should support both a pure narration mode and a multi-voice dialogue mode, not assume every script needs Text-to-Dialogue.
- **Static illustrated frame per story beat**, not generated video — visuals are a slideshow of AI-illustrated stills synced to narration, not motion.
- **Burned-in captions**, line-synced to speech, styled consistently (bottom-third, bold, outlined text).
- **Continuous music bed for the entire runtime** — loudness analysis of the sample showed the track drops below -40dB only ~1.6% of the time (just the intro/outro fades). This is a constant underscore, not per-scene discrete SFX cues that start and stop.
- **~18dB duck**, not a full mute: bed floor ~-32dB, narration peaks ~-14dB. Music stays present under speech the whole time, just recessed.
- Fade-in over ~first 2s, fade-out over the last ~3s.

**Implication for this PRD:** background audio is one continuous bed with a duck automation curve keyed to speech regions, not a library of scene-triggered ambience clips I splice in and out (Stage 6, revised below). It also means the pipeline has a real downstream consumer — caption + slideshow assembly — that needs precise per-word timing, which changes what Stage 5's output needs to carry (Stage 8, new below).

---

## 0. Why the pipeline collapses shorter than the original diagram

ElevenLabs' `eleven_v3` model already natively handles three of your six stages:

| Your stage | Who owns it |
|---|---|
| Script Understanding | Your LLM (Claude) |
| Dialogue Representation | Your schema (below) |
| Voice Assignment | Your logic + ElevenLabs `/v1/shared-voices` search |
| Prosody / Emotion Planning | Your LLM, expressed as **inline audio tags** (`[sad]`, `[whispers]`, `[laughs]`) + `voice_settings` — ElevenLabs v3 reads emotion from tags **and** from the text itself ("she said excitedly") |
| TTS multi-character | ElevenLabs **Text-to-Dialogue** endpoint — takes an array of `{voice_id, text}` turns and renders one coherent multi-voice clip natively |
| Background sound | ElevenLabs **Sound Effects** (`/v1/sound-generation`, ambience/loop) or **Music** API, mixed in by you |

So the real engineering is: (1) a good extraction prompt, (2) a voice-bank cache + matching algorithm, (3) chunking around v3's limits, (4) audio mixing. Everything else is prompt engineering + API calls.

---

## 1. Pipeline

```
Script (raw text) or Screenplay JSON (OrpheusAI-style)
   │
   ▼
[1] Script Understanding (Claude) ──► Scene JSON (characters + turns + scene mood)
   │        (skip if screenplay JSON already supplies this)
   ▼
[2] Voice Assignment ──► voice_id per character/narrator (cached voice bank + shared-voices search)
   │
   ▼
[3] Prosody/Emotion Tagging ──► each turn/line gets audio tags + voice_settings + speed
   │
   ▼
[4] Mode routing ──► single-narrator lines → per-line Text-to-Speech
   │                  multi-character exchanges → batched Text-to-Dialogue (≤3000 chars/chunk)
   ▼
[5] TTS render ──► per-line/chunk audio + word-level timestamps (Forced Alignment)
   │
   ▼
[6] Continuous background bed (Music/Sound Effects API, one bed for full runtime)
   │      + duck automation curve keyed to speech regions (not spliced per scene)
   ▼
[7] Mix & stitch (ffmpeg/pydub) ──► final audio track, fades in/out
   │
   ▼
[8] Timing export ──► caption file (SRT/VTT) + per-beat image cue sheet, for slideshow/video assembly
```

---

## 2. Stage 1 — Script Understanding (LLM)

Single Claude call (or chunked for long scripts) that extracts a structured **Scene JSON**. This is the stage that does everything you described manually: gender, implied ethnicity/accent-language, emotional tone, and pace.

### Output schema

```json
{
  "scene_mood": "tense, late-night confrontation",
  "background_suggestion": "quiet room tone, distant rain",
  "language": "en",
  "characters": [
    {
      "id": "char_1",
      "name": "Meera",
      "gender": "female",
      "age_range": "young_adult",
      "accent_hint": "indian english",
      "personality_tone": "warm but guarded"
    }
  ],
  "turns": [
    {
      "turn_id": 1,
      "character_id": "char_1",
      "text": "Where were you? I called you four times.",
      "emotion": "worried",
      "intensity": 0.7,
      "pace": "fast",
      "subtext": "afraid something happened, not actually angry"
    }
  ]
}
```

### Extraction prompt (system prompt sketch)

```
You are a script analyst preparing a screenplay for AI voice casting.
For every character, infer: gender (male/female/neutral — only if
clearly implied by name, pronouns, or dialogue context; do not guess
from stereotypes if ambiguous), approximate age range, and accent/
language register implied by names, setting or word choice (e.g.
Indian English, British English, neutral American).

For every line of dialogue, infer:
- emotion: one of [neutral, happy, sad, angry, fearful, surprised,
  disgusted, sarcastic, whispering, shouting]
- intensity: 0.0-1.0
- pace: slow | medium | fast (sad/tired → slow, happy/urgent → fast)
- subtext: one short phrase, if the surface emotion and true intent differ

Never invent a gender or ethnicity the text doesn't support — default
to "unspecified" and let voice assignment pick a neutral voice.
Output strict JSON matching the schema. No prose outside JSON.
```

Key design choice: **ask for `intensity` and `subtext` separately from `emotion`**. Intensity drives `voice_settings.style` (exaggeration), subtext is what lets you later write a tag like `[sad, trying to sound calm]` instead of a flat `[sad]` — this is where v3's expressiveness actually shows.

---

## 3. Stage 2 — Voice Assignment

### 3.1 Voice bank (cache, don't call the API live per character)

Pre-fetch and cache a curated pool from `GET /v1/shared-voices` (filterable by `gender`, `age`, `accent`, `language`, `category`) once, store locally (JSON or a small SQLite table), refresh weekly:

```python
GET https://api.elevenlabs.io/v1/shared-voices
  ?gender=female&age=young&accent=indian&language=en&page_size=50
```

Store: `voice_id`, `name`, `gender`, `age`, `accent`, `preview_url`, `use_case`.

### 3.2 Matching algorithm

```
for each character in scene.characters:
    candidates = voice_bank.filter(
        gender == character.gender OR character.gender == "unspecified",
        accent ~= character.accent_hint (fuzzy match, fallback to language),
        age ~= character.age_range
    )
    if candidates empty: relax accent filter → relax age filter → fallback default pool
    voice_id = pick_least_recently_used(candidates)  # avoid same voice for 2 characters in one scene
    cache character.id -> voice_id for this session (consistency across turns)
```

Important: **lock the voice_id per character for the whole script**, resolved once — don't re-search per turn.

### 3.3 No good match?

Fall back to ElevenLabs **Voice Design** (generate a voice from a text description like *"warm young Indian woman, conversational"*) rather than forcing a mismatched library voice. Worth a v1.1 addition, not blocking v1.

---

## 4. Stage 3 — Prosody / Emotion → v3 controls

Two levers, used together:

**A. Inline audio tags** (interpreted by the model, character-agnostic):
`[sad]`, `[whispers]`, `[laughs]`, `[sighs]`, `[hesitates]`, `[shouting]`, `[interrupting]`

**B. `voice_settings` per turn** (numeric, more reliable for pace/energy):

| emotion | stability | style | speed |
|---|---|---|---|
| happy / excited | 0.35 | 0.6 | 1.05–1.15 |
| sad / tired | 0.6 | 0.25 | 0.8–0.9 |
| angry | 0.3 | 0.7 | 1.0–1.1 |
| fearful | 0.4 | 0.5 | 1.1 |
| neutral | 0.5 | 0.3 | 1.0 |

This table is a starting point — tune by ear, it's not physics. `speed` is the direct lever for "sad = slower, happy = faster" that you described; don't rely on tags alone for pace, they're inconsistent at pace-only.

Turn text gets rewritten as:

```
[sad, quietly] "Where were you... I called you four times."
```

with `voice_settings = {stability: 0.6, style: 0.25}` and `speed = 0.85` passed alongside.

---

## 5. Stage 4–5 — Mode routing, batching + render

The reference sample was single-narrator, not overlapping dialogue — don't force every script through Text-to-Dialogue. Route per scene:

- **Narration mode** (one voice carrying the piece, e.g. Pocket-FM-style shorts): render each line with the standard **Text-to-Speech** endpoint (`/v1/text-to-speech/{voice_id}`), not Text-to-Dialogue. Simpler, no 3000-char multi-speaker cap concerns, and this is the more common case for this format.
- **Dialogue mode** (two+ characters actually exchanging lines): batch into **Text-to-Dialogue**, chunked by scene/beat boundary (never mid-turn) to stay under the 3000-char cap — preserving context across chunks isn't automatic, so keep chunks at natural scene breaks to avoid prosody discontinuity.

```python
# Narration mode — one call per line
POST https://api.elevenlabs.io/v1/text-to-speech/{voice_id}
{ "text": "[warm, reflective] This train was discontinued twenty years ago.",
  "voice_settings": {...} }

# Dialogue mode — batched multi-speaker
POST https://api.elevenlabs.io/v1/text-to-dialogue
{
  "inputs": [
    {"voice_id": "char_1_voice", "text": "[worried, fast] Where were you?"},
    {"voice_id": "char_2_voice", "text": "[guilty, slow] I... lost track of time."}
  ]
}
```

**Get word-level timestamps for every rendered line.** If the input schema already carries `estimated_duration_seconds` (per the OrpheusAI-style schema), use it as a sanity check, but the timing that actually matters for captions comes from ElevenLabs' **Forced Alignment** endpoint (`/v1/forced-alignment`) run against the rendered audio + its source text — this is what makes Stage 8's caption export possible, and it's why narration mode's simpler per-line audio is actually easier to align than a multi-speaker dialogue blob.

Output: one rendered audio buffer per line/chunk, in order, each with a word-level timing map.

---

## 6. Stage 6 — Background audio (revised: one continuous bed, not spliced clips)

The reference sample runs **one music bed for the entire runtime**, not scene-triggered ambience clips stitched in and out — matches how these shorts are actually produced. Build it that way:

1. Generate **one bed for the whole script's runtime** via ElevenLabs **Music API**, prompted from the overall `scene_mood`/tone (e.g. *"warm nostalgic piano and strings underscore, slow tempo, sparse, loops well"*) — not per-scene. Music API supports up to several minutes per generation, so a single 90–120s bed is one call.
2. Use **Sound Effects** (`/v1/sound-generation`) only for genuinely discrete moments a scene calls for (a door slam, a phone ring) layered *on top of* the continuous bed — these are the exception, not the default, per what the reference sample shows.
3. Cache and reuse beds across scripts with similar mood tags rather than regenerating per script — it's billed per-generation.

## 7. Stage 7 — Mix & stitch (revised: duck curve, not per-turn splicing)

`pydub` or raw `ffmpeg`:
1. Concatenate rendered lines in order, insert silence gaps pulled from `pause_before_ms`/`pause_after_ms` if the input schema supplies them, otherwise 150–400ms scaled by `pace`.
2. Lay the **single continuous bed** under the *entire* stitched speech track (not per-scene). Duck it to roughly **-18dB under speech regions**, back up to around **-8 to -6dB** in silence gaps — matches the ~18dB duck depth measured in the reference sample. Use the word-level timestamps from Stage 5 to know exactly when speech is/isn't active, rather than a flat "duck the whole time" approach.
3. Fade the bed in over the first ~2s and out over the last ~2–3s, echoing the reference sample.
4. Normalize final loudness (e.g. `-16 LUFS` for spoken content).
5. Export.

---

## 8. Stage 8 — Timing export for caption + slideshow assembly (new)

The reference sample pairs the audio with burned-in, line-synced captions over a slideshow of static illustrations — this pipeline should hand off everything the video-assembly step needs, even if that step lives outside this PRD's scope:

1. **Caption file**: SRT/VTT built from Stage 5's word-level timestamps, one cue per line (or per clause, if lines run long) — matches the reference sample's short, punchy on-screen caption chunks rather than dumping a full sentence at once.
2. **Image cue sheet**: a `{beat_id, start_time, end_time}` list mapping each `scene_id`/beat to the timestamp range it covers, so a downstream slideshow assembler knows when to cut to the next illustration. If the input is the OrpheusAI-style schema, this is close to free — `scene_id` boundaries already exist; just resolve them against final rendered timestamps instead of the pre-render `estimated_duration_seconds`.
3. Both artifacts key off the **final mixed audio's actual timeline**, not the pre-render estimates — estimates drift once real TTS pacing is applied, so caption sync must be a post-render step, not a pre-render prediction.

---

## 9. Open questions / risks

- **Gender/ethnicity inference from names is a soft signal** — good for obvious cases (Meera → likely female Indian-accented), ambiguous for many real scripts. Worth exposing the inferred `characters[]` array to the user for a quick manual override before rendering, rather than fully auto-committing — cheap UX win, avoids miscasting.
- **v3 is still "alpha"** per ElevenLabs' own docs — expect some variance in tag adherence; build a retry/re-render path for a turn that renders oddly rather than assuming determinism.
- **Narration vs. dialogue mode selection** — needs a clear rule (e.g. scene has 1 speaking `character_id` → narration mode; 2+ → dialogue mode) rather than a judgment call per script, so behavior is predictable.
- **Cost**: TTS/Text-to-Dialogue + Forced Alignment + Sound Effects + Music are all separate billable calls — worth a per-script cost estimator before render if this becomes a real product surface, not just a hackathon demo.
- **Video/slideshow assembly itself is out of scope here** — Stage 8 only exports what that step needs (captions + cue sheet). Worth confirming whether that's a separate pipeline you're already building (sounds like it maps to OrpheusAI's Visual Agent) or something this project should also own.

## 10. Suggested v1 build order (thin slice first)

1. Hardcode a script → Stage 1 JSON (skip LLM, verify schema) → Stage 5 render in narration mode with 1 fixed voice_id → Stage 7 mix with a flat-gain bed (skip ducking). Confirm the ElevenLabs plumbing works end-to-end with zero "intelligence."
2. Wire in Stage 1 LLM extraction.
3. Wire in Stage 2 voice bank + matching.
4. Wire in Stage 3 emotion→settings table.
5. Add dialogue mode (Text-to-Dialogue) once narration mode is solid.
6. Add real ducking (Forced Alignment timestamps → duck curve) — this is what makes it sound like the reference sample instead of a flat voice-over-music mashup.
7. Add Stage 8 caption/cue export last — it's the handoff point, not load-bearing for "does the audio work."
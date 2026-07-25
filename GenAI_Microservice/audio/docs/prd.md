# Script-to-Audio Pipeline — PRD

**Goal:** ingest a structured screenplay JSON → render narrated/dialogue TTS in the correct character voices (library-matched or user-cloned) → generate a continuous, mood-driven background bed with discrete event SFX → mix without one covering the other, at consistent loudness → export caption + timing data for downstream slideshow/video assembly.

**Non-goal (v1):** local/offline TTS inference (ElevenLabs API only), real-time streaming generation, animated video generation (targets a static-image-plus-captions format, not motion), multi-language switching mid-scene.

---

## 0. Reference grounding

Design choices below are grounded against a real sample (`Happy_Father_s_Day_from_Pocket_FM.mp4`, 94s, 360×640), not assumption:

- Single narrator-led delivery is common — captions read as one continuous VO, not necessarily overlapping dialogue.
- Static illustrated frame per story beat, not generated video.
- Burned-in, line-synced captions.
- **One continuous music bed for the entire runtime** (loudness analysis: <2% of track ever drops below -40dB — only intro/outro fades), not spliced per-scene ambience clips.
- **~18dB duck** under narration (bed floor ~-32dB, speech peaks ~-14dB) — present but recessed, never fully muted.
- Fade-in ~2s at start, fade-out ~2–3s at end.

---

## 1. Input: screenplay JSON

Input is a structured screenplay object (produced upstream, e.g. by an OrpheusAI-style Scriptwriting agent), not raw prose. Key point: **script understanding and emotion tagging are already solved upstream** — this pipeline is a consumer/renderer, not an extractor. Relevant fields already present per line:

```json
{
  "character_name": "Rahul",
  "text": "Which stage?",
  "emotional_state": "sorrowful",
  "cognitive_beat": "gulps",
  "tone_cue": "flatly",
  "formatted_line": "[sorrowful] [gulps] [flatly] Which stage?"
}
```

Plus scene-level context (`location`, `narrative_purpose`, `dopamine_intensity`, `emotional_arc`) and a `character_profiles` array (dominant emotions, speaking style, suggested tone cues) used for voice matching.

**Known upstream gap:** `dialogue[]` and `narration[]` are separate arrays per scene with no shared ordering field, so correct interleaving isn't always recoverable from array position alone (e.g. a narration beat that clearly belongs mid-dialogue). Until upstream adds a single cross-array `order` field, this pipeline runs a cheap per-scene LLM ordering-resolution pass (short scenes, ~10 lines, trivial cost).

---

## 2. Architecture

```
Screenplay JSON
   │
   ▼
[A] Line Order Resolver ──► ordered line list per scene (dialogue + narration interleaved)
   │
   ├─────────────────────────────────────────────────┐
   ▼                                                   ▼
[B] Voice Track Renderer                       [C] Sound Design Extractor (LLM)
    - resolve voice_id per character                reads location + narrative_purpose +
      (see Stage 3: user-cloned voice                dopamine_intensity + narration text
      first, else library match)                     → cue list: {type: ambience|event,
    - formatted_line → TTS text as-is                   prompt, anchor_line_id, anchor_position,
      (tags already embedded upstream)                  perceived_distance (optional)}
    - silence gaps from cognitive_beat/punctuation
    - render per-line (narration mode: single
      voice, standard TTS) or batched
      (dialogue mode: Text-to-Dialogue, when
      2+ characters actually exchange lines
      in a scene)
    - per-line loudness normalization
      (loudnorm, target -16 LUFS)
    - forced-alignment → word-level timestamps
    - concatenate ──► dialogue.wav
    - export line_timeline: {line_id: {start_ms, end_ms}}
        │                                                   │
        └────────────────────► [D] Cue Timestamp Resolver ◄─┘
                                    resolves each cue's anchor_line_id
                                    against line_timeline → absolute ms
                                    │
                                    ▼
                        [E] Background Track Renderer
                            - one continuous music bed per script/scene-group,
                              mood pulled from emotional_arc + dopamine_intensity
                              (Music API)
                            - per-asset loudness normalization
                              (ambience target ≈ -28 to -30 LUFS,
                               events target ≈ -20 LUFS or peak-normalized)
                            - crossfade beds at scene boundaries (~1-2s)
                            - discrete event SFX (Sound Effects API) layered
                              in at resolved timestamps
                            - collision check: event cues landing inside an
                              active-speech window get nudged or extra-ducked
                            ──► background.wav (same duration as dialogue.wav)
                                    │
                                    ▼
                        [F] Mixer (ffmpeg sidechaincompress)
                            - background ducked against a real speech-activity
                              envelope (from line_timeline), not a flat/scene-
                              level gain — ~-18dB active speech, ~-6dB silence,
                              80-150ms attack/release ramp
                            - explicit "distance" lines get controlled
                              attenuation + low-pass, as a tagged exception,
                              never as accidental inconsistency
                            - final loudness normalization pass
                            ──► final_mix.wav
                                    │
                                    ▼
                        [G] Timing Export
                            - caption file (SRT/VTT) from word-level timestamps
                            - image cue sheet: {beat_id, start_time, end_time}
                              for downstream slideshow/video assembly
                            - keyed off final rendered timeline, not pre-render
                              estimated_duration_seconds
```

**Ordering dependency:** Track B must render (and get forced-aligned) before Track D/E can place event cues — SFX timing anchors to *actual* rendered timestamps, not estimates.

---

## 3. Voice Assignment

### 3.1 Priority order (per character, resolved once, locked for the whole script)

```
for each character in screenplay.character_profiles:
    if user_recorded_sample(character.name) exists:
        voice_id = clone_or_reuse(character.name, sample)   # IVC, priority 1
    else:
        voice_id = match_from_shared_voices_library(          # priority 2 fallback
            gender, age, accent inferred from character_profiles
        )
    cache character.name -> voice_id for this project
```

### 3.2 Library fallback

Pre-fetch and cache a curated pool from `GET /v1/shared-voices` (filterable by `gender`, `age`, `accent`, `language`, `category`), refreshed weekly. Matching relaxes filters progressively (accent → age → default pool) rather than failing on an exact-match miss.

### 3.3 User voice recording → IVC cloning (UI feature)

**UI:** a mic icon on each cast card. Click opens a record/playback modal:
- `MediaRecorder` captures audio in-browser (webm).
- Client-side gates before upload: minimum duration (~15–20s floor, recommend 30–60s of natural speech), basic silence/clipping sanity check.
- Explicit consent checkbox ("I have the right to use this voice") gates the record button — not a silently-defaulted flag.
- On confirm: blob uploads to backend; on success, that character's card flips from attribute tags (gender/age/accent) to a "🎙 custom voice" indicator, and `voice_source` updates.

**Backend:**

```python
POST /api/voices/clone
  form: character_name, consent=true, audio file
  → POST https://api.elevenlabs.io/v1/voices/add
      multipart: name=f"{project_id}_{character_name}",
                 files=[audio],
                 remove_background_noise=true,
                 description="User-recorded voice for character {name}"
  → { voice_id }
  → persist to character_voice_map[project_id][character_name] = {voice_id, source: "user_recorded"}
```

**Data model:**

```json
{
  "project_id": "the_last_train",
  "character_voice_map": {
    "Meera": {"voice_id": "abc123", "source": "user_recorded", "sample_hash": "sha256:..."},
    "Arjun": {"voice_id": "def456", "source": "library_match"},
    "Narrator": {"voice_id": "ghi789", "source": "library_match"}
  }
}
```

Re-clone only if the sample changes (compare `sample_hash`) — cloning is a one-time call per sample, not repeated per render.

**Re-render scoping:** recording a new voice for one character should invalidate only that character's cached lines, not the whole project. Line-level cache keyed by `(line_id, voice_id, formatted_line_hash)`; re-run TTS only for lines whose key changed, then re-run the (cheap) mix/duck stage. Avoids full-project re-renders and unnecessary ElevenLabs spend on every voice-swap iteration.

**Quality note:** IVC leans on prior model knowledge from a short sample — works well broadly, weaker on very distinctive voices/accents outside training distribution. Surface a "quality: fast (IVC) vs. best (Professional Voice Cloning)" toggle rather than silently committing to one path, since PVC needs more training audio and a higher plan tier.

---

## 4. Emotion / Prosody

Already resolved upstream into `formatted_line` (inline tags like `[sorrowful] [gulps] [flatly]`) and per-line `emotional_state`/`cognitive_beat`/`tone_cue`. This pipeline maps that directly to:

| lever | source |
|---|---|
| inline audio tags | `formatted_line` as-is |
| `voice_settings.stability` / `.style` | derived from `emotional_state` + `dopamine_intensity` via a lookup table (tune by ear per voice — different voices respond differently to the same settings) |
| `speed` | derived from `cognitive_beat`/pacing cues (e.g. `pauses`, `hesitates` → slower) |
| silence gaps | `cognitive_beat` (e.g. `pauses` → longer gap) + punctuation (ellipses) |

Model choice: `eleven_v3` for expressiveness/tags (alpha — expect variance, build a retry path); `eleven_multilingual_v2` if stability matters more than expressiveness for a given project.

---

## 5. Mode routing: narration vs. dialogue

Per scene: 1 speaking character → **narration mode** (standard TTS, per line). 2+ characters actually exchanging lines → **dialogue mode** (batched **Text-to-Dialogue**, chunked at ≤3000 chars per the `eleven_v3` cap, chunked on scene/beat boundaries only — never mid-turn). Rule should be deterministic per scene, not a judgment call at render time.

---

## 6. Background audio

- **One continuous bed per script** (or per scene-group with crossfades at boundaries), generated via ElevenLabs **Music API**, prompted from `emotional_arc` + `dopamine_intensity` — not per-scene isolated clips.
- **Discrete event SFX** (Sound Effects API) are the exception layered on top, anchored to specific narration beats describing physical action (e.g. impact, footsteps, a door). Both ambience and event cues are extracted by a single LLM pass over the full screenplay JSON (Stage C) — the schema already supplies `location`, `narrative_purpose`, `dopamine_intensity`, and narration text describing action, so this is close to a direct mapping, not open-ended interpretation.
- Cache/reuse beds across projects with similar mood tags — billed per generation.

---

## 7. Loudness & Ducking (bug fixes baked into the design)

**Problem 1 — bed masking speech:** fixed by driving ducking off a real **speech-activity envelope** (from forced-alignment timestamps) via `ffmpeg sidechaincompress`, not a flat scene-level gain:

```bash
ffmpeg -i background.wav -i dialogue.wav -filter_complex \
"[1:a]asplit=2[sc][mix_dlg]; \
 [0:a][sc]sidechaincompress=threshold=0.05:ratio=8:attack=50:release=300:makeup=1[ducked_bg]; \
 [ducked_bg][mix_dlg]amix=inputs=2:duration=first:weights=1 1[out]" \
-map "[out]" final_mix.wav
```

Event SFX get an extra collision check against the speech-activity envelope: if a foreground event (impact, shout) lands inside active speech, nudge its timestamp to the nearest silence gap, or apply stronger targeted ducking than the standard ambience duck.

**Problem 2 — inconsistent volume across lines/assets:** two-pass `loudnorm` on **every individual asset before mixing** (per line for dialogue, per bed for ambience, per event for SFX), not a single pass on the final mix:

```bash
ffmpeg -i line_007.wav -af loudnorm=I=-16:TP=-1.5:LRA=7:print_format=json -f null -   # measure
ffmpeg -i line_007.wav -af loudnorm=I=-16:TP=-1.5:LRA=7:measured_I=...:linear=true final_line_007.wav   # apply
```

Targets: dialogue ≈ -16 LUFS integrated / -1.5 dBTP, ambience ≈ -28 to -30 LUFS, events ≈ -20 LUFS or peak-normalized.

**"Distance" exception, made deliberate:** a tagged, opt-in override, never an accidental byproduct of inconsistent normalization:

```json
{"anchor_line_id": "n9", "perceived_distance": "far", "distance_db": -8, "lowpass_hz": 2500}
```

Applied only to explicitly flagged lines/cues (via `ffmpeg -af "volume=-8dB,lowpass=f=2500"`) after normalization — every other line stays at the normalized reference level.

---

## 8. Timing export (caption + slideshow handoff)

- **Captions**: SRT/VTT built from word-level forced-alignment timestamps, one cue per line or clause.
- **Image cue sheet**: `{beat_id, start_time, end_time}` per scene/beat, resolved against final rendered timestamps (not pre-render `estimated_duration_seconds`, which drift once real TTS pacing applies).
- Downstream video/slideshow assembly is out of scope for this pipeline — this stage only exports what that step needs.

---

## 9. Open questions / risks

- Upstream screenplay schema needs a cross-array line-ordering field (`order`) — currently patched with an LLM resolution pass; worth pushing upstream as the real fix.
- `eleven_v3` alpha variance — build per-line retry/re-render rather than assuming determinism.
- Per-script cost estimator worth adding once this is more than a demo: TTS/Text-to-Dialogue + Forced Alignment + Sound Effects + Music + IVC cloning are all separately billed.
- Consent flow for voice cloning is a hard requirement, not a nice-to-have — needs explicit UI, not a default-true flag.
- Whether slideshow/video assembly becomes part of this project or stays a separate consumer of Stage 8's output.

---

## 10. Suggested build order (thin slice first)

1. Ordered lines (Stage A, hardcoded/simple) → narration-mode render (Stage B, 1 fixed library voice_id) → flat-gain mix (skip ducking). Confirm ElevenLabs plumbing end-to-end.
2. Wire in library voice matching (Stage 3.2).
3. Wire in per-line loudness normalization (Stage 7, problem 2 fix) — do this early, it's foundational, not a polish step.
4. Add dialogue mode (Text-to-Dialogue) for multi-character scenes.
5. Add background bed (Stage E) at flat gain first, then real sidechain ducking (Stage 7, problem 1 fix) — this is what makes it sound produced instead of a voice-over-music mashup.
6. Add event SFX + collision handling.
7. Add IVC voice recording UI + cloning endpoint + line-level re-render caching.
8. Add Stage 8 caption/cue export last — it's the handoff point, not load-bearing for "does the audio work."
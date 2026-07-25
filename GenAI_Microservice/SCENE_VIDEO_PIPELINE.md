# Scene-first video pipeline

This pipeline turns screenplay scenes into repeatable visual state before it asks
a video model to create motion.

The supplied screenplay already has narrative purpose, location, dialogue,
emotion, and narration. Those fields explain **what the story means**, but a
video model also needs to know **what is visibly true at every cut**.

## Context to add

| Context | Required content | Why it matters |
|---|---|---|
| Project style bible | medium/realism, aspect ratio, resolution, palette, lighting rules, camera grammar, global negatives | Prevents each shot from choosing a new film |
| Character bible | stable ID, canonical appearance, immutable features, wardrobe, prohibited changes, voice, reference images | Names such as `MAYA` are not identity controls |
| Location bible | stable ID, geometry, fixed landmarks, lighting sources, reference image | Prevents background and spatial layout drift |
| Shot intent | one story beat and one primary action | Short video models lose adherence when a shot contains several events |
| Blocking | screen position, body orientation, gaze, pose, expression, props for every character | Makes multi-character staging reproducible |
| Camera | shot size, angle, lens, height, movement, focus, composition | "Cinematic" alone is under-specified |
| Timed beats | start/end seconds, visible action, exact speaker/text, performance, sound cue | Connects the final audio timeline to motion |
| Continuity state | explicit incoming and outgoing character/location/prop/weather/light/screen-direction state | Allows deterministic checks between shots |
| Scene transition | continuous, time cut, location cut, or montage | Prevents valid time/location changes from being misreported as continuity errors |
| Keyframes | start frame and optional reachable end frame | Gives the video model visual anchors instead of asking text to carry identity |
| Audio plan | final file, actual duration, exact dialogue cues, ambience/music intent, replace/mix policy | A rendered line rarely has the duration estimated from text |
| Failure constraints | no extra people, identity/wardrobe/prop changes, unwanted cuts, on-screen text | Makes retries targeted and measurable |

For recurring characters, use the existing character service's normalized angle
grid as one compact reference asset. For a two-character shot, use one canonical
asset per character and reserve the remaining reference slot for the location or
critical prop.

## Important Gemini model boundary

The code treats model capabilities as a routing decision:

- `gemini_omni` is the default for a short coherent shot. It supports a first
  frame plus multiple reference images and conversational edits. Its current API
  does **not** support uploaded audio references or true first-to-last-frame
  interpolation.
- `veo` is selected when a last frame is present. Veo 3.1 supports first/last
  frames and separately supports up to three asset references. The API does not
  allow reference images in the same request as an input image/last frame, so
  identity and wardrobe must first be baked into the keyframes.
- Neither route should pretend that an audio file was used as a generation
  condition. The compiler converts audio into timed visual beats, then applies the
  final file using `ffmpeg` after video generation. `replace` is safest for exact
  dialogue; `mix` keeps generated ambience quietly under the supplied track.

This is intentional. Silently dropping an end frame or audio input produces a
pipeline that looks correct in JSON but is not controllable in practice.

## Pipeline

```text
screenplay scene
    │
    ├── final TTS/dialogue render ──► actual cue timings
    │
    ▼
director planner prompt + JSON schema
    │
    ▼
SceneSpec: simple shots + timed beats + continuity_in/out
    │
    ├── compile-time ID/timing/continuity validation
    │
    ▼
start keyframe + optional reachable end keyframe
    │                (character/location reference anchors)
    ├── keyframe QA: identity, wardrobe, props, face count, composition
    ▼
Gemini Omni Flash or Veo 3.1 video generation
    │
    ├── video QA: identity drift, boundary frames, action/timing, unwanted cuts
    ▼
replace/mix final audio ──► accepted shot
    │
    └── accepted continuity_out becomes the next shot's continuity_in
```

Generate the audio before final shot planning. The existing audio pipeline returns
`captions` and `cue_sheet`; pass these as `audio_cues` to
`POST /api/video/scenes/planning-prompt`.

## Prompt strategy

The planner is a separate LLM step. It does not write a decorative image prompt;
it returns a typed `SceneSpec`. The compiler then deterministically builds two
prompts:

### Keyframe prompt

```text
Create one production keyframe for {scene_id}/{shot_id}.
Depict the exact first frame before the primary action begins.

Style: {locked project style and color script}
Location: {canonical location and fixed landmarks}
Identity: {stable character IDs, canonical appearance, immutable traits}
Blocking: {wardrobe, screen position, orientation, gaze, pose, props, condition}
Camera: {shot size, angle, lens, height, composition, focus}
Lighting: {locked sources and direction}

Clean video keyframe; no text, border, extra people, alternate wardrobe, or
collage. Preserve identity-defining details.
```

The end-keyframe variant describes the exact final state. Only use it if the
camera and subjects can physically reach that composition in one continuous
shot. A hard cut is a new shot with a new start frame, not an interpolation.

### Video prompt

```text
Generate exactly one {duration}-second continuous cinematic shot.
Single unbroken scene. Single continuous shot. No scene cuts.

Story function: {one beat}
Style/location/identity lock: {canonical facts}
State at frame 0: {continuity_in}

[0.0-2.0s] {one visible action}
[2.0-4.6s] {speaker_id} says exactly: "{dialogue}"
               Performance: {expression, gaze, gesture, delivery}
[4.6-6.0s] {settling action and reaction}

Camera: {one camera movement, shot size, angle, lens, focus}
Audio intent: {ambience/SFX; no invented dialogue}
Final state: {continuity_out}
Preserve identity, wardrobe, props, layout, light, and screen direction.
```

The implementation adds explicit image-role tags for Gemini Omni Flash and emits
the correct separate request shapes for Veo image interpolation versus Veo
reference-image generation.

## API and CLI

Run the microservice from `GenAI_Microservice`:

```bash
python -m pip install -r requirements.txt
python run.py
```

Build the planner prompt:

```bash
curl -X POST http://localhost:8001/api/video/scenes/planning-prompt \
  -H 'Content-Type: application/json' \
  --data @examples/midnight_melody_planning_request.json
```

Or call Gemini and receive the typed shot plan directly:

```bash
curl -X POST http://localhost:8001/api/video/scenes/plan \
  -H 'Content-Type: application/json' \
  --data @examples/midnight_melody_planning_request.json
```

Validate a completed `SceneSpec` and compile provider requests:

```bash
curl -X POST http://localhost:8001/api/video/scenes/compile \
  -H 'Content-Type: application/json' \
  --data @examples/midnight_melody_compile_request.json
```

For an episode, send the shared `project` plus ordered `scenes` to
`POST /api/video/scenes/compile-sequence`. It applies the same state diff across
scene boundaries marked `continuity_from_previous: "continuous"` and skips
intentional time/location/montage cuts.

The same flow is available without running FastAPI:

```bash
python -m app.video_cli planning-prompt \
  examples/midnight_melody_planning_request.json \
  --output out/planning_prompt.json

GEMINI_API_KEY=... python -m app.video_cli plan-scene \
  examples/midnight_melody_planning_request.json \
  --output out/planned_scene.json

python -m app.video_cli compile \
  examples/midnight_melody_compile_request.json \
  --output out/compiled_scene.json

GEMINI_API_KEY=... python -m app.video_cli generate-keyframe \
  out/compiled_scene.json \
  --shot-id scene-001-shot-001 \
  --frame start \
  --output out/scene-001-shot-001-start.png

# Put the generated frame path into the compile request and compile once more.
GEMINI_API_KEY=... python -m app.video_cli generate-shot \
  out/compiled_scene.json \
  --shot-id scene-001-shot-001 \
  --output out/scene-001-shot-001-raw.mp4

python -m app.video_cli mux-audio \
  --video out/scene-001-shot-001-raw.mp4 \
  --audio /absolute/path/to/final-dialogue.wav \
  --strategy replace \
  --output out/scene-001-shot-001-final.mp4
```

Use absolute media paths in real compile requests. Example `/assets/...` paths
are placeholders.

## Quality gates and retry policy

Do not regenerate everything after one failure.

1. Reject a keyframe if character count, identity, wardrobe, held props, screen
   position, or fixed location landmarks are wrong.
2. Reject a video if it introduces a cut, swaps identities, violates incoming or
   outgoing state, misses a timed action, or changes a locked item.
3. Retry by changing only the failed constraint. Keep accepted keyframes, seed,
   camera, and immutable prompt sections fixed.
4. For dialogue, measure lip-sync after the final audio is applied. If exact
   mouth synchronization is a hard requirement, route the accepted visual clip
   through a dedicated audio-driven/lip-sync stage; prompting alone is not a
   frame-accurate lip-sync guarantee.
5. Save the accepted final frame, state snapshot, prompts, model version, seed,
   references, and evaluator results as the shot manifest.

Suggested automatic checks are face/subject embedding similarity across sampled
frames, unwanted OCR text, person/object count, first/last-frame similarity,
shot-boundary detection, audio duration, lip-sync score, and a multimodal
adherence review against the typed shot spec.

## Research basis

The architecture uses results that recur across recent work rather than relying
on one longer prompt:

- [Narrative Graph Prompting (ICCVW 2025)](https://openaccess.thecvf.com/content/ICCV2025W/AISTORY/html/Shin_Generating_Visually_Consistent_Images_for_Storytelling_via_Narrative_Graph_Prompting_ICCVW_2025_paper.html)
  motivates canonical attributes and stable identifiers in a central graph.
- [DreamShot (CVPR 2026)](https://openaccess.thecvf.com/content/CVPR2026/html/Huang_DreamShot_Personalized_Storyboard_Synthesis_with_Video_Diffusion_Prior_CVPR_2026_paper.html)
  supports multi-reference role conditioning and previous-frame story
  continuation at the storyboard layer.
- [Gloria (CVPR 2026)](https://openaccess.thecvf.com/content/CVPR2026/html/Yang_Gloria_Consistent_Character_Video_Generation_via_Content_Anchors_CVPR_2026_paper.html)
  represents a character with compact content anchors rather than prose alone.
- [OneStory (CVPR 2026)](https://openaccess.thecvf.com/content/CVPR2026/html/An_OneStory_Coherent_Multi-Shot_Video_Generation_with_Adaptive_Memory_CVPR_2026_paper.html)
  frames multi-shot generation as shot-by-shot continuation with compact memory.
- [MuSS (2026)](https://arxiv.org/abs/2604.23789) reports a progressive
  captioning strategy that establishes accurate local shots before global
  narrative coherence.
- [AudioAvatar (CVPR 2026)](https://openaccess.thecvf.com/content/CVPR2026/html/Lee_AudioAvatar_Personalized_Audio-driven_Whole-body_Talking_Avatars_CVPR_2026_paper.html)
  and [OmniAvatar (2025)](https://arxiv.org/abs/2506.18866) reinforce that precise
  speech motion is best handled by direct audio-conditioned models, especially
  when whole-body gesture and identity both matter.

Current provider behavior is based on Google's
[Gemini video overview](https://ai.google.dev/gemini-api/docs/video),
[Gemini Omni Flash guide](https://ai.google.dev/gemini-api/docs/omni), and
[Veo 3.1 guide](https://ai.google.dev/gemini-api/docs/veo).

Screenplay JSON
   │
   ▼
[A] Line Order Resolver ──► ordered line list per scene (dialogue + narration interleaved)
   │
   ├──────────────────────────────────────────────┐
   ▼                                                ▼
[B] Voice Track Renderer                    [C] Sound Design Extractor (LLM)
    - resolve voice_id per line                  reads location + narrative_purpose +
      (narrator voice for narration,              dopamine_intensity + narration text
       character voice for dialogue,              → cue list: {type: ambience|event,
       via character_profiles)                      prompt, anchor_line_id, anchor_position}
    - formatted_line → TTS text as-is                 (e.g. "ground gave way" → falling/
      (tags already embedded, no rework)              impact SFX anchored to n9's start)
    - gaps from cognitive_beat/punctuation
    - render per-line via standard TTS
      (sequential turn-taking, not overlapping
      dialogue — no [interrupting] tags here,
      so Text-to-Dialogue isn't needed)
    - forced-alignment → word-level timestamps
    - concatenate ──► dialogue.wav
    - export global line_timeline:
      {line_id: {start_ms, end_ms}}
        │                                                │
        └──────────────► [D] Cue Timestamp Resolver ◄────┘
                              resolves each cue's anchor_line_id
                              against line_timeline → absolute ms
                              │
                              ▼
                    [E] Background Track Renderer
                        - one music bed per scene, mood/intensity
                          pulled from emotional_arc + dopamine_intensity
                          (Music API — e.g. calm airport ambience →
                          tense strings at the news → percussive
                          climax at the fall)
                        - crossfade beds at scene boundaries (~1-2s)
                        - discrete event SFX (Sound Effects API)
                          layered in at their resolved timestamps:
                          plane/terminal ambience, car engine,
                          rain/forest ambience, landslide rumble,
                          mud squelch + falling/crash impact, shout
                        - render at dialogue.wav's total duration
                        ──► background.wav
                              │
                              ▼
                    [F] Mixer (ffmpeg/pydub)
                        - duck background.wav under active-speech
                          regions from line_timeline (~-18dB, per
                          earlier reference-sample analysis)
                        - normalize loudness
                        ──► final_mix.wav


Why the order matters: Track A has to render (and get forced-aligned) before Track B's event cues can be placed — the falling/crash SFX needs the actual timestamp of narration n9's rendered audio, not an estimate. So it's not two parallel tracks built independently and merged; B is timed against A's real output.

Sound cue extraction (Stage C) — concrete example from this script:

{
  "cues": [
    {"type": "ambience", "scene_seq": 1, "prompt": "airport terminal ambience, distant flight announcements, crowd murmur", "anchor_line_id": "n1", "anchor_position": "start", "loop": true},
    {"type": "ambience", "scene_seq": 2, "prompt": "SUV cabin road hum, light traffic", "anchor_line_id": "5", "anchor_position": "start", "loop": true},
    {"type": "ambience", "scene_seq": 4, "prompt": "forest at night, heavy rain, wind through trees", "anchor_line_id": "n7", "anchor_position": "start", "loop": true},
    {"type": "event", "scene_seq": 3, "prompt": "sudden downpour intensifying, distant landslide rumble", "anchor_line_id": "10", "anchor_position": "start", "duration": 4},
    {"type": "event", "scene_seq": 5, "prompt": "boot sinking in mud, body sliding through wet brush, impact against tree trunk", "anchor_line_id": "n10", "anchor_position": "start", "duration": 5},
    {"type": "event", "scene_seq": 5, "prompt": "sudden silence after impact, only rain remains", "anchor_line_id": "n11", "anchor_position": "start", "duration": 3}
  ]
}

This extraction is a single LLM call over the full screenplay JSON — the schema already gives it almost everything it needs (location, narrative_purpose, dopamine_intensity, narration text describing physical action), so the prompt is mostly "read this and propose ambience beds + event SFX with anchors," not open-ended scene interpretation.

Three output files, as you described: dialogue.wav (all TTS), background.wav (all music+SFX, same duration, independently listenable/reusable), final_mix.wav (ducked combination). Keeping A and B as separate deliverables, not just the mix, is worth doing regardless — lets you re-duck or swap the music bed later without re-rendering any TTS.


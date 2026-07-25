# audio — script → narrated audio + captions

Takes a screenplay (structured JSON or plain prose), renders every line in a cast voice,
lays a ducked background bed under it, and exports the mix with caption timings.
Design notes live in [`docs/prd.md`](docs/prd.md).

## Setup

```bash
cd GenAI_Microservice
pip install -r requirements.txt
```

Create `audio/.env`:

```ini
ELEVEN_LABS_API_KEY=sk_...       # required — TTS, sound effects, voice cloning
OPENAI_API_KEY=sk-...            # optional — script understanding + sound design
OPENAI_MODEL=gpt-4o-mini         # optional
ELEVEN_MODEL=eleven_multilingual_v2   # optional; eleven_v3 for inline emotion tags
```

Without `OPENAI_API_KEY` the pipeline still runs: it falls back to a `Name: line` parser
and a single background bed. Without `ELEVEN_LABS_API_KEY` nothing renders.

## Run

```bash
cd audio
python -m uvicorn api:app --port 8002 --reload
```

Open <http://localhost:8002>. Then:

1. **Generate** — script → title, summary, mood, background, and the cast. No audio is
   billed at this step.
2. **Record** (optional) — 🎙 on a cast card clones that character's voice from a
   recording. Leave it and they keep the library voice matched to their inferred
   gender/age/accent. Needs `localhost` or https — browsers won't grant a mic otherwise.
3. **Render** — audio + captions + SRT + image cue sheet, written to `out/`.

Editing the script clears the cast and disables Render — generate again, so a recording
can't end up attached to a character the new script no longer has.

## API

| | |
|---|---|
| `GET /api/audio/health` | which keys and models are live |
| `POST /api/audio/analyze` | `{script, project_id}` → scene + cast, no TTS |
| `POST /api/audio/render` | `{script, project_id, scene?, music?}` → audio, captions, cue sheet |
| `POST /api/voices/clone` | multipart: `project_id, character_name, consent, audio` |
| `GET /api/voices/{project_id}` | this project's character → voice map |
| `DELETE /api/voices/{project_id}/{character_name}` | drop the clone, back to a library voice |

`project_id` scopes recorded voices. Pass the `scene` from `/analyze` back to `/render`
so the cast you recorded against is the cast that gets rendered.

## Directories

| | |
|---|---|
| `out/` | rendered `.wav` / `.srt` / `.json` per job — disposable |
| `cache/` | voice bank, generated SFX, and per-line TTS — disposable, but deleting it re-bills |
| `projects/` | cloned-voice maps. **Not** disposable: losing one means re-cloning every character |

All three are created on demand and git-ignored.

## Tests

```bash
cd audio
python test_pipeline.py     # offline: mixing, ducking, loudness, casting, caching
```

No network, no keys, no framework — asserts only. `ok` means it passed.

## Notes

- Pure stdlib audio (`wave` + `audioop`), no ffmpeg or pydub. `audioop` is gone in
  Python 3.13 — this needs **3.11/3.12** until it's swapped for numpy.
- TTS is cached per `(model, voice, text, settings)`, so re-rendering after recording one
  voice only re-renders that character's lines.
- Voice cloning wants 1–2 minutes of clean speech in one room, one mic. 15 s is the floor.

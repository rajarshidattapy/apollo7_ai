# OrpheusAI — *Apollo7*

**A cinematic operating system.** An AI Director runs a crew of specialist agents through your story, so every scene is reasoned about, reviewed, scored, and *earned* before it makes the cut.

Not an AI video generator. Not a generative dashboard. A supervised production house where you sit in the Director's chair, approve creative locks, and ship a finished master.

> Repo/codename: **OrpheusAI** · Product/UI brand: **Apollo7**

![Apollo7 landing](public/landing.png)

---

## Table of contents

- [What it does](#what-it-does)
- [Screens](#screens)
- [Architecture](#architecture)
- [Repository layout](#repository-layout)
- [The production pipeline](#the-production-pipeline)
- [Agents](#agents)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [API surface](#api-surface)
- [Testing](#testing)
- [Deployment](#deployment)
- [Documentation index](#documentation-index)
- [Security notes](#security-notes)

---

## What it does

You bring a story — typed, pasted, uploaded (`.txt` / `.pdf` / `.docx`), or narrated. Orpheus turns it into a finished 30–60 second cinematic short with picture, dialogue, music, captions, and an immutable approval trail.

| | |
|---|---|
| **Input** | Story text, script, or source document + a Director brief (format, genre, tone, pacing, duration, visual/music style, languages) |
| **Output** | H.264/AAC master at 1920×1080, 24 fps, trimmed to the exact approved runtime, plus per-scene assets, SRT captions, cue sheet, and a delivery manifest |
| **Formats** | Movie · Trailer · Reel · Podcast |
| **Control** | Six human gates (brief → script → cast & world → voices → keyframes → final cut), or **autopilot** using the same gates and content hashes |

Every approval is recorded with the exact artifact ID and its SHA-256 hash. Approved objects are never overwritten — revisions are appended as immutable candidates with a parent pointer.

---

## Screens

### Open a production

Set the Director's brief before the story enters the arena — title, language, genre, format, target duration, tone, pacing, narration style, visual style, music style.

![Project creation](public/ui1.png)

### Workflow canvas — watch the crew work

The **production genome**: an interactive node graph of every stage and agent. The Director Lens panel shows live reasoning, confidence, the delegated agent, and the expected outcome — never raw model output.

![Workflow canvas](public/pipeline.png)

### Character lock

Identity is a first-class object. Each character gets a normalized reference sheet and an eight-angle identity grid from the character service, checksum-bound, before any video job can reference them.

![Character lock](public/character.png)

### Scene review and final cut

Per-scene film strip with approval state and score, script beat, audio stem, Director panel with confidence and delegation, and the AI Critic jury.

![Scene review](public/display.png)

### Neural critic (TRIBE)

An optional RunPod-hosted TRIBE v2 service predicts fMRI-like cortical response from a generated video, ranks the weakest 10-second windows, and returns generator-ready revision instructions.

![TRIBE brain-response analysis](public/image.png)

> TRIBE predicts an *average subject's* cortical response. It does not verify character identity or dialogue correctness. Its absolute score is marked `experimental_default`; use the weakest-window ranking and direction of change, and keep the visual/identity critic alongside it.

---

## Architecture

```text
                        ┌──────────────────────────────┐
                        │  Frontend — Next.js 15 :3000 │
                        │  marketing · studio · slides │
                        └───────────────┬──────────────┘
                                        │ REST /v1/*  (Clerk session JWT)
                                        ▼
                        ┌──────────────────────────────┐
                        │  Backend — FastAPI     :8000 │
                        │  ────────────────────────────│
                        │  projects · screenplay       │
                        │  characters · scenes         │
                        │  cinematic gates · reviews   │
                        │  agents · orchestration      │
                        │  Postgres/Lakebase + Redis   │
                        └───┬───────────┬───────────┬──┘
                            │           │           │
        ┌───────────────────┘           │           └──────────────────┐
        ▼                               ▼                              ▼
┌────────────────┐            ┌──────────────────┐          ┌──────────────────┐
│ Character svc  │            │  Video service   │          │  Audio service   │
│ :8003          │            │  :8004           │          │  ElevenLabs      │
│ normalize +    │            │  plan · keyframes│          │  dialogue, music │
│ 8-angle grid   │            │  Sora 2 Pro /Veo │          │  SRT, cue sheet  │
│ GPT Image 2    │            │  critic · assemble│         │                  │
└────────────────┘            └────────┬─────────┘          └──────────────────┘
                                       │
                                       ▼
                              ┌──────────────────┐
                              │  TRIBE critic    │
                              │  RunPod GPU      │
                              │  engagement proxy│
                              └──────────────────┘

Databricks: Apps + serverless Lakeflow Jobs + Unity Catalog Volumes + Delta
```

**The Backend owns** project data, workflow state, creative agents, approval lineage, and the contract with every media service.
**The Backend does not own** model hosting. Provider keys live inside the service that calls the provider — never in the backend, never in the browser.

Communication is asynchronous throughout: create → poll/webhook → reconcile. `POST /v1/cinematic/projects/{id}/sync` is an idempotent lifecycle tick, and an ARQ worker keeps advancing eligible work when the browser is closed.

---

## Repository layout

```text
OrpheusAI/
├── Frontend/                     Next.js 15 · React 19 · Tailwind · Clerk · React Flow
│   ├── src/app/(marketing)/      Arena landing
│   ├── src/app/(studio)/         dashboard · projects · production · characters
│   │                             library · exports · settings
│   ├── src/app/slides/           judges deck
│   ├── src/lib/api.ts            typed backend client (attaches Clerk token)
│   └── docs/                     prd.md · DESIGN.md · graphic-style-guide.md
│
├── Backend/                      FastAPI orchestrator (:8000)
│   ├── app/api/v1/               HTTP routes
│   ├── app/agents/               story · script · scene · director · cinematic director
│   ├── app/orchestration/        state machine, transitions, revision router
│   ├── app/services/             domain services
│   ├── app/domain/               domain models (production, continuity, bible…)
│   ├── app/integrations/         character / media / video / LLM clients
│   ├── app/workers/              ARQ background tasks
│   ├── alembic/                  migrations (001 → 006)
│   ├── postman/                  collections + local environment
│   └── scripts/                  curl smoke tests + sample stories
│
├── GenAI_Microservice/
│   ├── character/                Databricks App — normalize + 8-angle identity grid
│   ├── video/                    Databricks App — plan, keyframes, generate, critic, assemble
│   ├── audio/                    ElevenLabs dialogue + music + SRT + cue sheet
│   ├── tribe/                    RunPod TRIBE v2 neural engagement critic
│   └── app/                      legacy monolith (scene API, being retired)
│
├── docs/CINEMATIC_SHORTS.md      the end-to-end production spec
└── public/                       screenshots used by this README
```

---

## The production pipeline

Each stage produces a programmatic artifact and, where marked, waits on a human lock.

| Stage | Programmatic output | Human lock |
|---|---|---|
| **Idea** | Normalized story + production profile | — |
| **Development** | Logline, story spine, objective, obstacle, emotional change | Brief |
| **Screenplay** | 4–8 timed filmable beats, exact dialogue, visible-entity lists, continuity facts | Script |
| **World** | Portrait + front/back sheet per character, multi-angle identity grid per cast member, 3/4 plate per location, three-view sheet per recurring object, one visual bible | Cast & world |
| **Performance** | Voice profile, narration/music mix, captions, rights state | Voices |
| **Direction** | Typed shot specs, action timing, lenses, blocking, prompt rules | Storyboard |
| **Generation** | Provider start/end keyframes, exact asset versions, motion + critic scores | Generated keyframes |
| **Edit** | Footage conformed to exact runtime at 24 fps / 1920×1080, mixed audio, timeline + delivery manifest | Final cut |
| **Delivery** | Immutable approval lineage + downloadable MP4 | — |

### Operating modes

- **Review creative locks** (`supervised`) — pauses at all six gates.
- **Make the full film** (`autopilot`) — identical approval records and content hashes, auto-approved the moment each gate is *complete*. It is not permission to approve incomplete work: it stops on missing assets, failed checks, exhausted retries, budget limits, or provider errors, and surfaces **Retry failed work**.

### Media modes

| Mode | Behaviour |
|---|---|
| `CINEMATIC_MEDIA_MODE=local` | Renders an honest slate master (H.264/AAC), marked `not_for_publication`. For end-to-end workflow testing — never presented as generated footage. |
| `CINEMATIC_MEDIA_MODE=services` | The publication path: GPT Image identity/world plates → character normalization → ElevenLabs performance → provider compile → keyframe gate → per-scene generation + critique → conform, mix, deliver. |

Deterministic creative drafts exist **only** in local development. Staging and production fail rather than silently substituting mock creative work.

### Critic pass thresholds

A generated scene passes only with no critical issue and all of:

- identity and anchor ≥ **0.85**
- continuity and dialogue ≥ **0.80**
- action and camera ≥ **0.75**
- overall ≥ **0.80**

Transport retries don't consume the one automatic creative retry. After two creative failures the scene enters `needs_attention` with its approved image snapshot untouched.

---

## Agents

| Agent | Responsibility |
|---|---|
| **Story Architect** | Normalizes the source into logline, spine, objective, obstacle, emotional change |
| **Script Analyzer** | Extracts tags, entities, and structure from an uploaded script |
| **Screenplay Agent** | Writes timed, filmable beats with exact dialogue and continuity facts |
| **Scene Planner** | Partitions runtime into scenes and shots with legal provider durations |
| **Video Gen Prompt Agent** | Compiles typed shot specs into provider prompts with identity/wardrobe/location/negative rules |
| **Director Agent** | Reviews output, scores confidence, delegates, recalibrates |
| **Cinematic Director** | Multimodal review over generated keyframes and footage; drives revision routing |

All director inference is schema-constrained structured output. The UI never renders raw LLM text — always Director framing: reasoning, confidence, task, delegated agent, expected outcome.

---

## Quick start

Runs the local, deterministic path — no provider spend.

### Prerequisites

- Python 3.11+, Node 20+
- Docker (for local Postgres + Redis), or a Databricks Lakebase endpoint
- `ffmpeg` / `ffprobe` on PATH

### 1. Backend

```bash
cd Backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # fill DATABASE_URL, OPENAI_API_KEY, CLERK_*

docker compose up -d               # Postgres :5432 + Redis :6379
alembic upgrade head
python run.py                      # → http://localhost:8000/docs
```

### 2. Durable worker (second terminal)

```bash
cd Backend
arq app.workers.story_tasks.WorkerSettings
```

### 3. Frontend

```bash
cd Frontend
npm install
cp .env.example .env.local         # NEXT_PUBLIC_API_URL + Clerk publishable key
npm run dev                        # → http://localhost:3000
```

Open **http://localhost:3000/production**.

### Health

| URL | What |
|---|---|
| `http://localhost:8000/` | Service info |
| `http://localhost:8000/health` | `healthy` (DB reachable) or `degraded` (app up, DB down) |
| `http://localhost:8000/docs` | Interactive OpenAPI |

Every response carries an `X-Request-Id`.

### Optional local microservices

```bash
# Character service :8003
cd GenAI_Microservice/character
python -m venv .venv && .venv/bin/pip install -e ".[test]"
.venv/bin/uvicorn orpheus_character.api:app --env-file .env --reload --port 8003

# Video service :8004 (contract mode — fake providers, no spend)
cd GenAI_Microservice/video
APP_ENV=local VIDEO_VOLUME_PATH=.local-video-volume \
  .venv/bin/uvicorn orpheus_video.api:app --reload --port 8004

# Audio service (ElevenLabs)
cd GenAI_Microservice/audio
uv pip install -e . && set -a && source .env && set +a && orpheus-audio
```

---

## Configuration

### Backend (`Backend/.env`)

**Required**

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | Postgres — Lakebase or local (`postgresql+asyncpg://…`) |
| `OPENAI_API_KEY` | Story / screenplay / director agents |
| `CLERK_SECRET_KEY` | Clerk secret (`sk_…`) for protected routes |
| `CLERK_JWT_KEY` | PEM public key — networkless JWT verification |
| `CLERK_AUTHORIZED_PARTIES` | Allowed frontend origins (validates JWT `azp`) |
| `CORS_ORIGINS` | Defaults include `http://localhost:3000` |

**Media services**

| Variable | Purpose |
|---|---|
| `MEDIA_SERVICE_BASE_URL` / `_TOKEN` | Video service |
| `CHARACTER_SERVICE_BASE_URL` / `_TOKEN` | Character normalization |
| `AUDIO_SERVICE_BASE_URL` / `_TOKEN` | ElevenLabs audio service |
| `MEDIA_WEBHOOK_SECRET` | HMAC for `POST /v1/webhooks/media` |
| `CINEMATIC_WORKER_PROXY_TOKEN` | Internal worker secret |

**Cinematic**

| Variable | Purpose |
|---|---|
| `CINEMATIC_MEDIA_MODE` | `local` \| `services` |
| `CINEMATIC_VIDEO_PROVIDER` | `sora_2_pro` \| `veo_3_1` |
| `CINEMATIC_ORCHESTRATOR_POLL_SECONDS` / `_MAX_SECONDS` | Tuned to provider latency; a timeout never cancels provider work |
| `REDIS_URL` | Durable orchestration (falls back to API-driven sync) |
| `OBJECT_STORAGE_*` | Empty endpoint → local `./storage` |

### Video service

`VIDEO_GENERATION_PROVIDER` (`sora` \| `gemini`), `OPENAI_VIDEO_MODEL=sora-2-pro`, `OPENAI_VIDEO_SIZE=1920x1080`, `OPENAI_VIDEO_USE_INPUT_REFERENCE=false`.

Server-owned model defaults — recorded by the workflow, never selectable from the browser: `gpt-5.6`, `gpt-image-2`, `gpt-4o-transcribe`, `sora-2-pro`.

### Audio service

`ELEVENLABS_API_KEY` (stays inside the service), `ELEVENLABS_VOICE_MAP_JSON` (production voice lock), `ELEVENLABS_DEFAULT_VOICE_ID`. Fictional stock/generated voices are the default; **voice cloning is opt-in and requires recorded consent**.

---

## API surface

Interactive docs at `/docs`. All project-scoped routes live under `/v1/projects/…` and require `Authorization: Bearer <Clerk session JWT>`. Public routes: `GET /`, `GET /health`, `POST /v1/webhooks/media` (HMAC-signed).

### Core

```text
GET    /v1/auth/me
POST   /v1/projects                                   GET/PATCH /v1/projects/{id}
POST   /v1/projects/{id}/run                          POST /v1/projects/{id}/cancel
GET    /v1/projects/{id}/status

POST   /v1/projects/{id}/sources        [+ /upload]   GET  /v1/projects/{id}/sources
POST   /v1/projects/{id}/screenplay/analyze|generate|approve|tweak
PATCH  /v1/projects/{id}/screenplay/parameters        GET  /v1/projects/{id}/screenplay[/tags|/analysis]
POST   /v1/projects/{id}/characters/extract           POST /v1/projects/{id}/characters/{cid}/cast
POST   /v1/projects/{id}/scenes/plan                  GET  /v1/projects/{id}/scenes
POST   /v1/projects/{id}/scenes/{sid}/generate|review|approve|regenerate
GET    /v1/projects/{id}/reviews                      POST /v1/projects/{id}/exports
POST   /v1/webhooks/media
```

### Cinematic shorts

```text
GET  /v1/cinematic/providers
POST /v1/cinematic/projects                           GET /v1/cinematic/projects[/{id}]
POST /v1/cinematic/projects/{id}/sync                 POST /v1/cinematic/projects/{id}/gates/{gate}
POST /v1/cinematic/projects/{id}/artifacts/{aid}/revisions
POST /v1/cinematic/projects/{id}/provider-scenes/{sid}/assets/{aid}/revisions
POST /v1/cinematic/projects/{id}/retry
GET  /v1/cinematic/projects/{id}/provider-package     ← inspect the compiled provider request
GET  /v1/cinematic/projects/{id}/assets/{type}/{eid}
GET  /v1/cinematic/projects/{id}/master
```

### Video service (`/v1/video-jobs`)

All mutations require an `Idempotency-Key`; the trusted backend also sends `X-Orpheus-Actor-Id` for approval audit. Polling supports `ETag` / `If-None-Match` / `304` / `Retry-After`; asset reads support a single byte range. A stale asset, checksum, scene version, or audio version returns **409**.

Approval must repeat the exact scene version plus every current boundary asset version and checksum:

```json
{
  "scene_version": 1,
  "assets": [
    { "asset_id": "scene_1_shot_1_start", "version": 1, "sha256": "<sha256>" },
    { "asset_id": "scene_1_shot_1_end",   "version": 1, "sha256": "<sha256>" }
  ],
  "audio_version": null
}
```

---

## Testing

```bash
# Backend — unit + integration (fakes; no provider spend)
cd Backend && pytest

# Video service
cd GenAI_Microservice/video && .venv/bin/python -m pytest

# Character service
cd GenAI_Microservice/character && python -m pytest

# End-to-end curl smoke
export CLERK_SESSION_TOKEN='eyJ...'
cd Backend && ./scripts/curl_e2e.sh
```

Or import `Backend/postman/OrpheusAI_Screenplay.postman_collection.json` with `OrpheusAI_Local.postman_environment.json`.

**Covered:** one-request autopilot delivery, every creative approval, two-stage character references, checksum-bound world references, per-scene audio, exact-version keyframe regeneration, forced provider failure + scene retry, authenticated asset downloads, and final MP4 probes for H.264, AAC, 1920×1080, 24 fps, and exact duration. The production room is browser-tested at desktop, tablet, and mobile widths.

**Not covered:** aesthetic quality or availability of any external model. Contract tests prove orchestration. A publication-quality master cannot be truthfully certified until the deployed character, video, and audio services are connected and one paid staging run is reviewed for identity fidelity, temporal stability, dialogue sync, mix, cost, and retry behaviour.

The opt-in paid staging test:

```bash
RUN_VIDEO_INTEGRATION=1 VIDEO_APP_URL="$VIDEO_APP_URL" \
DATABRICKS_TOKEN="$DATABRICKS_TOKEN" \
VIDEO_INTEGRATION_REQUEST=/abs/path/staging-request.json \
  .venv/bin/python -m pytest -m integration
```

It stops at generated approval images by default; `VIDEO_INTEGRATION_APPROVE_FIRST_SCENE=1` incurs a real generation charge.

---

## Deployment

**Frontend** — Vercel. Set `NEXT_PUBLIC_API_URL` and the Clerk keys.

**Backend** — any container host with Postgres (Lakebase) + Redis reachable, plus at least one ARQ worker running `app.workers.story_tasks.WorkerSettings`.

**Character / Video / Audio services** — Databricks Asset Bundles (Apps + serverless Lakeflow Jobs + Unity Catalog Volumes + Delta):

```bash
cd GenAI_Microservice/video
databricks bundle validate --strict -t dev \
  --var worker_service_principal_name=<worker-app-id> \
  --var trusted_backend_service_principal_name=<backend-app-id> \
  --var deployment_service_principal_name=<deployer-app-id> \
  --var app_service_principal_name=<video-app-id> \
  --var provider_proxy_url=<private-video-app-url>
databricks bundle deploy -t dev  # same --var set
databricks bundle run -t dev video_schema_bootstrap
databricks bundle run -t dev video_app
```

Lakeflow workers receive an App-audience token and a narrow proxy token — never OpenAI or Gemini credentials. The App is the only provider egress point, and its internal provider routes are omitted from OpenAPI. An hourly cost reconciler joins recorded Lakeflow run IDs to `system.billing.usage` / `list_prices` and writes list-price cost back into the immutable workflow state (paused in dev, enabled in prod).

### Production checklist

- [ ] `APP_ENV=production`
- [ ] `CLERK_SECRET_KEY` set; `CLERK_AUTHORIZED_PARTIES` matches real frontend origins
- [ ] `CLERK_JWT_KEY` (PEM) set for networkless verification
- [ ] Strong `MEDIA_WEBHOOK_SECRET` — unsigned webhooks are rejected in production
- [ ] Redis reachable and ≥1 ARQ worker running
- [ ] Object storage configured (masters off local disk)
- [ ] Replace any remaining `X-User-Id` hackathon path with verified Clerk JWTs mapped to internal owner UUIDs
- [ ] Re-check the Next.js / PostCSS / Sharp advisories flagged in the dependency audit before an internet-facing release

---

## Documentation index

| Doc | Contents |
|---|---|
| [`docs/CINEMATIC_SHORTS.md`](docs/CINEMATIC_SHORTS.md) | The full story-to-master spec, gates, provider compiler, required credentials, verification status |
| [`Backend/README.md`](Backend/README.md) | Backend setup, Clerk auth, full route table, integration guides |
| [`Backend/OrpheusAI Backend Spec.md`](Backend/OrpheusAI%20Backend%20Spec.md) | Deep architecture |
| [`Frontend/docs/prd.md`](Frontend/docs/prd.md) | Product requirements |
| [`Frontend/docs/graphic-style-guide.md`](Frontend/docs/graphic-style-guide.md) | Colosseum Arena × Retro-Futurist Yellow visual system |
| [`GenAI_Microservice/video/README.md`](GenAI_Microservice/video/README.md) | Video service contract, approval snapshots, model policy |
| [`GenAI_Microservice/character/README.md`](GenAI_Microservice/character/README.md) | Character normalization + angle grid |
| [`GenAI_Microservice/audio/README.md`](GenAI_Microservice/audio/README.md) | ElevenLabs dialogue/music service |
| [`GenAI_Microservice/tribe/README.md`](GenAI_Microservice/tribe/README.md) | TRIBE neural critic, calibration caveats |
| [`GenAI_Microservice/SCENE_VIDEO_PIPELINE.md`](GenAI_Microservice/SCENE_VIDEO_PIPELINE.md) | Why scenes need visual state, not just narrative meaning |

---

## Security notes

- Provider keys (OpenAI, Gemini, ElevenLabs) live **only** in the secret scope of the service that calls the provider. Never in the backend, frontend bundle, request JSON, bundle variables, worker parameters, or smoke-client arguments.
- Rotate any key ever pasted into chat, terminal output, or source history.
- `CLERK_SECRET_KEY` must never reach the browser. Spoofable headers like `X-User-Id` are not accepted as authentication.
- Browser-visible assets always go through an authenticated service endpoint. Unity Catalog paths and credentials are never sent to the client.
- Voice cloning requires documented consent; fictional generated voices are the default.

### Provider risk

OpenAI has announced that Sora 2, Sora 2 Pro, and the Videos API shut down on **24 September 2026**, with no listed replacement. The adapter sits behind a provider boundary on purpose — Sora-specific state is deliberately kept out of project and approval objects, and `CINEMATIC_VIDEO_PROVIDER` / `VIDEO_GENERATION_PROVIDER` switch to the Veo 3.1 route without changing project, approval, asset, or delivery contracts.

The current Sora API also rejects input images containing human faces, so human-character films use text-conditioned generation plus post-generation anchor/identity criticism (`OPENAI_VIDEO_USE_INPUT_REFERENCE=false`). Verified non-human productions may enable it.

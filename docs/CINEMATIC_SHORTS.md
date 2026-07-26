# Cinematic Shorts

Orpheus has a story-to-master production path for 30–60 second cinematic
shorts. A creator can either review the creative locks or choose **Make the full
film** and let the same gates advance automatically after readiness, version,
and checksum checks. Publication media is generated only through OpenAI.

## What is implemented

| Stage | Programmatic output | Human lock |
| --- | --- | --- |
| Idea | Normalized story and production profile | — |
| Development | Logline, story spine, objective, obstacle, emotional change | Brief |
| Screenplay | Four–eight timed, filmable beats, exact dialogue, visible-entity lists, and continuity facts | Script |
| World | A portrait and front/back sheet for every named character, a multi-angle identity grid for each cast member, a 3/4 plate for every location, a three-view sheet for every recurring object, and one visual bible | Cast & world |
| Performance | Voice profile, generated narration/music mix, captions, rights state | Voices |
| Direction | Typed shot specs, action timing, lenses, blocking, prompt rules | Storyboard |
| Generation | Provider start/end keyframes, exact asset versions, final motion and critic scores | Generated keyframes |
| Edit | Provider footage conformed to the exact runtime at 24 fps and 1920×1080, mixed audio, timeline and delivery manifest | Final cut |
| Delivery | Immutable approval lineage and downloadable MP4 | — |

`OPENAI_API_KEY` is required. There is no local simulator or silent mock-media
fallback. `CINEMATIC_MEDIA_MODE=openai` executes the publication path:

1. GPT Image generates a neutral 85 mm face lock for every character, then
   uses it as a reference for the corresponding full-body front/back sheet.
   It also generates every deep-focus 3/4 location plate and three-view object
   sheet.
2. GPT Image turns the approved character sheet into a consistent multi-angle
   identity grid. The cast/world gate cannot be approved until every grid is
   complete.
3. OpenAI text to speech renders the approved narration and dialogue.
4. The provider compiler submits each approved shot directly to Sora 2 Pro.
5. Orpheus polls the asynchronous OpenAI video jobs and downloads every
   completed clip.
6. Orpheus concatenates the clips, trims or pads the result to the exact approved
   runtime, scales/pads it to 1920×1080 at 24 fps, preserves native sound at a
   lower level, mixes the approved narration track, and writes the final
   H.264/AAC review master.

The provider compiler translates approved Orpheus objects to the existing
`/v1/video-jobs` contract. It:

- converts every shot to continuous 24 fps scene timing;
- expands unsupported shot lengths into the configured provider's legal
  durations (Sora 2 Pro: 4/8/12/16/20);
- records an editorial trim plan so a 45-second film does not drift to a
  provider-specific runtime;
- carries identity, wardrobe, location, camera, negative, and continuity rules;
- carries named character/location/object/voice references, exact dialogue,
  explicit cuts, and positive color wording from the approved film objects;
- sends approved location and object image bytes with SHA-256 verification so
  the image worker actually sees the world library rather than prompt text
  alone;
- reports explicit blockers before provider spend.

## Operating modes

- **Review creative locks** (`supervised`): pauses for brief, script, cast/world,
  voices, generated keyframes, and final-cut approval.
- **Make the full film** (`autopilot`): uses the identical approval records and
  content hashes, but records automated approvals as soon as each gate is
  complete. It continues through the background worker while OpenAI jobs are
  active.

Autopilot is not permission to approve incomplete provider work. It stops on
missing assets, failed checks, exhausted retries, budget limits, or provider
errors and exposes **Retry failed work** in the production room.

The compiled request can be inspected at:

```text
GET /v1/cinematic/projects/{project_id}/provider-package
```

## API surface

```text
GET  /v1/cinematic/providers
POST /v1/cinematic/projects
GET  /v1/cinematic/projects
GET  /v1/cinematic/projects/{project_id}
POST /v1/cinematic/projects/{project_id}/sync
POST /v1/cinematic/projects/{project_id}/gates/{gate}
POST /v1/cinematic/projects/{project_id}/artifacts/{artifact_id}/revisions
POST /v1/cinematic/projects/{project_id}/provider-scenes/{scene_id}/assets/{asset_id}/revisions
POST /v1/cinematic/projects/{project_id}/retry
GET  /v1/cinematic/projects/{project_id}/provider-package
GET  /v1/cinematic/projects/{project_id}/assets/{asset_type}/{entity_id}
GET  /v1/cinematic/projects/{project_id}/provider-assets/{job_id}/{asset_id}
GET  /v1/cinematic/projects/{project_id}/master
```

Approval rows include the exact artifact ID and SHA-256 content hash. Revisions
are appended as immutable candidates with a parent revision; an approved object
is never overwritten.

`POST .../sync` is an idempotent lifecycle tick. The production room calls it
while character or video jobs are active. It reconciles durable provider state,
creates the generated-keyframe review artifact, and assembles a completed
provider master. The API also enqueues `run_cinematic_orchestration` in Redis;
an ARQ worker keeps polling and advancing eligible work when the browser is
closed. Reopening the production room remains a safe reconciliation path.

## Local run

The backend expects PostgreSQL and Redis. A local Docker-compatible runtime is
the shortest path:

```bash
cd Backend
docker compose -p orpheus-cinematic up -d postgres redis
DATABASE_URL=postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/orpheus \
DATABASE_SSL=false \
../.venv/bin/alembic upgrade head
DATABASE_URL=postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/orpheus \
DATABASE_SSL=false \
REDIS_URL=redis://127.0.0.1:6379/1 \
OBJECT_STORAGE_LOCAL_PATH=./storage \
../.venv/bin/uvicorn app.main:app --port 8100
```

Run the durable worker in another backend terminal:

```bash
cd Backend
DATABASE_URL=postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/orpheus \
DATABASE_SSL=false \
REDIS_URL=redis://127.0.0.1:6379/1 \
../.venv/bin/arq app.workers.story_tasks.WorkerSettings
```

Then run the frontend:

```bash
cd Frontend
NEXT_PUBLIC_API_URL=http://127.0.0.1:8100 npm run dev
```

Open `http://localhost:3000/production`.

## Resources required for publication-quality generation

Do not paste credentials into tickets or chat. Put them in the deployment
secret manager, or in an ignored local `.env` for development.

1. **OpenAI**
   - `OPENAI_API_KEY` with Responses, Images, Audio, and Videos API access.
   - GPT Image 2 access for identity
     portraits, locations, props, keyframes, and image revisions.
   - Complete API organization verification if the account requires it for GPT
     Image access. The application intentionally keeps the model configurable;
     evaluate the current GPT-5.6 family against the existing structured-output
     tests and cost/latency targets before replacing the validated director
     default.
   - Sora 2 Pro access is used for the 1080p video route. Configure
     `CINEMATIC_MEDIA_MODE=openai`,
     `CINEMATIC_VIDEO_PROVIDER=sora_2_pro`, and
     `OPENAI_VIDEO_MODEL=sora-2-pro`.
   - `OPENAI_TTS_MODEL=gpt-4o-mini-tts` and `OPENAI_TTS_VOICE=marin`
     configure narration.
   - OpenAI has announced that Sora 2, Sora 2 Pro, and the Videos API shut down
     on **September 24, 2026**, with no replacement listed. The adapter is
     deliberately behind a provider boundary; do not make Sora-specific state
     part of project or approval objects.
   - The current Sora API rejects input images containing human faces and
     blocks human-likeness character uploads by default. Human-character films
     therefore use text-conditioned Sora plus post-generation anchor/identity
     criticism. Keep `OPENAI_VIDEO_USE_INPUT_REFERENCE=false`. It may be
     enabled for verified non-human productions.
2. **Production infrastructure**
   - Databricks workspace/service principal, Lakebase endpoint, Unity Catalog
     volume, and Lakeflow Jobs permissions for the existing deployed services.
   - Object storage credentials when masters should not live on local disk.
3. **Application authentication**
   - The current backend still uses the repository's hackathon
     `X-User-Id` contract. Before public deployment, replace it with verified
     Clerk JWTs (or the chosen identity provider) and map the external subject
     to an internal owner UUID. The fixed development UUID must never be treated
     as production authentication.
4. **Durable orchestration**
   - A reachable Redis instance and one or more ARQ workers using
     `app.workers.story_tasks.WorkerSettings`.
   - Set `CINEMATIC_ORCHESTRATOR_POLL_SECONDS` and
     `CINEMATIC_ORCHESTRATOR_MAX_SECONDS` for provider latency. A timeout does
     not cancel provider work; a later sync or newly queued worker resumes
     reconciliation.

## Verification status

OpenAI request contracts are covered with mocked tests for GPT Image, speech,
and Sora submit/poll/download, alongside the creative approval, authenticated
asset-download, and final conformance tests. A paid staging run is still
required to judge aesthetic quality and provider availability.

A publication-quality master cannot be truthfully certified until one paid
staging run is reviewed for identity fidelity, temporal stability, dialogue
sync, audio mix, cost, and retry behavior. Contract tests prove orchestration,
not the aesthetic quality or availability of an external model.

The current production dependency audit also reports unresolved high-severity
advisories inherited through the repository's released Next.js/PostCSS/Sharp
versions, with no non-breaking fix offered by npm at the time of this work.
Re-check and upgrade those packages before an internet-facing release.

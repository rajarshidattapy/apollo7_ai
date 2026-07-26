# Cinematic Shorts

Orpheus now has a supervised, story-to-master production path for 30–60 second
cinematic shorts. The same domain objects and approval hashes drive both the
free local validation renderer and the service-backed publication path.

## What is implemented

| Stage | Programmatic output | Human lock |
| --- | --- | --- |
| Idea | Normalized story and production profile | — |
| Development | Logline, story spine, objective, obstacle, emotional change | Brief |
| Screenplay | Five timed, filmable beats and continuity facts | Script |
| World | Generated character portrait and angle grid, location plate, prop reference, visual bible | Cast & world |
| Performance | Voice profile, generated narration/music mix, captions, rights state | Voices |
| Direction | Typed shot specs, action timing, lenses, blocking, prompt rules | Storyboard |
| Generation | Provider start/end keyframes, exact asset versions, final motion and critic scores | Generated keyframes |
| Edit | Provider footage conformed to the exact runtime at 24 fps and 1920×1080, mixed audio, timeline and delivery manifest | Final cut |
| Delivery | Immutable approval lineage and downloadable MP4 | — |

When `OPENAI_API_KEY` is configured, the brief, screenplay, and world use
schema-constrained director inference. Development falls back to deterministic
drafts in local development only. Staging and production fail rather than
silently substituting mock creative work.

`CINEMATIC_MEDIA_MODE=local` renders an honest slate master with H.264 video and
AAC audio. It is for end-to-end workflow testing and is marked
`not_for_publication`; it is not represented as generated cinematic footage.

`CINEMATIC_MEDIA_MODE=services` executes the publication path:

1. GPT Image generates the character identity, location, and hero-prop assets.
2. The character service normalizes the identity and produces a multi-angle
   grid. The cast/world gate cannot be approved until that job is complete.
3. The audio service turns the approved script into a fictional-voice
   narration/music mix and SRT captions.
4. The provider compiler submits the approved production package to the video
   service.
5. Generated scene keyframes return to Orpheus for a second storyboard gate.
   Approval sends the exact asset version and SHA-256 for every scene.
6. The video service generates and critiques motion, then assembles its
   provider master.
7. Orpheus downloads that master, trims or pads it to the exact approved
   runtime, scales/pads it to 1920×1080 at 24 fps, preserves native sound at a
   lower level, mixes the approved narration/music track, and writes the final
   H.264/AAC review master.

The provider compiler translates approved Orpheus objects to the existing
`/v1/video-jobs` contract. It:

- binds approved character-service job IDs;
- converts every shot to continuous 24 fps scene timing;
- expands unsupported shot lengths into exact Veo 4/6/8-second segments;
- records an editorial trim plan so a 45-second film does not drift to a
  provider-specific runtime;
- carries identity, wardrobe, location, camera, negative, and continuity rules;
- reports explicit blockers before provider spend.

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
GET  /v1/cinematic/projects/{project_id}/provider-package
GET  /v1/cinematic/projects/{project_id}/assets/{asset_type}/{entity_id}
GET  /v1/cinematic/projects/{project_id}/provider-assets/{job_id}/{asset_id}
GET  /v1/cinematic/projects/{project_id}/master
```

Approval rows include the exact artifact ID and SHA-256 content hash. Revisions
are appended as immutable candidates with a parent revision; an approved object
is never overwritten.

`POST .../sync` is an idempotent lifecycle tick. The production room calls it
only while character or video jobs are active. It reconciles durable provider
state, creates the generated-keyframe review artifact, and assembles a completed
provider master. A production deployment can call the same endpoint-equivalent
service method from an ARQ/Lakeflow scheduler so progress does not depend on an
open browser; reopening the production room is also sufficient to reconcile a
completed provider job.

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

In another terminal:

```bash
cd Frontend
NEXT_PUBLIC_API_URL=http://127.0.0.1:8100 npm run dev
```

Open `http://localhost:3000/production`.

## Resources required for publication-quality generation

Do not paste credentials into tickets or chat. Put them in the deployment
secret manager, or in an ignored local `.env` for development.

1. **OpenAI**
   - `OPENAI_API_KEY` with structured-output model access for development.
   - GPT Image 2 access in the deployed video provider proxy for identity
     portraits, locations, props, keyframes, and image revisions.
2. **Google**
   - A Gemini/Vertex project with Veo 3.1 access, billing, and quota.
   - Credentials must be available to the deployed video service/provider
     proxy; the backend itself should not receive a raw Google key.
3. **Orpheus media services**
   - Deployed video service URL and OAuth/service token:
     `MEDIA_SERVICE_BASE_URL`, `MEDIA_SERVICE_TOKEN`.
   - Matching internal worker secret:
     `CINEMATIC_WORKER_PROXY_TOKEN`.
   - Deployed character service URL and token:
     `CHARACTER_SERVICE_BASE_URL`, `CHARACTER_SERVICE_TOKEN`.
4. **Audio**
   - The backend adapter now consumes the existing `/api/audio/render` and
     scoped `/out/...` asset contract.
   - Provide `AUDIO_SERVICE_BASE_URL` plus `AUDIO_SERVICE_TOKEN`; the ElevenLabs
     key belongs inside that service and must not be exposed to this backend or
     frontend.
   - Voice cloning must remain opt-in and require recorded consent. Fictional
     stock/generated voices are the default.
5. **Optional Seedance route**
   - A licensed provider endpoint and token through
     `SEEDANCE_SERVICE_BASE_URL` and `SEEDANCE_SERVICE_TOKEN`.
   - This route is selected only when audio-reference or reference-heavy
     generation materially improves a shot.
6. **Production infrastructure**
   - Databricks workspace/service principal, Lakebase endpoint, Unity Catalog
     volume, and Lakeflow Jobs permissions for the existing deployed services.
   - Object storage credentials when masters should not live on local disk.
7. **Application authentication**
   - The current backend still uses the repository's hackathon
     `X-User-Id` contract. Before public deployment, replace it with verified
     Clerk JWTs (or the chosen identity provider) and map the external subject
     to an internal owner UUID. The fixed development UUID must never be treated
     as production authentication.

## Verification status

The deterministic local workflow and the complete service-backed lifecycle are
covered by tests. The service-backed integration uses contract-faithful fake
image, character, audio, and video providers, exercises both storyboard gates,
downloads authenticated assets, mixes audio, and probes the final MP4 for H.264,
AAC, 1920×1080, 24 fps, and exact 30-second duration. The same production room
is browser-tested at desktop, tablet, and mobile sizes.

A publication-quality master cannot be truthfully certified until the deployed
character, video, and audio services are connected and one paid staging run is
reviewed for identity fidelity, temporal stability, dialogue sync, audio mix,
cost, and retry behavior. Contract tests prove orchestration, not the aesthetic
quality or availability of an external model.

The current production dependency audit also reports unresolved high-severity
advisories inherited through the repository's released Next.js/PostCSS/Sharp
versions, with no non-breaking fix offered by npm at the time of this work.
Re-check and upgrade those packages before an internet-facing release.

# Cinematic Shorts

Orpheus has a story-to-master production path for 30–60 second cinematic
shorts. A creator can either review the creative locks or choose **Make the full
film** and let the same gates advance automatically after deterministic
readiness, version, and checksum checks. The same domain objects and approval
hashes drive both the free local validation renderer and the service-backed
publication path.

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

When `OPENAI_API_KEY` is configured, the brief, screenplay, and world use
schema-constrained director inference. Development falls back to deterministic
drafts in local development only. Staging and production fail rather than
silently substituting mock creative work.

`CINEMATIC_MEDIA_MODE=local` renders an honest slate master with H.264 video and
AAC audio. It is for end-to-end workflow testing and is marked
`not_for_publication`; it is not represented as generated cinematic footage.

`CINEMATIC_MEDIA_MODE=services` executes the publication path:

1. GPT Image generates a neutral 85 mm face lock for every character, then
   uses it as a reference for the corresponding full-body front/back sheet.
   It also generates every deep-focus 3/4 location plate and three-view object
   sheet.
2. The character service normalizes every approved sheet and produces a
   multi-angle grid. The cast/world gate cannot be approved until every cast
   job is complete.
3. The ElevenLabs audio service turns the approved script into a fictional
   multi-speaker performance, restrained instrumental mix, SRT captions, and
   cue sheet.
4. The provider compiler embeds checksum-verified location and object
   references and submits the approved production package to the video service.
5. Generated scene keyframes return to Orpheus for a second storyboard gate.
   Approval sends the exact asset version and SHA-256 for every scene.
6. The approved audio mix is split into exact per-scene segments. The video
   service generates and critiques motion against the approved character,
   location, object, and boundary references, then trims every generated scene
   to its editorial target before assembling the provider master. A failed
   scene can be retried without rerunning the film.
7. Orpheus downloads that master, trims or pads it to the exact approved
   runtime, scales/pads it to 1920×1080 at 24 fps, preserves native sound at a
   lower level, mixes the approved narration/music track, and writes the final
   H.264/AAC review master.

The provider compiler translates approved Orpheus objects to the existing
`/v1/video-jobs` contract. It:

- binds approved character-service job IDs;
- converts every shot to continuous 24 fps scene timing;
- expands unsupported shot lengths into the configured provider's legal
  durations (Sora 2 Pro: 4/8/12/16/20; Veo: 4/6/8);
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
  complete. A local run returns a completed downloadable master directly from
  the create request. A service-backed run continues through the background
  worker while external providers are active.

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
   - `OPENAI_API_KEY` with structured-output model access for development.
   - GPT Image 2 access in the deployed video provider proxy for identity
     portraits, locations, props, keyframes, and image revisions.
   - Complete API organization verification if the account requires it for GPT
     Image access. The application intentionally keeps the model configurable;
     evaluate the current GPT-5.6 family against the existing structured-output
     tests and cost/latency targets before replacing the validated director
     default.
   - Sora 2 Pro access is used for the requested 1080p video route. Configure
     the backend with `CINEMATIC_VIDEO_PROVIDER=sora_2_pro` and the media
     service with `VIDEO_GENERATION_PROVIDER=sora`,
     `OPENAI_VIDEO_MODEL=sora-2-pro`, and
     `OPENAI_VIDEO_SIZE=1920x1080`.
   - OpenAI has announced that Sora 2, Sora 2 Pro, and the Videos API shut down
     on **September 24, 2026**, with no replacement listed. The adapter is
     deliberately behind a provider boundary; do not make Sora-specific state
     part of project or approval objects.
   - The current Sora API rejects input images containing human faces and
     blocks human-likeness character uploads by default. Human-character films
     therefore use text-conditioned Sora plus post-generation anchor/identity
     criticism. Keep `OPENAI_VIDEO_USE_INPUT_REFERENCE=false`. It may be
     enabled for verified non-human productions.
2. **Optional Google fallback**
   - A Gemini/Vertex project with Veo 3.1 access, billing, and quota can remain
     configured as the post-Sora migration or interpolation route.
   - Set `CINEMATIC_VIDEO_PROVIDER=veo_3_1` and
     `VIDEO_GENERATION_PROVIDER=gemini`; credentials remain inside the video
     service/provider proxy.
3. **Orpheus media services**
   - Deployed video service URL and OAuth/service token:
     `MEDIA_SERVICE_BASE_URL`, `MEDIA_SERVICE_TOKEN`.
   - Matching internal worker secret:
     `CINEMATIC_WORKER_PROXY_TOKEN`.
   - Deployed character service URL and token:
     `CHARACTER_SERVICE_BASE_URL`, `CHARACTER_SERVICE_TOKEN`.
4. **Audio**
   - `GenAI_Microservice/audio` implements `/api/audio/render` and scoped
     `/out/...` assets with ElevenLabs Text to Dialogue and Music.
   - Provide `AUDIO_SERVICE_BASE_URL` plus `AUDIO_SERVICE_TOKEN`; the ElevenLabs
     key belongs inside that service and must not be exposed to this backend or
     frontend.
   - Lock approved fictional voices with `ELEVENLABS_VOICE_MAP_JSON`.
     Unmapped speakers use `ELEVENLABS_DEFAULT_VOICE_ID`.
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
8. **Durable orchestration**
   - A reachable Redis instance and one or more ARQ workers using
     `app.workers.story_tasks.WorkerSettings`.
   - Set `CINEMATIC_ORCHESTRATOR_POLL_SECONDS` and
     `CINEMATIC_ORCHESTRATOR_MAX_SECONDS` for provider latency. A timeout does
     not cancel provider work; a later sync or newly queued worker resumes
     reconciliation.

## Verification status

The deterministic local workflow and the complete service-backed lifecycle are
covered by tests. Coverage includes one-request autopilot delivery, every
creative approval, two-stage character references, checksum-bound world
references, per-scene audio, exact-version keyframe regeneration, a forced
provider failure and scene retry, authenticated asset downloads, and final MP4
probes for H.264, AAC, 1920×1080, 24 fps, and exact 30-second duration. The same
production room is browser-tested at desktop, tablet, and mobile sizes.

A publication-quality master cannot be truthfully certified until the deployed
character, video, and audio services are connected and one paid staging run is
reviewed for identity fidelity, temporal stability, dialogue sync, audio mix,
cost, and retry behavior. Contract tests prove orchestration, not the aesthetic
quality or availability of an external model.

The current production dependency audit also reports unresolved high-severity
advisories inherited through the repository's released Next.js/PostCSS/Sharp
versions, with no non-breaking fix offered by npm at the time of this work.
Re-check and upgrade those packages before an internet-facing release.

# OrpheusAI Scene and Video Generation Service

This directory is a standalone Databricks App and Lakeflow Jobs bundle. It
accepts the existing Orpheus project JSON without rewriting it, resolves
completed character jobs, validates and enriches a versioned production plan,
generates shot-boundary images for human approval, generates short Veo clips,
critic-reviews them, and assembles the completed project.

Character creation is intentionally outside this service. Every character must
already have a completed, checksum-valid `angle_grid` in the character service.

## Runtime flow

1. `POST /v1/video-jobs` validates the source project and resolves every
   `character_binding`.
2. Missing or incomplete characters create a durable `blocked_characters` job.
   No provider or Lakeflow generation call is made while it is blocked.
3. The preprocessing Lakeflow job snapshots character assets, enriches the plan
   with the OpenAI Responses API, verifies protected source invariants, and
   generates versioned shot-boundary images with GPT Image.
4. The trusted backend polls the aggregate job resource and submits exact image
   versions and SHA-256 checksums when approving a scene.
5. Approval atomically queues one scene-generation job. Veo creates 4, 6, or
   8-second anchored clips, which are normalized and evaluated by an OpenAI
   multimodal critic. One timestamp-guided creative retry is automatic.
6. Passing scene videos publish automatically. When every scene passes, the
   assembly job publishes the final H.264/AAC project MP4 and writes its
   manifest last.

The final folder for a job is organized as:

```text
/Volumes/<catalog>/<schema>/<volume>/
  video_jobs/created_date=YYYY-MM-DD/job_id=<uuid>/
    source.json
    request.json
    normalized-plan.json
    characters/<character-id>/
    scenes/<scene-id>/assets/<asset-id>/v<version>/
    scenes/<scene-id>/video-attempts/attempt-<attempt>/
    final/
    state/v<version>.json
    state.json
```

The immutable `state/v*.json` records provide compare-and-swap transitions;
`state.json` is the recoverable latest-state mirror and aggregate read model.
Jobs and provider events are also idempotently mirrored into Delta. Every
browser-visible asset uses the authenticated service endpoint; Unity Catalog
paths and credentials are never sent to the browser.

Every Lakeflow submission is first written as a durable pending record. If the
submit response is lost, replaying the same API mutation resubmits the same
Databricks idempotency token and reconciles the original run rather than
creating another one. The App also dispatches pending records every 15 seconds,
so worker-originated submissions such as final assembly recover after an App
restart without requiring the frontend to repeat an approval.

## API contract

Interactive OpenAPI 3.1 documentation is served at `/docs`, and the machine
contract is served at `/openapi.json`. The exported deployment artifact is
[`openapi.json`](openapi.json); regenerate it with
`PYTHONPATH=. .venv/bin/python scripts/export_openapi.py`. Generate the
OpenAPI-derived TypeScript declarations with
`bash scripts/generate_frontend_types.sh`. The generated declarations are
checked in at
[`frontend/video-openapi.d.ts`](frontend/video-openapi.d.ts), while the typed
polling and mutation helper lives at
[`frontend/video-api.ts`](frontend/video-api.ts).

All mutation requests require `Idempotency-Key`. The trusted backend also sends
`X-Orpheus-Actor-Id` for approval audit. Databricks App ingress authenticates the
backend with M2M OAuth; the browser does not call this App directly.

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/v1/video-jobs` | Create or replay an immutable project revision |
| `GET` | `/v1/video-jobs/{job_id}` | Poll the complete workflow read model |
| `POST` | `/v1/video-jobs/{job_id}/resume` | Recheck blocked characters |
| `POST` | `/v1/video-jobs/{job_id}/scenes/{scene_id}/assets/{asset_id}/revisions` | Revise one boundary image |
| `POST` | `/v1/video-jobs/{job_id}/scenes/{scene_id}/audio` | Upload final mixed scene audio |
| `POST` | `/v1/video-jobs/{job_id}/scenes/{scene_id}/approve` | Lock exact scene assets and queue video |
| `POST` | `/v1/video-jobs/{job_id}/scenes/{scene_id}/video/retry` | Retry a scene needing attention |
| `POST` | `/v1/video-jobs/{job_id}/cancel` | Stop scheduling new generation work |
| `GET` | `/v1/video-jobs/{job_id}/assets/{asset_id}` | Stream an authenticated asset |

Polling supports `ETag`, `If-None-Match`, `304 Not Modified`, and
`Retry-After`. Asset reads support a single HTTP byte range. Errors use a stable
`{"error": {...}}` envelope with a request ID and retryability signal.

The example project is
[`examples/old_kind_man_request.json`](examples/old_kind_man_request.json).
Replace its placeholder character job UUIDs with completed character-service
jobs before sending it:

```bash
curl -X POST "$VIDEO_APP_URL/v1/video-jobs" \
  -H "Authorization: Bearer $DATABRICKS_OAUTH_TOKEN" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: old-kind-man-r1" \
  --data-binary @examples/old_kind_man_request.json
```

The source duration is deterministically partitioned into five scenes and seven
shots: `[6]`, `[6,4]`, `[8]`, `[6]`, `[8,4]`.

## Approval snapshot

The frontend should render the current asset records from the aggregate job
response. Approval must repeat the exact scene version and every current
boundary asset version and checksum:

```json
{
  "scene_version": 1,
  "assets": [
    {
      "asset_id": "scene_1_shot_1_start",
      "version": 1,
      "sha256": "<sha256>"
    },
    {
      "asset_id": "scene_1_shot_1_end",
      "version": 1,
      "sha256": "<sha256>"
    }
  ],
  "audio_version": null
}
```

A stale asset, checksum, scene version, or audio version returns HTTP 409. A
shared continuous-shot boundary is one immutable asset reused byte-for-byte by
both neighboring shots. Revising it invalidates every approval that references
it.

Uploaded audio is the authoritative final scene mix, not a Veo conditioning
input. It must be WAV, MP3, M4A, AAC, or FLAC and match the scene duration within
250 ms. If omitted, Veo native audio is retained.

## Local contract verification

Unit tests use fake providers, fake character jobs, and fake Lakeflow runners.
They do not spend provider credit:

```bash
python -m venv .venv
.venv/bin/python -m pip install -e ".[test]"
.venv/bin/python -m pytest
```

Start a local contract API with:

```bash
APP_ENV=local \
VIDEO_VOLUME_PATH=.local-video-volume \
.venv/bin/uvicorn orpheus_video.api:app --reload --port 8004
```

Local API mode uses a static ready-character adapter and records queued jobs; it
is intended for frontend and contract work. Directly invoking the worker CLI
without a provider proxy requires `OPENAI_API_KEY` for the default Sora route
and spends provider credit. The Gemini fallback additionally requires
`GEMINI_API_KEY`.

The deployed paid smoke test is opt-in. Its request file must contain real,
completed character job IDs:

```bash
RUN_VIDEO_INTEGRATION=1 \
VIDEO_APP_URL="$VIDEO_APP_URL" \
DATABRICKS_TOKEN="$DATABRICKS_TOKEN" \
VIDEO_INTEGRATION_REQUEST="/absolute/path/to/staging-request.json" \
.venv/bin/python -m pytest -m integration
```

This stops at generated approval images by default. Add
`VIDEO_INTEGRATION_APPROVE_FIRST_SCENE=1` to approve the first scene and incur a
Veo generation charge.

The former project-specific renderer is now an API smoke client:

```bash
python ../render_old_kind_man.py \
  --api-url http://127.0.0.1:8004 \
  --request examples/old_kind_man_request.json \
  --poll
```

Legacy `/api/video/scenes/*` routes in the original monolith are disabled by
default. Set `ENABLE_LEGACY_SCENE_API=true` only during frontend migration.

## Databricks deployment

Prerequisites:

- Databricks CLI 1.3 or newer and an authenticated workspace.
- Unity Catalog, Databricks Apps, and serverless Lakeflow Jobs.
- An existing SQL warehouse.
- Deployment, worker, trusted-backend, and Video App service-principal
  application IDs.
- The worker and Video App identities need `USE CATALOG` on the target
  catalog. The bundle grants their narrower schema and volume privileges.
- A deployed Character App. The Video App control-plane and Lakeflow worker
  identities need `CAN_USE`; character assets remain protected behind its
  service endpoint.
- The Video App identity needs `READ` on the existing character-service OpenAI
  secret. The OpenAI value is referenced, never copied into source or bundle
  variables.
- App egress to OpenAI (and Gemini when the fallback is enabled), and Lakeflow
  egress to both private
  Databricks Apps and the configured Python package index.
- `SELECT` access to `system.billing.usage` and
  `system.billing.list_prices` for the worker identity used by the hourly cost
  reconciliation job.
- `ffmpeg` available to the scene and assembly tasks. The package can use the
  bundled `imageio-ffmpeg` binary when a system binary is absent.

Run from this directory:

```bash
uv --version

databricks bundle validate --strict -t dev \
  --var worker_service_principal_name=<worker-application-id> \
  --var trusted_backend_service_principal_name=<backend-application-id> \
  --var deployment_service_principal_name=<deployer-application-id> \
  --var app_service_principal_name=<video-app-application-id> \
  --var provider_proxy_url=<private-video-app-url>

databricks bundle deploy -t dev \
  --var worker_service_principal_name=<worker-application-id> \
  --var trusted_backend_service_principal_name=<backend-application-id> \
  --var deployment_service_principal_name=<deployer-application-id> \
  --var app_service_principal_name=<video-app-application-id> \
  --var provider_proxy_url=<private-video-app-url>
```

The Sora route reuses the existing `openai_api_key` secret referenced by the
Video App. Populate the fallback Video secret scope after its first creation
only when Gemini is enabled:

```bash
databricks secrets put-secret \
  orpheus_video_secrets \
  gemini_api_key \
  --string-value "$GEMINI_API_KEY"

WORKER_PROXY_TOKEN="$(openssl rand -hex 32)"
databricks secrets put-secret \
  orpheus_video_secrets \
  worker_proxy_token \
  --string-value "$WORKER_PROXY_TOKEN"
unset WORKER_PROXY_TOKEN
```

Then create the Delta observability tables and start the App:

```bash
databricks bundle run -t dev video_schema_bootstrap
databricks bundle run -t dev video_app
```

The hourly cost reconciler is paused in the development target and enabled in
production. It joins recorded Lakeflow run IDs to Databricks billing exports,
updates `video_databricks_costs`, and writes the aggregated list-price amount
back to the immutable workflow state and Delta job mirror. Run it manually in
development with `databricks bundle run -t dev video_cost_reconciliation`.

For the first deployment, create the App, retrieve its service-principal
application ID and private URL, then redeploy with
`app_service_principal_name` and `provider_proxy_url`. Update the
`CHARACTER_SERVICE_URL` and `CHARACTER_SERVICE_APP_NAME` values in `app.yaml`
for the target Character App before production deployment. Delta table names
are derived from the bound Volume catalog and schema, so the same `app.yaml`
works across bundle targets.

Lakeflow workers receive an App-audience token and a narrow worker proxy token;
they never receive OpenAI or Gemini credentials. The Video App is the only
provider egress point and its internal provider routes are omitted from OpenAPI.

## Models and review policy

Server-owned model defaults are `gpt-5.6`, `gpt-image-2`,
`gpt-4o-transcribe`, and `sora-2-pro`. They are recorded by the workflow and
cannot be selected by the browser.

Sora 2 Pro is requested at 1920×1080. Provider durations are 4, 8, 12, 16, or
20 seconds; editorial scenes are trimmed individually before assembly, so
provider padding never deletes the final story beats. Sora does not accept an
explicit last frame, so the approved final boundary remains critic evidence.
The current API rejects input images containing human faces; human-character
productions keep `OPENAI_VIDEO_USE_INPUT_REFERENCE=false`, while verified
non-human productions may enable it.

OpenAI has announced the shutdown of Sora 2, Sora 2 Pro, and the Videos API on
September 24, 2026, with no replacement listed. `VIDEO_GENERATION_PROVIDER`
keeps this integration replaceable without changing project, approval, asset,
or delivery contracts.

For the fallback route, the `*-preview` Veo code is required for Gemini API-key access;
`veo-3.1-generate-001` is the Vertex AI model code. Gemini currently supports
native 1080p only for 8-second generations, so 4/6-second clips are requested
at 720p and deterministically normalized/upscaled to the 1080p project profile.
The Gemini Developer API does not accept Veo's `seed` setting. The workflow
records its derived seed for audit and future Vertex AI use, but API-key
generations are not seed-deterministic.
An eight-second shot without a final anchor can pass up to three character
angle grids in Veo reference-image mode. Final-anchor shots carry identity
through the approved boundary images because Veo reference-image and
interpolation constraints are not combined.

The critic passes only when it reports no critical issue and meets all of:

- identity and anchor scores at least 0.85;
- continuity and dialogue scores at least 0.80;
- action and camera scores at least 0.75;
- overall score at least 0.80.

Provider transport retries do not consume the one automatic creative retry.
After two creative failures, the scene enters `needs_attention` and keeps the
approved image snapshot unchanged.

## Security note

Rotate any OpenAI, Gemini, or ElevenLabs key that has ever been pasted into
chat, terminal output, or source history before deployment. Store replacements
only in the relevant service secret scope. Never put provider keys in frontend
code, request JSON, bundle variables, worker parameters, or smoke-client
arguments.

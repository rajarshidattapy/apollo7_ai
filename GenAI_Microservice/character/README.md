# OrpheusAI Character Normalization Service

This directory is a standalone Databricks App and Lakeflow Jobs bundle. It accepts one character image, normalizes the design, generates an eight-angle grid with GPT Image 2, stores the source and final assets in a Unity Catalog managed Volume, and records OpenAI and Databricks cost telemetry.

## Runtime flow

1. `POST /v1/character-jobs` sanitizes the upload and writes `source/source.png`.
2. The App submits the `character_generation` Lakeflow Job and returns HTTP 202.
3. The serverless wheel task exchanges its notebook token for an App-audience OAuth token, then uses the App's private OpenAI proxy to create the normalized front view, cardinal anchors, diagonal views, and deterministic grid.
4. `manifest.json` is written last. The status API exposes authenticated Databricks Files API links only after the manifest is complete.
5. The hourly reconciliation job joins `system.billing.usage` with `system.billing.list_prices`, upserts the Lakeflow list-price cost, and updates the manifest.

The final folder for a job is:

```text
/Volumes/<catalog>/<schema>/<volume>/
  characters/created_date=YYYY-MM-DD/job_id=<uuid>/
    source/source.png
    outputs/normalized.png
    outputs/angle-grid.png
    manifest.json
```

Internal `_request.json`, `_idempotency`, and `_deleted` records provide restart-safe control-plane state and deletion tombstones. They are not returned as assets.

## Prerequisites

- Databricks CLI 1.3 or newer, authenticated to the target workspace. This
  bundle uses the GA direct deployment engine.
- Unity Catalog, Databricks Apps, and serverless Lakeflow Jobs.
- An existing SQL warehouse.
- A worker service principal and a trusted-backend service principal.
- The cloud/region object-storage list rate in USD per GiB-month. It is used
  only for the service/day managed-Volume estimate.
- `system.billing.usage` and `system.billing.list_prices` enabled and readable by the worker service principal.
- App egress to `api.openai.com`, plus Lakeflow egress to the private Databricks
  App URL and the configured Python package index.
- A verified OpenAI API organization if required for GPT Image access.

The service intentionally does not place the OpenAI key in bundle variables or source control.

### Discovered development workspace

The `dev` target is preconfigured from the signed-in Databricks workspace:

- Host: `https://dbc-57c280f1-cc03.cloud.databricks.com`
- Account ID: `dd8d5b61-751d-4f2e-ac21-d53c5f29a694`
- Workspace ID: `7474659656753739`
- Cloud/region: AWS `us-east-2` (Ohio), inferred from the workspace CNAME
- SQL warehouse: `Serverless Starter Warehouse` (`8f04f23fe6eeccdc`)
- Managed-storage estimate: `$0.024696/GiB-month` (converted from the AWS
  `$0.023/GB-month` list rate)

This workspace is Databricks Free Edition. Standard Unity Catalog catalogs and
managed default storage are available, but `system.billing` currently exposes no
readable tables. The `dev` target therefore deploys the reconciliation job with
its schedule paused; OpenAI usage-cost events remain available immediately, while
Databricks compute cost stays `pending_billing`. Free Edition's Lakeflow egress
does not call OpenAI directly: the worker obtains an App-audience OAuth token and
calls the private App proxy, whose OpenAI key is injected from a Databricks secret
resource. For production, use a paid workspace with billing system tables and
configurable serverless egress.

## Deploy

Run commands from this directory. The discovered development warehouse and
storage rate are defaults; supply the three service-principal application IDs:

```bash
python -m pip install --upgrade build

databricks bundle validate --strict -t dev \
  --var worker_service_principal_name=<worker-application-id> \
  --var deployment_service_principal_name=<deployer-application-id> \
  --var trusted_backend_service_principal_name=<backend-application-id>

databricks bundle deploy -t dev \
  --var worker_service_principal_name=<worker-application-id> \
  --var deployment_service_principal_name=<deployer-application-id> \
  --var trusted_backend_service_principal_name=<backend-application-id>
```

Populate the secret after the bundle creates the scope:

```bash
databricks secrets put-secret \
  orpheus_character_secrets \
  openai_api_key \
  --string-value "$OPENAI_API_KEY"

WORKER_PROXY_TOKEN="$(openssl rand -hex 32)"
databricks secrets put-secret \
  orpheus_character_secrets \
  worker_proxy_token \
  --string-value "$WORKER_PROXY_TOKEN"
unset WORKER_PROXY_TOKEN
```

After the App is first created in a new workspace, set
`app_service_principal_name` to its application ID so the bundle can persist the
secret, schema, and Volume grants. Create the Delta tables and views, then start
the App:

```bash
databricks bundle run -t dev character_schema_bootstrap
databricks bundle run -t dev character_app
```

For production, use `-t prod`. Confirm that the App telemetry feature supports the workspace region before deploying. If it is unavailable, remove `telemetry_export_destinations` from `resources/app.yml`; the business Delta tables and structured App logs continue to provide observability.

To enable failure alerts, add
`--var alert_emails='["operator@example.com"]'` to validate and deploy.

## Trusted-backend API

The backend authenticates to the Databricks App using OAuth machine-to-machine credentials. Returned Files API URLs also require a Databricks bearer token with `USE CATALOG`, `USE SCHEMA`, and `READ VOLUME`.

```bash
curl -X POST "$APP_URL/v1/character-jobs" \
  -H "Authorization: Bearer $DATABRICKS_OAUTH_TOKEN" \
  -H "Idempotency-Key: character-request-123" \
  -F "image=@character.png"
```

The accepted response contains polling URLs:

```json
{
  "job_id": "43ffb028-c221-4df2-96ce-69307ca1559d",
  "run_id": 123456789,
  "status": "queued",
  "status_url": "/v1/character-jobs/43ffb028-c221-4df2-96ce-69307ca1559d",
  "costs_url": "/v1/character-jobs/43ffb028-c221-4df2-96ce-69307ca1559d/costs",
  "idempotent_replay": false
}
```

`GET /v1/character-jobs/{job_id}` returns no assets while queued/running.
Successful terminal responses contain `source`, `normalized`, and `angle_grid`
entries with `/Volumes` URIs, Files API URLs, authenticated `service_api_url`
paths, byte counts, and SHA-256 hashes. Other private Databricks Apps should use
the service path with an App-audience OAuth token; the Files API path remains
available to trusted principals with Volume grants.

`GET /v1/character-jobs/{job_id}/costs` returns one event per OpenAI attempt. OpenAI values are usage-derived estimates with a versioned price snapshot. Lakeflow cost remains `pending_billing` until the hourly system-table reconciliation observes the run.

`DELETE /v1/character-jobs/{job_id}` is allowed only after a terminal status. It removes the job folder, preserves the idempotency record, and writes a deletion tombstone that the reconciliation job applies to `character_jobs`.

## Local verification

The unit suite uses fake OpenAI and Databricks clients and never spends API credit:

```bash
python -m venv .venv
.venv/bin/python -m pip install -e ".[test]"
.venv/bin/python -m pytest
```

For a local API process, copy `.env.example`, set `OPENAI_API_KEY`, leave
`CHARACTER_GENERATION_JOB_ID` empty, and run:

```bash
.venv/bin/uvicorn orpheus_character.api:app \
  --env-file .env \
  --reload \
  --port 8003
```

Local mode executes the same `CharacterWorker` asynchronously inside the API
process, stores outputs under `.local-volume`, and exposes local download routes
in completed status responses. It calls the real OpenAI Image Edit API and
therefore spends API credit. Production mode remains Lakeflow-backed and reads
the OpenAI key through the App's Databricks secret resource. The Lakeflow worker
never receives the OpenAI key.

Run the authenticated deployed-workspace smoke test with:

```bash
RUN_DATABRICKS_INTEGRATION=1 \
CHARACTER_APP_URL="$APP_URL" \
DATABRICKS_HOST="$DATABRICKS_HOST" \
DATABRICKS_TOKEN="$DATABRICKS_TOKEN" \
DATABRICKS_WAREHOUSE_ID="$WAREHOUSE_ID" \
CHARACTER_EVENTS_TABLE="orpheus_ai.character_generation.character_generation_events" \
CHARACTER_INTEGRATION_IMAGE="/absolute/path/to/character.png" \
.venv/bin/python -m pytest -m integration
```

It uploads and polls a real generation, verifies all three authenticated Files
API downloads and checksums, confirms the Delta event rows, and proves that
unauthenticated App and asset requests are rejected.

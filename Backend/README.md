# OrpheusAI Main Backend

FastAPI orchestrator for OrpheusAI. Owns project data, workflow state, creative agents, and the contract with the Media Generation service.

> Deep architecture: see [`OrpheusAI Backend Spec.md`](./OrpheusAI%20Backend%20Spec.md).

---

## Role in the system

```text
Frontend (:3000)
    │  REST /v1/*
    ▼
Main Backend (:8000)  ← this service
    │  POST /v1/generations (+ webhooks)
    ▼
Media / GenAI service (:8001)
```

**This service does**

- Project, source, screenplay, character, scene, review, and export APIs
- Workflow orchestration and agent pipelines (story, script, casting, planning, Director)
- Persistence (Postgres / Databricks Lakebase)
- Calls out to the Media Generation service; receives results via webhook

**This service does not**

- Own low-level audio / image / video model hosting
- Run the Next.js UI or Clerk session UI

---

## Stack

| Layer | Choice |
|--------|--------|
| API | FastAPI + Uvicorn |
| DB | SQLAlchemy async + asyncpg + Alembic |
| Jobs | Redis + arq (optional; falls back to inline) |
| LLM | OpenAI |
| Storage | Local disk or S3-compatible object storage |
| Auth | Clerk session JWT (`Authorization: Bearer`) |

Default port: **8000** (`APP_HOST` / `APP_PORT`).

---

## Quick start

### 1. Dependencies

```bash
cd Backend
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Environment

```bash
cp .env.example .env
```

Minimum for local smoke tests:

| Variable | Purpose |
|----------|---------|
| `DATABASE_URL` | Postgres (Lakebase or local) |
| `OPENAI_API_KEY` | Story / screenplay agents |
| `CLERK_SECRET_KEY` | Clerk secret (`sk_…`) — required for protected routes |
| `CLERK_JWT_KEY` | PEM public JWT key (recommended, networkless verify) |
| `CLERK_AUTHORIZED_PARTIES` | Frontend origins (validates JWT `azp`) |
| `MEDIA_SERVICE_BASE_URL` | Default `http://localhost:8001` |
| `CORS_ORIGINS` | Default includes `http://localhost:3000` |

Optional:

| Variable | Purpose |
|----------|---------|
| `REDIS_URL` | Background jobs (`redis://localhost:6379/0`) |
| `OBJECT_STORAGE_*` | Leave endpoint empty → local `./storage` |
| `MEDIA_SERVICE_TOKEN` | Bearer token for media service |
| `MEDIA_WEBHOOK_SECRET` | HMAC secret for `/v1/webhooks/media` |

Database notes are documented in `.env.example` (Lakebase password vs OAuth).

### 3. Local Postgres + Redis (optional)

```bash
docker compose up -d
```

This starts Postgres on `5432` and Redis on `6379`. Point `DATABASE_URL` at:

```text
postgresql+asyncpg://postgres:postgres@localhost:5432/orpheus
```

Or use Databricks Lakebase and skip local Postgres.

### 4. Migrations

```bash
alembic upgrade head
```

### 5. Run

```bash
python run.py
```

| URL | What |
|-----|------|
| http://localhost:8000/ | Service info |
| http://localhost:8000/health | Health (DB + Redis) |
| http://localhost:8000/docs | OpenAPI |

---

## Auth (Clerk)

Protected `/v1/*` routes (except media webhooks) require a **Clerk session JWT**:

```http
Authorization: Bearer <clerk_session_token>
```

Verification uses the official `clerk-backend-api` SDK:

- RS256 signature check (prefer `CLERK_JWT_KEY` for networkless verify; otherwise JWKS is fetched and cached)
- `exp` / `nbf` with configurable clock skew (`CLERK_CLOCK_SKEW_MS`)
- `azp` allow-list via `CLERK_AUTHORIZED_PARTIES` (CSRF defense)
- Only `session_token` is accepted on user routes (machine / API tokens rejected)
- Owner id is the Clerk `sub` claim (`user_…`), stored on `projects.owner_id`

Public routes: `GET /`, `GET /health`, `POST /v1/webhooks/media` (HMAC-signed).

Identity check:

```bash
curl -s http://localhost:8000/v1/auth/me \
  -H "Authorization: Bearer $CLERK_SESSION_TOKEN" | jq
```

### Frontend wiring

1. Same Clerk application as Backend keys.
2. After sign-in, request a session token and send it:

```ts
const token = await getToken(); // from @clerk/nextjs useAuth / auth()
fetch(`${API}/v1/projects`, {
  headers: { Authorization: `Bearer ${token}` },
});
```

Helpers live in `Frontend/src/lib/api.ts` (`fetchBackendMe`, `createProject`, …).

### Production checklist

- Set `APP_ENV=production`
- Set `CLERK_SECRET_KEY` and non-empty `CLERK_AUTHORIZED_PARTIES` matching your real frontend origin(s)
- Set `CLERK_JWT_KEY` (PEM) for networkless verification
- Set a strong `MEDIA_WEBHOOK_SECRET` (unsigned webhooks are rejected in production)
- Never expose `CLERK_SECRET_KEY` to the browser / Frontend bundle
- Do **not** accept spoofable headers like `X-User-Id`
---

## API surface (`/v1`)

All project-scoped routes live under `/v1/projects…`. Interactive docs: `/docs`.

### Projects

| Method | Path | Notes |
|--------|------|-------|
| `GET` | `/v1/auth/me` | Verified Clerk identity |
| `POST` | `/v1/projects` | Create |
| `GET` | `/v1/projects/{project_id}` | Get |
| `PATCH` | `/v1/projects/{project_id}` | Update |
| `POST` | `/v1/projects/{project_id}/run` | Start pipeline (`202`) |
| `POST` | `/v1/projects/{project_id}/cancel` | Cancel |
| `GET` | `/v1/projects/{project_id}/status` | Status |

### Sources

| Method | Path |
|--------|------|
| `POST` | `/v1/projects/{project_id}/sources` |
| `POST` | `/v1/projects/{project_id}/sources/upload` |
| `GET` | `/v1/projects/{project_id}/sources` |

### Screenplay

| Method | Path |
|--------|------|
| `GET` | `/v1/projects/{project_id}/screenplay/tags` |
| `POST` | `/v1/projects/{project_id}/screenplay/analyze` |
| `GET` | `/v1/projects/{project_id}/screenplay/analysis` |
| `PATCH` | `/v1/projects/{project_id}/screenplay/parameters` |
| `POST` | `/v1/projects/{project_id}/screenplay/generate` |
| `GET` | `/v1/projects/{project_id}/screenplay` |
| `POST` | `/v1/projects/{project_id}/screenplay/approve` |
| `POST` | `/v1/projects/{project_id}/screenplay/tweak` |

### Characters

| Method | Path |
|--------|------|
| `POST` | `/v1/projects/{project_id}/characters/extract` |
| `GET` | `/v1/projects/{project_id}/characters` |
| `GET` | `/v1/projects/{project_id}/characters/{character_id}` |
| `POST` | `/v1/projects/{project_id}/characters/{character_id}/cast` |

### Scenes

| Method | Path |
|--------|------|
| `POST` | `/v1/projects/{project_id}/scenes/plan` |
| `GET` | `/v1/projects/{project_id}/scenes` |
| `GET` | `/v1/projects/{project_id}/scenes/{scene_id}` |
| `POST` | `/v1/projects/{project_id}/scenes/{scene_id}/generate` |
| `POST` | `/v1/projects/{project_id}/scenes/{scene_id}/review` |
| `POST` | `/v1/projects/{project_id}/scenes/{scene_id}/approve` |
| `POST` | `/v1/projects/{project_id}/scenes/{scene_id}/regenerate` |

### Reviews & exports

| Method | Path |
|--------|------|
| `GET` | `/v1/projects/{project_id}/reviews` |
| `GET` | `/v1/projects/{project_id}/scenes/{scene_id}/reviews` |
| `POST` | `/v1/projects/{project_id}/exports` |
| `GET` | `/v1/projects/{project_id}/exports/{export_id}` |

### Webhooks

| Method | Path | Notes |
|--------|------|-------|
| `POST` | `/v1/webhooks/media` | Media service callback |

---

## Layout

```text
Backend/
├── app/
│   ├── main.py              # FastAPI app, CORS, health
│   ├── config.py            # Settings from .env
│   ├── api/v1/              # HTTP routes
│   ├── agents/              # Story / script / scene agents
│   ├── orchestration/       # Workflow engine & transitions
│   ├── services/            # Domain services
│   ├── domain/              # Domain models
│   ├── models/              # ORM
│   ├── schemas/             # Pydantic request/response
│   ├── integrations/        # Media service client, etc.
│   ├── core/                # DB, security, storage, errors
│   └── workers/             # Background tasks
├── alembic/                 # Migrations
├── docker-compose.yml       # Local Postgres + Redis
├── postman/                 # Collections & environments
├── scripts/curl_e2e.sh      # Curl smoke / e2e
├── tests/                   # Unit tests
└── OrpheusAI Backend Spec.md
```

---

## Integrating with Frontend

1. Run Backend on `:8000`.
2. In `Frontend/.env`:

   ```bash
   NEXT_PUBLIC_API_URL=http://localhost:8000
   ```

3. Call `/v1/...` with `Content-Type: application/json` and `Authorization: Bearer <Clerk session JWT>`.
4. CORS is controlled by `CORS_ORIGINS` (defaults include localhost:3000).

Use `Frontend/src/lib/api.ts` helpers (`createProject`, `fetchBackendMe`) which attach the Bearer token from Clerk `getToken()`.
---

## Integrating with Character microservice

### Databricks App (recommended)

```bash
CHARACTER_SERVICE_BASE_URL=https://orpheus-character-dev-7474659656753739.aws.databricksapps.com
CHARACTER_SERVICE_TOKEN=<databricks_oauth_or_pat>
CHARACTER_SERVICE_TIMEOUT_SECONDS=120
```

Obtain a token via `databricks auth login` / CLI (`DATABRICKS_TOKEN`). OpenAI keys live in the App secret scope — no local `:8003` or `OPENAI_API_KEY` needed.

**Persistence:** `POST /v1/character-jobs` requires form field `project_id`. On completed status poll, Backend downloads assets into object storage + `media_assets`, tracked in `character_normalization_jobs`. Confirm with `POST /v1/projects/{id}/characters/lock` to create an approved `characters` row. Serve files via `GET /v1/projects/{id}/media-assets/{asset_id}`.

### Local `:8003` (optional)

```bash
cd GenAI_Microservice/character
cp .env.example .env   # set OPENAI_API_KEY, APP_ENV=local, empty CHARACTER_GENERATION_JOB_ID
python -m venv .venv && .venv/bin/pip install -e ".[test]"
.venv/bin/uvicorn orpheus_character.api:app --env-file .env --reload --port 8003
```

```bash
CHARACTER_SERVICE_BASE_URL=http://localhost:8003
CHARACTER_SERVICE_TOKEN=   # empty for local
```

Frontend (signed in) calls:

- `POST /v1/character-jobs` (multipart `image`)
- `GET /v1/character-jobs/{job_id}`
- `GET /v1/character-jobs/{job_id}/assets/{source|normalized|angle_grid}`

Clerk Bearer required. Backend proxies to the microservice and rewrites asset URLs.

## Integrating with Media / GenAI (`:8001`)

Backend config:

```bash
MEDIA_SERVICE_BASE_URL=http://localhost:8001
MEDIA_SERVICE_TOKEN=        # optional Bearer
MEDIA_WEBHOOK_SECRET=dev-webhook-secret
```

Outbound: `POST {MEDIA_SERVICE_BASE_URL}/v1/generations`  
Inbound: media service should callback `POST /v1/webhooks/media`.

If `GenAI_Microservice` still only exposes `POST /api/generate`, it does **not** yet match this contract — align that service before end-to-end media generation works.

---

## Smoke test

With the server running, `OPENAI_API_KEY` set, and a Clerk session token:

```bash
export CLERK_SESSION_TOKEN='eyJ...'   # from signed-in Frontend session
chmod +x scripts/curl_e2e.sh
./scripts/curl_e2e.sh
```
Or import `postman/OrpheusAI_Screenplay.postman_collection.json` with `postman/OrpheusAI_Local.postman_environment.json`.

Unit tests:

```bash
pytest
```

---

## Health response

`GET /health` reports overall status plus DB and Redis:

- `healthy` — DB reachable
- `degraded` — app up but DB unavailable (Redis may still be optional)

Each response includes `X-Request-Id`.

# Frontend Integration Guide

Character generation API smoke tests and integration flow for the Databricks-hosted Orpheus Character App.

## Environment

```bash
export APP_URL="https://orpheus-character-dev-7474659656753739.aws.databricksapps.com"
export DATABRICKS_HOST="https://dbc-57c280f1-cc03.cloud.databricks.com"
export DATABRICKS_TOKEN="<your-databricks-token>"
```

> **Security:** Never commit real tokens. Obtain a fresh token via `databricks auth login` or the Databricks CLI, then export it in your shell session only.

---

## 1. Health check

```bash
curl --silent --show-error --fail-with-body \
  -H "Authorization: Bearer ${DATABRICKS_TOKEN}" \
  "${APP_URL}/health" |
  jq
```

### API metadata

```bash
curl --silent --show-error --fail-with-body \
  -H "Authorization: Bearer ${DATABRICKS_TOKEN}" \
  "${APP_URL}/"
```

### OpenAPI specification

```bash
curl --silent --show-error --fail-with-body \
  -H "Authorization: Bearer ${DATABRICKS_TOKEN}" \
  "${APP_URL}/openapi.json" |
  jq
```

---

## 2. Submit a character-generation job

```bash
export IMAGE_PATH="/absolute/path/to/character.jpg"
export IDEMPOTENCY_KEY="frontend-test-$(uuidgen)"

CREATE_RESPONSE="$(
  curl --silent --show-error --fail-with-body \
    -X POST \
    -H "Authorization: Bearer ${DATABRICKS_TOKEN}" \
    -H "Idempotency-Key: ${IDEMPOTENCY_KEY}" \
    -F "image=@${IMAGE_PATH}" \
    "${APP_URL}/v1/character-jobs"
)"

echo "${CREATE_RESPONSE}" | jq

export JOB_ID="$(echo "${CREATE_RESPONSE}" | jq -er '.job_id')"
export RUN_ID="$(echo "${CREATE_RESPONSE}" | jq -er '.run_id')"

echo "JOB_ID=${JOB_ID}"
echo "RUN_ID=${RUN_ID}"
```

**Expected HTTP status:** `202 Accepted`

**Supported inputs:**

| Format | Max size |
|--------|----------|
| PNG, JPEG, WebP | 20 MB |

---

## 3. Check job status

```bash
curl --silent --show-error --fail-with-body \
  -H "Authorization: Bearer ${DATABRICKS_TOKEN}" \
  "${APP_URL}/v1/character-jobs/${JOB_ID}" |
  jq
```

**Possible statuses:**

- `queued`
- `running`
- `completed`
- `completed_with_warnings`
- `failed`
- `cancelled`
- `deleted`

### Continuous polling

```bash
while true; do
  STATUS_RESPONSE="$(
    curl --silent --show-error --fail-with-body \
      -H "Authorization: Bearer ${DATABRICKS_TOKEN}" \
      "${APP_URL}/v1/character-jobs/${JOB_ID}"
  )"

  echo "${STATUS_RESPONSE}" |
    jq '{status, stage, missing_angles, error, costs}'

  JOB_STATUS="$(echo "${STATUS_RESPONSE}" | jq -r '.status')"

  case "${JOB_STATUS}" in
    completed|completed_with_warnings|failed|cancelled|deleted)
      break
      ;;
  esac

  sleep 15
done
```

---

## 4. Retrieve detailed costs

```bash
curl --silent --show-error --fail-with-body \
  -H "Authorization: Bearer ${DATABRICKS_TOKEN}" \
  "${APP_URL}/v1/character-jobs/${JOB_ID}/costs" |
  jq
```

Returns every OpenAI attempt, usage tokens, pricing snapshot, per-call cost, and current Databricks reconciliation state.

---

## 5. Download completed assets

### Retrieve asset URLs

```bash
STATUS_RESPONSE="$(
  curl --silent --show-error --fail-with-body \
    -H "Authorization: Bearer ${DATABRICKS_TOKEN}" \
    "${APP_URL}/v1/character-jobs/${JOB_ID}"
)"

echo "${STATUS_RESPONSE}" | jq '.assets'
```

### Download all three assets

```bash
mkdir -p character-output

for ASSET in source normalized angle_grid; do
  ASSET_URL="$(
    echo "${STATUS_RESPONSE}" |
      jq -er ".assets.${ASSET}.files_api_url"
  )"

  curl --silent --show-error --fail-with-body \
    -H "Authorization: Bearer ${DATABRICKS_TOKEN}" \
    "${ASSET_URL}" \
    --output "character-output/${ASSET}.png"
done
```

### Verify SHA-256 checksums

```bash
for ASSET in source normalized angle_grid; do
  EXPECTED="$(
    echo "${STATUS_RESPONSE}" |
      jq -r ".assets.${ASSET}.sha256"
  )"

  ACTUAL="$(
    shasum -a 256 "character-output/${ASSET}.png" |
      awk '{print $1}'
  )"

  echo "${ASSET}: expected=${EXPECTED} actual=${ACTUAL}"
done
```

> The App’s `/assets/{asset_name}` endpoint is **local-development-only**. Deployed clients must use the returned authenticated `files_api_url`.

---

## 6. Test idempotency

Repeat the original upload with the same key and image:

```bash
curl --silent --show-error --fail-with-body \
  -X POST \
  -H "Authorization: Bearer ${DATABRICKS_TOKEN}" \
  -H "Idempotency-Key: ${IDEMPOTENCY_KEY}" \
  -F "image=@${IMAGE_PATH}" \
  "${APP_URL}/v1/character-jobs" |
  jq
```

The response should contain:

```json
{
  "idempotent_replay": true
}
```

It returns the existing `job_id` and does **not** create additional OpenAI generation spend.

---

## 7. Delete a terminal test job

Permanently deletes that job’s Volume folder and invalidates its asset links. Cost and audit records remain.

```bash
curl --silent --show-error --fail-with-body \
  -X DELETE \
  -H "Authorization: Bearer ${DATABRICKS_TOKEN}" \
  "${APP_URL}/v1/character-jobs/${JOB_ID}" |
  jq
```

---

## Existing read-only smoke job

The frontend developer can test status, costs, and downloads without starting another paid generation:

```bash
export JOB_ID="cd350b5f-5484-42ab-924d-9a831ef7de23"

curl --silent --show-error --fail-with-body \
  -H "Authorization: Bearer ${DATABRICKS_TOKEN}" \
  "${APP_URL}/v1/character-jobs/${JOB_ID}" |
  jq

curl --silent --show-error --fail-with-body \
  -H "Authorization: Bearer ${DATABRICKS_TOKEN}" \
  "${APP_URL}/v1/character-jobs/${JOB_ID}/costs" |
  jq
```

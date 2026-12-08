# Deployed Video API curls

The development App is private and requires a Databricks bearer token.

```bash
export DATABRICKS_PROFILE="orpheus-character-dev"
export DATABRICKS_HOST="https://dbc-57c280f1-cc03.cloud.databricks.com"
export VIDEO_APP_URL="https://orpheus-video-dev-7474659656753739.aws.databricksapps.com"
export VIDEO_ACCESS_TOKEN="$(
  databricks auth token "$DATABRICKS_PROFILE" --output json |
    jq -r '.access_token'
)"
```

For a backend service principal, obtain the token with client credentials
instead:

```bash
export VIDEO_ACCESS_TOKEN="$(
  curl --silent --show-error \
    --user "${DATABRICKS_CLIENT_ID}:${DATABRICKS_CLIENT_SECRET}" \
    --data "grant_type=client_credentials&scope=all-apis" \
    "${DATABRICKS_HOST}/oidc/v1/token" |
    jq -r '.access_token'
)"
```

## Health and OpenAPI

```bash
curl --silent --show-error \
  --header "Authorization: Bearer ${VIDEO_ACCESS_TOKEN}" \
  "${VIDEO_APP_URL}/health" |
  jq

curl --silent --show-error \
  --header "Authorization: Bearer ${VIDEO_ACCESS_TOKEN}" \
  "${VIDEO_APP_URL}/openapi.json" \
  --output /tmp/orpheus-video-openapi.json
```

## Create and poll a job

Set `REQUEST_JSON` to a request containing real, completed character job IDs.
The repository example contains placeholder IDs until they are replaced.

```bash
export REQUEST_JSON="/Users/jovian/Developer/OrpheusAI/GenAI_Microservice/video/examples/old_kind_man_request.json"

curl --silent --show-error \
  --request POST \
  --header "Authorization: Bearer ${VIDEO_ACCESS_TOKEN}" \
  --header "Content-Type: application/json" \
  --header "Idempotency-Key: create-$(uuidgen)" \
  --data-binary "@${REQUEST_JSON}" \
  "${VIDEO_APP_URL}/v1/video-jobs" |
  tee /tmp/orpheus-video-created.json |
  jq

export JOB_ID="$(jq -r '.job_id' /tmp/orpheus-video-created.json)"

curl --silent --show-error \
  --dump-header /tmp/orpheus-video-status.headers \
  --header "Authorization: Bearer ${VIDEO_ACCESS_TOKEN}" \
  "${VIDEO_APP_URL}/v1/video-jobs/${JOB_ID}" |
  tee /tmp/orpheus-video-status.json |
  jq
```

Conditional polling:

```bash
export VIDEO_ETAG="$(
  awk 'tolower($1) == "etag:" {gsub("\r", "", $2); print $2}' \
    /tmp/orpheus-video-status.headers
)"

curl --include --silent --show-error \
  --header "Authorization: Bearer ${VIDEO_ACCESS_TOKEN}" \
  --header "If-None-Match: ${VIDEO_ETAG}" \
  "${VIDEO_APP_URL}/v1/video-jobs/${JOB_ID}"
```

A state that has not changed returns HTTP 304.

## Resume a character-blocked job

```bash
curl --silent --show-error \
  --request POST \
  --header "Authorization: Bearer ${VIDEO_ACCESS_TOKEN}" \
  --header "Idempotency-Key: resume-$(uuidgen)" \
  "${VIDEO_APP_URL}/v1/video-jobs/${JOB_ID}/resume" |
  jq
```

## Revise one boundary image

Use values from the latest polling response.

```bash
export SCENE_ID="scene_1"
export ASSET_ID="scene_1-start"
export EXPECTED_SCENE_VERSION="$(
  jq -r --arg scene "${SCENE_ID}" \
    '.scenes[] | select(.scene_id == $scene) | .scene_version' \
    /tmp/orpheus-video-status.json
)"
export EXPECTED_ASSET_VERSION="$(
  jq -r --arg asset "${ASSET_ID}" \
    '.assets[$asset].current_version' \
    /tmp/orpheus-video-status.json
)"

curl --silent --show-error \
  --request POST \
  --header "Authorization: Bearer ${VIDEO_ACCESS_TOKEN}" \
  --header "Idempotency-Key: revise-$(uuidgen)" \
  --form "instruction=Use warmer late-afternoon light while preserving identity, wardrobe, blocking, and composition." \
  --form "expected_scene_version=${EXPECTED_SCENE_VERSION}" \
  --form "expected_asset_version=${EXPECTED_ASSET_VERSION}" \
  "${VIDEO_APP_URL}/v1/video-jobs/${JOB_ID}/scenes/${SCENE_ID}/assets/${ASSET_ID}/revisions" |
  jq
```

Add an optional reference image with:

```bash
--form "reference_image=@/absolute/path/reference.png;type=image/png"
```

## Upload final scene audio

The audio duration must match the scene duration within 250 ms.

```bash
export AUDIO_FILE="/absolute/path/scene-1.wav"

curl --silent --show-error \
  --request POST \
  --header "Authorization: Bearer ${VIDEO_ACCESS_TOKEN}" \
  --header "Idempotency-Key: audio-$(uuidgen)" \
  --form "audio=@${AUDIO_FILE};type=audio/wav" \
  "${VIDEO_APP_URL}/v1/video-jobs/${JOB_ID}/scenes/${SCENE_ID}/audio" |
  jq
```

## Approve the exact current scene snapshot

Refresh the job before approval, then derive the body from that response. This
includes every current boundary checksum and the current audio version, if any.

```bash
curl --silent --show-error \
  --header "Authorization: Bearer ${VIDEO_ACCESS_TOKEN}" \
  "${VIDEO_APP_URL}/v1/video-jobs/${JOB_ID}" \
  --output /tmp/orpheus-video-status.json

jq --compact-output --arg scene "${SCENE_ID}" '
  . as $job
  | ($job.scenes[] | select(.scene_id == $scene)) as $scene_record
  | {
      scene_version: $scene_record.scene_version,
      assets: [
        $scene_record.asset_ids[] as $asset_id
        | $job.assets[$asset_id] as $asset
        | (
            $asset.versions[]
            | select(.version == $asset.current_version)
          ) as $version
        | {
            asset_id: $asset_id,
            version: $version.version,
            sha256: $version.sha256
          }
      ],
      audio_version: (
        if $scene_record.audio_asset_id == null
        then null
        else $job.assets[$scene_record.audio_asset_id].current_version
        end
      )
    }
' /tmp/orpheus-video-status.json \
  > /tmp/orpheus-video-approval.json

curl --silent --show-error \
  --request POST \
  --header "Authorization: Bearer ${VIDEO_ACCESS_TOKEN}" \
  --header "Content-Type: application/json" \
  --header "X-Orpheus-Actor-Id: frontend-user-id" \
  --header "Idempotency-Key: approve-$(uuidgen)" \
  --data-binary @/tmp/orpheus-video-approval.json \
  "${VIDEO_APP_URL}/v1/video-jobs/${JOB_ID}/scenes/${SCENE_ID}/approve" |
  jq
```

With the currently configured Gemini project, approval queues Lakeflow but Veo
returns `gemini_access_denied`. Use a Veo-enabled project before expecting an
MP4.

## Retry a critic-rejected scene

This route is valid only when the scene is in `needs_attention`.

```bash
curl --silent --show-error \
  --request POST \
  --header "Authorization: Bearer ${VIDEO_ACCESS_TOKEN}" \
  --header "Content-Type: application/json" \
  --header "Idempotency-Key: video-retry-$(uuidgen)" \
  --data '{"instruction":"Keep both faces on-model and hold the final composition for the last second."}' \
  "${VIDEO_APP_URL}/v1/video-jobs/${JOB_ID}/scenes/${SCENE_ID}/video/retry" |
  jq
```

## Stream or download an asset

```bash
export ASSET_URL="$(
  jq -r --arg asset "${ASSET_ID}" '
    .assets[$asset] as $record
    | $record.versions[]
    | select(.version == $record.current_version)
    | .content_url
  ' /tmp/orpheus-video-status.json
)"

curl --silent --show-error \
  --header "Authorization: Bearer ${VIDEO_ACCESS_TOKEN}" \
  --header "Range: bytes=0-1023" \
  "${VIDEO_APP_URL}${ASSET_URL}" \
  --output /tmp/orpheus-asset-first-1024-bytes.bin

curl --silent --show-error \
  --header "Authorization: Bearer ${VIDEO_ACCESS_TOKEN}" \
  "${VIDEO_APP_URL}${ASSET_URL}" \
  --output "/tmp/${ASSET_ID}"
```

## Cancel a job

```bash
curl --silent --show-error \
  --request POST \
  --header "Authorization: Bearer ${VIDEO_ACCESS_TOKEN}" \
  --header "Idempotency-Key: cancel-$(uuidgen)" \
  "${VIDEO_APP_URL}/v1/video-jobs/${JOB_ID}/cancel" |
  jq
```

Remove the user token from the shell when finished:

```bash
unset VIDEO_ACCESS_TOKEN
```

# Orpheus Audio

This service implements the backend's existing `POST /api/audio/render` and
scoped `/out/...` asset contract with ElevenLabs Text to Dialogue and Music.
It produces a dialogue-forward final mix plus deterministic SRT timing and a
cue sheet for cinematic shorts.

Copy `.env.example` to an ignored `.env`, install the package, and run:

```bash
uv pip install -e .
set -a
source .env
set +a
orpheus-audio
```

The service requires `ffmpeg` and `ffprobe`. Keep `ELEVENLABS_API_KEY` inside
this service only. The Orpheus backend receives `AUDIO_SERVICE_TOKEN`, never the
provider key.

`ELEVENLABS_VOICE_MAP_JSON` is the production voice lock. Map approved fictional
character names to licensed or generated ElevenLabs voice IDs. Voice cloning is
outside this service and must not be used without documented consent.

## Databricks deployment

After rotating the provider key, validate the bundle with the existing backend
and deployment service-principal application IDs plus the Audio App's
application ID:

```bash
databricks bundle validate --strict -t dev \
  --var trusted_backend_service_principal_name=<backend-application-id> \
  --var deployment_service_principal_name=<deployer-application-id> \
  --var app_service_principal_name=<audio-app-application-id>
```

Store `elevenlabs_api_key` and a random `audio_service_token` in the generated
`orpheus_audio_secrets` scope, then deploy. The backend receives only the
internal token and the private Audio App URL.

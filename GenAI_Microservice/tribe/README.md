# Orpheus TRIBE Neural Critic

RunPod-hosted TRIBE v2 video analysis for an Orpheus generator/critic loop.
The service predicts brain-response signals from a video, turns them into an
experimental engagement proxy, locates weak time windows, and returns
generator-ready revision instructions.

## What this service does

- Accepts an uploaded video or a signed HTTPS video URL.
- Validates videos up to 60 seconds.
- Normalizes a video once, runs one full-video TRIBE pass, and scores its
  timeline as six 10-second windows.
- Uses A40-native BF16 inference and batches three V-JEPA clips per GPU step by
  default, with automatic CUDA out-of-memory fallback to a smaller batch.
- Loads TRIBE/V-JEPA once and serializes GPU jobs through one worker.
- Returns an asynchronous job ID immediately.
- Produces a 0–1 `overall_score`, a 0–100 `engagement_score`, dimension
  scores, a timeline, timestamped issues, and a `retry_prompt`.
- Persists jobs under `/workspace/tribe-data` and model caches under
  `/workspace/tribe-cache`.

The API is asynchronous because GPU inference may exceed RunPod's HTTP proxy
timeout:

```text
POST video → 202 job ID → GET job until complete → consume retry_prompt
```

## Important interpretation

TRIBE predicts fMRI-like cortical responses for an average subject. It does
not directly measure whether a generated character kept the right identity,
whether dialogue is correct, or whether a real audience will like the video.

The default absolute score is explicitly marked `experimental_default`.
Until calibration is fitted on held-out videos and real outcome labels:

- use the weakest-window ranking and direction of change as the strongest
  signals;
- treat the absolute score as a hackathon proxy;
- keep the existing visual/identity critic;
- combine visual correctness and TRIBE engagement rather than replacing one
  with the other.

TRIBE code and weights are CC-BY-NC-4.0. The hackathon/demo use must be
non-commercial and include attribution. Obtain separate permission before a
commercial Pocket FM deployment.

## API contract

### Create a job by uploading a video

```bash
curl -X POST "$TRIBE_URL/v1/critic/jobs" \
  -H "X-API-Key: $TRIBE_API_KEY" \
  -F "video=@scene.mp4;type=video/mp4" \
  -F "metadata_json=<examples/metadata.json"
```

Response:

```json
{
  "job_id": "45b50875bf7b44b1bd6d20b454380a31",
  "status": "queued",
  "status_url": "/v1/critic/jobs/45b50875bf7b44b1bd6d20b454380a31",
  "result_url": "/v1/critic/jobs/45b50875bf7b44b1bd6d20b454380a31/result"
}
```

`metadata_json` is optional. Supplying shot boundaries lets the response map a
weak time window back to the generator's `shot_id`.

### Create a job from signed storage

This is preferable when the Orpheus service already stores videos in S3, R2,
GCS, or another object store:

```bash
curl -X POST "$TRIBE_URL/v1/critic/jobs/from-url" \
  -H "X-API-Key: $TRIBE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "video_url": "https://storage.example/signed/video.mp4?...",
    "metadata": {
      "project_id": "hackathon-demo",
      "scene_id": "scene-01",
      "attempt": 1
    }
  }'
```

### Poll the job

```bash
curl \
  -H "X-API-Key: $TRIBE_API_KEY" \
  "$TRIBE_URL/v1/critic/jobs/$JOB_ID"
```

Or use the included client, which submits and polls automatically:

```bash
python scripts/submit_video.py \
  "$TRIBE_URL" \
  scene.mp4 \
  --api-key "$TRIBE_API_KEY" \
  --metadata examples/metadata.json \
  --output critic-result.json
```

### Result shape

The completed job includes:

```json
{
  "passed": false,
  "overall_score": 0.51,
  "engagement_score": 51,
  "dimensions": {
    "visual_engagement": {
      "score": 0.62,
      "raw_mean_activation": 0.12,
      "trend": -0.08,
      "interpretation": "Predicted response in visual cortical regions."
    },
    "attention_control": {
      "score": 0.47,
      "raw_mean_activation": -0.03,
      "trend": -0.1,
      "interpretation": "Predicted recruitment of attention and control regions."
    }
  },
  "timeline": [
    {
      "index": 4,
      "start_seconds": 40,
      "end_seconds": 50,
      "score": 0.36,
      "shot_id": "shot-05",
      "dominant_dimension": "visual_engagement",
      "weakest_dimension": "attention_control"
    }
  ],
  "issues": [
    {
      "code": "weak_engagement_window",
      "severity": "warning",
      "shot_id": "shot-05",
      "timestamp_seconds": 40,
      "end_seconds": 50,
      "message": "The 40.0–50.0s window is the weakest predicted engagement segment.",
      "correction": "Revise 40.0–50.0s with one clearer focal action..."
    }
  ],
  "retry_prompt": "Revise only the identified weak portions...",
  "generator_feedback": {
    "decision": "revise",
    "retry_prompt": "Revise only the identified weak portions...",
    "revision_targets": [],
    "preserve": []
  },
  "calibration": {
    "mode": "experimental_default",
    "confidence": "low"
  }
}
```

The full OpenAPI documentation is available at `/docs`.

## Recommended Orpheus integration

Keep the current visual critic as the authority for identity, anchors,
continuity, action fidelity, camera fidelity, and dialogue. Use TRIBE for
engagement and pacing:

```python
visual_report = await visual_critic(...)
tribe_report = await tribe_critic(...)

passed = visual_report.passed and tribe_report["passed"]
correction = "\n\n".join(
    value
    for value in (
        visual_report.retry_prompt,
        tribe_report["generator_feedback"]["retry_prompt"],
    )
    if value
)
```

For a first hackathon weighting, display the two scores separately. If one
combined UI score is unavoidable, use 70% visual critic and 30% TRIBE, and
label the latter as experimental.

## Deploy to the existing RunPod A40 Pod

### 1. Confirm Pod configuration

The Pod should have:

- A40 GPU.
- At least 50 GB persistent `/workspace` storage; 100 GB is safer.
- SSH terminal access enabled.
- TCP port 22 exposed for SSH/SCP.
- HTTP port `8000` exposed for the API.

If port 8000 was not exposed when the Pod was created, update the Pod/template
network configuration before relying on the public proxy URL.

RunPod exposes the API as:

```text
https://POD_ID-8000.proxy.runpod.net
```

### 2. Copy this directory from the Mac

Use the public IP and external SSH port shown under **Connect → SSH over
exposed TCP**:

```bash
rsync -aFz --delete \
  -e "ssh -i ~/.ssh/id_ed25519 -p RUNPOD_SSH_PORT" \
  /Users/jovian/Developer/OrpheusAI/GenAI_Microservice/tribe/ \
  root@RUNPOD_PUBLIC_IP:/workspace/tribe/
```

Do not use `--delete` after placing uncommitted data inside
`/workspace/tribe`; caches and jobs live outside that directory by default.

### 3. Bootstrap the GPU environment

SSH into the Pod using the exact command supplied by RunPod, then:

```bash
cd /workspace/tribe
bash scripts/bootstrap_runpod.sh
```

The selected RunPod template contains PyTorch 2.4. TRIBE currently requires
PyTorch 2.5.1–2.6.x, so the bootstrap creates an isolated persistent virtual
environment and installs PyTorch 2.6 with CUDA 12.4. The isolation also keeps
the template's incompatible `torchaudio` wheel out of this video-only service.

### 4. Configure the service

```bash
cd /workspace/tribe
cp .env.example .env
openssl rand -hex 32
nano .env
```

Paste the generated secret into `TRIBE_API_KEY`. Do not place this secret in
Git or frontend JavaScript.

### 5. Warm the model and verify the A40

```bash
source /workspace/venvs/tribe/bin/activate
cd /workspace/tribe
python scripts/warmup.py
```

The first run downloads the TRIBE and V-JEPA weights plus the fsaverage/HCP
assets. They remain in `/workspace/tribe-cache`. A successful run prints the
GPU name and `"status": "ready"`.

### 6. Start the API

Run it in `tmux` so it survives an SSH disconnect:

```bash
tmux new -s tribe
cd /workspace/tribe
bash scripts/start.sh
```

Detach with `Ctrl-B`, then `D`. Reconnect later with:

```bash
tmux attach -t tribe
```

Only one Uvicorn worker is allowed. Multiple workers would load multiple model
copies onto the same GPU and likely exhaust VRAM.

`TRIBE_VIDEO_BATCH_SIZE=3` is tuned conservatively for an A40. Increase it only
after measuring peak VRAM, or lower it if the Pod shares its GPU with another
workload. `TRIBE_VIDEO_PRECISION=bf16` is the A40 performance default; use
`fp32` only when comparing numerical output against the upstream reference.

### 7. Verify

The liveness endpoint responds immediately:

```bash
curl "https://POD_ID-8000.proxy.runpod.net/health/live"
```

Readiness returns HTTP 503 while model weights load and HTTP 200 when ready:

```bash
curl -i "https://POD_ID-8000.proxy.runpod.net/health/ready"
```

Then submit a real video with `scripts/submit_video.py`.

## Docker deployment

The `Dockerfile` uses the same RunPod PyTorch/CUDA template and upgrades its
PyTorch version. Build it in an external registry and configure a RunPod
template with:

- container port `8000/http`;
- `/workspace` persistent storage;
- `TRIBE_API_KEY` as a secret environment variable;
- the default command from the image.

Weights are intentionally not embedded in the image. They are cached on the
persistent volume during first startup.

## Calibration

`calibration.example.json` documents the scoring parameters. After collecting
labelled reference videos:

1. Run TRIBE on the reference set.
2. Estimate per-dimension centers and scales on a training split.
3. Select weights and the pass threshold using outcome labels.
4. Validate once on a separate held-out split.
5. Copy the fitted JSON onto the Pod and set:

```bash
TRIBE_CALIBRATION_PATH=/workspace/tribe/calibration.json
```

The response then reports `calibration.mode = "calibrated"`.

## Local validation

The unit tests use a fake inference engine and do not download TRIBE:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e '.[test]'
ruff check .
pytest
```

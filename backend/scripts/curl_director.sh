#!/usr/bin/env bash
# Smoke-test AI Director: vision → scene review → regenerate → recalibrate
set -euo pipefail

BASE="${BASE:-http://localhost:8000}"
USER_ID="${USER_ID:-11111111-1111-1111-1111-111111111111}"
PROJECT_ID="${1:?usage: $0 <project_id> [scene_id]}"
SCENE_ID="${2:-}"

hdr=(-H "X-User-Id: $USER_ID" -H "Content-Type: application/json")

echo "== Establish creative vision =="
curl -sS "${hdr[@]}" -X POST "$BASE/v1/projects/$PROJECT_ID/director/vision" | tee /tmp/orpheus_vision.json | head -c 800
echo

if [[ -z "$SCENE_ID" ]]; then
  SCENE_ID=$(curl -sS "${hdr[@]}" "$BASE/v1/projects/$PROJECT_ID/scenes" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d[0]['id'] if d else '')")
fi
if [[ -z "$SCENE_ID" ]]; then
  echo "No scenes found — plan scenes first." >&2
  exit 1
fi
echo "Using scene_id=$SCENE_ID"

echo "== Director review (mock/OpenAI) =="
REVIEW=$(curl -sS "${hdr[@]}" -X POST "$BASE/v1/projects/$PROJECT_ID/scenes/$SCENE_ID/review" \
  -d '{
    "generation_version": 1,
    "asset_urls": ["https://example.com/scene_audio.wav", "https://example.com/scene_video.mp4"],
    "transcript": [{"start": 0.0, "end": 4.2, "speaker": "Old Man", "text": "Come closer, child."}],
    "technical_metrics": {
      "loudness_lufs": -16.2,
      "peak_db": -1.1,
      "clipping_detected": false,
      "sync_score": 0.91,
      "hard_technical_failure": false
    },
    "notes": "First pass review for audio/visual quality"
  }')
echo "$REVIEW" | tee /tmp/orpheus_review.json | python3 -m json.tool | head -n 60

REVIEW_ID=$(echo "$REVIEW" | python3 -c "import sys,json; print(json.load(sys.stdin)['review']['id'])")
APPROVED=$(echo "$REVIEW" | python3 -c "import sys,json; print(json.load(sys.stdin)['review']['approved'])")
echo "review_id=$REVIEW_ID approved=$APPROVED"

if [[ "$APPROVED" != "True" ]]; then
  echo "== Regenerate from director corrections =="
  curl -sS "${hdr[@]}" -X POST "$BASE/v1/projects/$PROJECT_ID/scenes/$SCENE_ID/regenerate" \
    -d "{\"review_id\": \"$REVIEW_ID\", \"preserve\": [\"character wardrobe\"]}" \
    | tee /tmp/orpheus_regen.json | python3 -m json.tool | head -n 40

  echo "== Recalibrate after revision =="
  curl -sS "${hdr[@]}" -X POST "$BASE/v1/projects/$PROJECT_ID/scenes/$SCENE_ID/recalibrate" \
    -d "{
      \"previous_review_id\": \"$REVIEW_ID\",
      \"generation_version\": 2,
      \"asset_urls\": [\"https://example.com/scene_audio_v2.wav\", \"https://example.com/scene_video_v2.mp4\"],
      \"technical_metrics\": {
        \"loudness_lufs\": -15.8,
        \"clipping_detected\": false,
        \"sync_score\": 0.95,
        \"hard_technical_failure\": false
      }
    }" | tee /tmp/orpheus_recal.json | python3 -m json.tool | head -n 50
fi

echo "Done."

#!/usr/bin/env bash
# OrpheusAI Backend — full curl smoke / e2e set
# Prerequisites: backend running on :8000, OPENAI_API_KEY set in Backend/.env
# Usage:
#   chmod +x Backend/scripts/curl_e2e.sh
#   ./Backend/scripts/curl_e2e.sh
#
# Or copy-paste section by section from below.

set -euo pipefail

BASE="${BASE:-http://localhost:8000}"
# Obtain a short-lived Clerk session JWT from the Frontend (browser DevTools →
# Application / Network, or Clerk Dashboard) after signing in.
TOKEN="${CLERK_SESSION_TOKEN:?Set CLERK_SESSION_TOKEN to a Clerk session JWT}"
HDR=(-H "Content-Type: application/json" -H "Authorization: Bearer $TOKEN")

echo "========== 0) Health =========="
curl -s "$BASE/health" | jq
curl -s "$BASE/" | jq

echo ""
echo "========== 0b) Auth me =========="
curl -s "$BASE/v1/auth/me" "${HDR[@]}" | jq

echo ""
echo "========== 1) Create project =========="
PROJECT_JSON=$(curl -s -X POST "$BASE/v1/projects" "${HDR[@]}" -d '{
  "title": "Maya and the Tomorrow Radio",
  "source_language": "en",
  "target_languages": ["en"],
  "genre": "mystery",
  "target_audience": "young adult",
  "target_duration_seconds": 180,
  "output_formats": ["audio"]
}')
echo "$PROJECT_JSON" | jq
PROJECT_ID=$(echo "$PROJECT_JSON" | jq -r '.id')
echo "PROJECT_ID=$PROJECT_ID"

echo ""
echo "========== 2) Add story text =========="
curl -s -X POST "$BASE/v1/projects/$PROJECT_ID/sources" "${HDR[@]}" -d '{
  "text": "In a quiet coastal town, Maya discovers an old radio that plays tomorrow'\''s news. At first she thinks it is a prank. Then the radio predicts a storm that hits exactly as forecast. When it warns that her best friend Leo will disappear at midnight, Maya races against time to change fate — and learns the radio only works for people willing to rewrite their own story."
}' | jq

echo ""
echo "========== 3) List sources =========="
curl -s "$BASE/v1/projects/$PROJECT_ID/sources" \
  "${HDR[@]}" | jq

echo ""
echo "========== 4) Get project + status =========="
curl -s "$BASE/v1/projects/$PROJECT_ID" "${HDR[@]}" | jq
curl -s "$BASE/v1/projects/$PROJECT_ID/status" "${HDR[@]}" | jq

echo ""
echo "========== 5) Performance tag vocabulary =========="
curl -s "$BASE/v1/projects/$PROJECT_ID/screenplay/tags" \
  "${HDR[@]}" | jq

echo ""
echo "========== 6) Analyze script (OpenAI) =========="
echo "(this can take 30–90s over Lakebase + LLM)"
curl -s -X POST "$BASE/v1/projects/$PROJECT_ID/screenplay/analyze" \
  "${HDR[@]}" | jq

echo ""
echo "========== 7) Get analysis =========="
curl -s "$BASE/v1/projects/$PROJECT_ID/screenplay/analysis" \
  "${HDR[@]}" | jq

echo ""
echo "========== 8) Generate screenplay (OpenAI) =========="
echo "(this can take 1–3 minutes)"
curl -s -X POST "$BASE/v1/projects/$PROJECT_ID/screenplay/generate" \
  "${HDR[@]}" | jq

echo ""
echo "========== 9) Get latest screenplay =========="
curl -s "$BASE/v1/projects/$PROJECT_ID/screenplay" \
  "${HDR[@]}" | jq

echo ""
echo "========== 10) Tweak screenplay (OpenAI) =========="
curl -s -X POST "$BASE/v1/projects/$PROJECT_ID/screenplay/tweak" "${HDR[@]}" -d '{
  "instruction": "Make Scene 1 more suspenseful and increase emotional intensity.",
  "preserve": ["ending", "character names"]
}' | jq

echo ""
echo "========== 11) Approve screenplay =========="
curl -s -X POST "$BASE/v1/projects/$PROJECT_ID/screenplay/approve" \
  "${HDR[@]}" | jq

echo ""
echo "========== 12) Plan scenes =========="
curl -s -X POST "$BASE/v1/projects/$PROJECT_ID/scenes/plan" \
  "${HDR[@]}" | jq

echo ""
echo "========== 13) List scenes =========="
SCENES_JSON=$(curl -s "$BASE/v1/projects/$PROJECT_ID/scenes" "${HDR[@]}")
echo "$SCENES_JSON" | jq
SCENE_ID=$(echo "$SCENES_JSON" | jq -r '.[0].id // .[0].scene_id // empty')
echo "SCENE_ID=${SCENE_ID:-none}"

if [[ -n "${SCENE_ID}" && "${SCENE_ID}" != "null" ]]; then
  echo ""
  echo "========== 14) Get one scene =========="
  curl -s "$BASE/v1/projects/$PROJECT_ID/scenes/$SCENE_ID" \
    "${HDR[@]}" | jq

  echo ""
  echo "========== 15) Generate media for scene (needs GenAI on :8001) =========="
  curl -s -X POST "$BASE/v1/projects/$PROJECT_ID/scenes/$SCENE_ID/generate" "${HDR[@]}" -d '{
    "job_types": ["narration"]
  }' | jq || true

  echo ""
  echo "========== 16) Approve scene =========="
  curl -s -X POST "$BASE/v1/projects/$PROJECT_ID/scenes/$SCENE_ID/approve" \
    "${HDR[@]}" | jq
fi

echo ""
echo "========== 17) List characters =========="
curl -s "$BASE/v1/projects/$PROJECT_ID/characters" \
  "${HDR[@]}" | jq

echo ""
echo "========== 18) List reviews =========="
curl -s "$BASE/v1/projects/$PROJECT_ID/reviews" \
  "${HDR[@]}" | jq

echo ""
echo "========== 19) Final status =========="
curl -s "$BASE/v1/projects/$PROJECT_ID/status" "${HDR[@]}" | jq

echo ""
echo "========== DONE =========="
echo "PROJECT_ID=$PROJECT_ID"
echo "Docs: $BASE/docs"

#!/usr/bin/env bash
# Full curl flow for: The Old Kind Man in the Forest
# Requires: backend on :8000, OPENAI_API_KEY in .env
set -euo pipefail

BASE="${BASE:-http://localhost:8000}"
USER_ID="${USER_ID:-11111111-1111-1111-1111-111111111111}"
STORY_FILE="/Users/soumikbaksi/Desktop/OrpheusAI/Backend/scripts/stories/the_old_kind_man_in_the_forest.txt"
HDR=(-H "Content-Type: application/json" -H "X-User-Id: $USER_ID")

echo "========== 0) Health =========="
curl -s "$BASE/health" | jq

echo ""
echo "========== 1) Create project =========="
PROJECT_JSON=$(curl -s -X POST "$BASE/v1/projects" "${HDR[@]}" -d '{
  "title": "The Old Kind Man in the Forest",
  "source_language": "en",
  "target_languages": ["en"],
  "genre": "thriller",
  "target_audience": "general",
  "target_duration_seconds": 600,
  "output_formats": ["audio"]
}')
echo "$PROJECT_JSON" | jq
PROJECT_ID=$(echo "$PROJECT_JSON" | jq -r '.id')
echo "PROJECT_ID=$PROJECT_ID"

echo ""
echo "========== 2) Upload story (.txt extracted from your docx) =========="
curl -s -X POST "$BASE/v1/projects/$PROJECT_ID/sources/upload" \
  -H "X-User-Id: $USER_ID" \
  -F "file=@$STORY_FILE;type=text/plain" | jq

echo ""
echo "========== 3) Status =========="
curl -s "$BASE/v1/projects/$PROJECT_ID/status" -H "X-User-Id: $USER_ID" | jq

echo ""
echo "========== 4) Analyze (OpenAI — may take 30–90s) =========="
curl -s -X POST "$BASE/v1/projects/$PROJECT_ID/screenplay/analyze" \
  -H "X-User-Id: $USER_ID" | jq

echo ""
echo "========== 5) Generate screenplay (OpenAI — may take 1–3 min) =========="
curl -s -X POST "$BASE/v1/projects/$PROJECT_ID/screenplay/generate" \
  -H "X-User-Id: $USER_ID" | jq

echo ""
echo "========== 6) Get screenplay =========="
curl -s "$BASE/v1/projects/$PROJECT_ID/screenplay" -H "X-User-Id: $USER_ID" | jq

echo ""
echo "========== 7) Optional tweak =========="
curl -s -X POST "$BASE/v1/projects/$PROJECT_ID/screenplay/tweak" "${HDR[@]}" -d '{
  "instruction": "Heighten suspense on the forest road and keep the emotional focus on Rahul learning about his mother.",
  "preserve": ["character names", "core plot"]
}' | jq

echo ""
echo "========== 8) Approve =========="
curl -s -X POST "$BASE/v1/projects/$PROJECT_ID/screenplay/approve" \
  -H "X-User-Id: $USER_ID" | jq

echo ""
echo "========== 9) Plan scenes =========="
curl -s -X POST "$BASE/v1/projects/$PROJECT_ID/scenes/plan" \
  -H "X-User-Id: $USER_ID" | jq

echo ""
echo "========== 10) List scenes =========="
SCENES=$(curl -s "$BASE/v1/projects/$PROJECT_ID/scenes" -H "X-User-Id: $USER_ID")
echo "$SCENES" | jq
SCENE_ID=$(echo "$SCENES" | jq -r '.[0].id // .[0].scene_id // empty')

if [[ -n "${SCENE_ID}" && "${SCENE_ID}" != "null" ]]; then
  echo ""
  echo "========== 11) Get first scene ($SCENE_ID) =========="
  curl -s "$BASE/v1/projects/$PROJECT_ID/scenes/$SCENE_ID" -H "X-User-Id: $USER_ID" | jq
fi

echo ""
echo "========== DONE =========="
echo "PROJECT_ID=$PROJECT_ID"
echo "Docs: $BASE/docs"

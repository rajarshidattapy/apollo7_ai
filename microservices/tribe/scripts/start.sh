#!/usr/bin/env bash
set -euo pipefail

service_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
venv_dir="${TRIBE_VENV_DIR:-/workspace/venvs/tribe}"

cd "$service_dir"
if [[ -f .env ]]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi
if [[ -x "$venv_dir/bin/python" ]]; then
  python_bin="$venv_dir/bin/python"
else
  python_bin="$(command -v python3)"
fi
if [[ "${UVICORN_WORKERS:-1}" != "1" ]]; then
  echo "UVICORN_WORKERS must be 1; multiple workers duplicate the GPU model." >&2
  exit 2
fi
log_level="$(
  printf '%s' "${TRIBE_LOG_LEVEL:-INFO}" | tr '[:upper:]' '[:lower:]'
)"

exec "$python_bin" -m uvicorn tribe_service.main:app \
  --host "${HOST:-0.0.0.0}" \
  --port "${PORT:-8000}" \
  --workers 1 \
  --log-level "$log_level"

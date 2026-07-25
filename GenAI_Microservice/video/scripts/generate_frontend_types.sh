#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
service_dir="$(cd -- "${script_dir}/.." && pwd)"

npx --yes openapi-typescript@7.13.0 \
  "${service_dir}/openapi.json" \
  --output "${service_dir}/frontend/video-openapi.d.ts"

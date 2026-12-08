#!/usr/bin/env bash
set -euo pipefail

service_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
venv_dir="${TRIBE_VENV_DIR:-/workspace/venvs/tribe}"

apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y \
  ffmpeg git libgl1 libglib2.0-0 libsndfile1 python3-venv
rm -rf /var/lib/apt/lists/*

mkdir -p "$(dirname "$venv_dir")" /workspace/tribe-cache /workspace/tribe-data
python3 -m venv "$venv_dir"
source "$venv_dir/bin/activate"

python -m pip install --upgrade pip setuptools wheel
python -m pip install --upgrade \
  --index-url https://download.pytorch.org/whl/cu124 \
  torch==2.6.0 torchvision==0.21.0
python -m pip install -r "$service_dir/requirements-gpu.txt"
python -m pip install --no-deps -e "$service_dir"

python - <<'PY'
import torch

print(f"torch={torch.__version__}")
print(f"cuda_available={torch.cuda.is_available()}")
if not torch.cuda.is_available():
    raise SystemExit("CUDA is not available inside the Pod")
print(f"gpu={torch.cuda.get_device_name(0)}")
print(f"vram_gib={torch.cuda.get_device_properties(0).total_memory / 1024**3:.1f}")
PY

echo
echo "Bootstrap complete."
echo "Next:"
echo "  cp .env.example .env"
echo "  edit .env and set TRIBE_API_KEY"
echo "  python scripts/warmup.py"
echo "  bash scripts/start.sh"

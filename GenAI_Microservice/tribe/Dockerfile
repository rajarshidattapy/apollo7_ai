FROM runpod/pytorch:2.4.0-py3.11-cuda12.4.1-devel-ubuntu22.04

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/workspace/tribe-cache/huggingface \
    MNE_DATA=/workspace/tribe-cache/mne \
    TRIBE_CACHE_DIR=/workspace/tribe-cache \
    TRIBE_DATA_DIR=/workspace/tribe-data \
    TRIBE_DEVICE=cuda \
    TRIBE_REQUIRE_CUDA=true \
    PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
    UVICORN_WORKERS=1 \
    PORT=8000

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        curl \
        ffmpeg \
        git \
        libgl1 \
        libglib2.0-0 \
        libsndfile1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements-gpu.txt pyproject.toml README.md ./

# TRIBE currently supports torch >=2.5.1,<2.7. Remove the template's
# incompatible torchaudio build because this service uses video only.
RUN python -m pip install --upgrade pip setuptools wheel \
    && python -m pip uninstall -y torchaudio \
    && python -m pip install --upgrade \
        --index-url https://download.pytorch.org/whl/cu124 \
        torch==2.6.0 torchvision==0.21.0 \
    && python -m pip install -r requirements-gpu.txt

COPY src ./src
COPY scripts ./scripts
COPY calibration.example.json ./
RUN python -m pip install --no-deps .

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10m --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/health/live || exit 1

CMD ["bash", "scripts/start.sh"]

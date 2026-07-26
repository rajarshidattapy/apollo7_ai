from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _bool_env(name: str, default: bool) -> bool:
    value = _env(name)
    if not value:
        return default
    if value.lower() in {"1", "true", "yes", "on"}:
        return True
    if value.lower() in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"{name} must be true or false")


@dataclass(frozen=True)
class Settings:
    api_key: str
    model_name: str
    device: str
    require_cuda: bool
    data_dir: Path
    cache_dir: Path
    max_video_seconds: float
    max_upload_bytes: int
    clip_seconds: float
    fps: int
    pass_threshold: float
    calibration_path: Path | None
    log_level: str
    video_batch_size: int = 3
    video_precision: str = "bf16"

    @classmethod
    def from_env(cls) -> Settings:
        calibration = _env("TRIBE_CALIBRATION_PATH")
        settings = cls(
            api_key=_env("TRIBE_API_KEY"),
            model_name=_env("TRIBE_MODEL_NAME", "facebook/tribev2"),
            device=_env("TRIBE_DEVICE", "cuda"),
            require_cuda=_bool_env("TRIBE_REQUIRE_CUDA", True),
            data_dir=Path(_env("TRIBE_DATA_DIR", "/workspace/tribe-data")).expanduser(),
            cache_dir=Path(
                _env("TRIBE_CACHE_DIR", "/workspace/tribe-cache")
            ).expanduser(),
            max_video_seconds=float(_env("TRIBE_MAX_VIDEO_SECONDS", "60")),
            max_upload_bytes=int(
                _env("TRIBE_MAX_UPLOAD_BYTES", str(300 * 1024 * 1024))
            ),
            clip_seconds=float(_env("TRIBE_CLIP_SECONDS", "10")),
            fps=int(_env("TRIBE_FPS", "10")),
            pass_threshold=float(_env("TRIBE_PASS_THRESHOLD", "0.58")),
            calibration_path=Path(calibration).expanduser() if calibration else None,
            log_level=_env("TRIBE_LOG_LEVEL", "INFO").upper(),
            video_batch_size=int(_env("TRIBE_VIDEO_BATCH_SIZE", "3")),
            video_precision=_env("TRIBE_VIDEO_PRECISION", "bf16").lower(),
        )
        settings.validate()
        return settings

    def validate(self) -> None:
        if not self.api_key:
            raise ValueError(
                "TRIBE_API_KEY is required; generate one with `openssl rand -hex 32`"
            )
        if self.max_video_seconds <= 0:
            raise ValueError("TRIBE_MAX_VIDEO_SECONDS must be positive")
        if self.max_upload_bytes <= 0:
            raise ValueError("TRIBE_MAX_UPLOAD_BYTES must be positive")
        if self.clip_seconds <= 0:
            raise ValueError("TRIBE_CLIP_SECONDS must be positive")
        if self.fps <= 0:
            raise ValueError("TRIBE_FPS must be positive")
        if self.video_batch_size <= 0:
            raise ValueError("TRIBE_VIDEO_BATCH_SIZE must be positive")
        if self.video_precision not in {"bf16", "fp16", "fp32"}:
            raise ValueError("TRIBE_VIDEO_PRECISION must be bf16, fp16, or fp32")
        if not 0 <= self.pass_threshold <= 1:
            raise ValueError("TRIBE_PASS_THRESHOLD must be between 0 and 1")

    @property
    def jobs_dir(self) -> Path:
        return self.data_dir / "jobs"

    @property
    def mne_dir(self) -> Path:
        return self.cache_dir / "mne"

    @property
    def model_cache_dir(self) -> Path:
        return self.cache_dir / "models"

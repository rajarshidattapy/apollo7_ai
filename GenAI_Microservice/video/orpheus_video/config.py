from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _optional_int(name: str) -> int | None:
    value = _env(name)
    return int(value) if value else None


def _table_from_volume(volume: str, table: str) -> str:
    parts = Path(volume).parts
    if len(parts) >= 5 and parts[1] == "Volumes":
        return f"{parts[2]}.{parts[3]}.{table}"
    return ""


@dataclass(frozen=True)
class Settings:
    app_env: str
    databricks_host: str
    volume_root: Path
    preprocessing_job_id: int | None
    scene_video_job_id: int | None
    assembly_job_id: int | None
    character_service_url: str
    character_service_app_name: str
    openai_model: str
    openai_image_model: str
    transcription_model: str
    gemini_video_model: str
    prompt_version: str
    openai_secret_scope: str
    openai_secret_key: str
    gemini_secret_scope: str
    gemini_secret_key: str
    worker_proxy_token_key: str
    provider_proxy_url: str = ""
    provider_proxy_app_name: str = ""
    warehouse_id: str = ""
    jobs_table: str = ""
    events_table: str = ""
    max_reference_bytes: int = 20 * 1024 * 1024
    max_audio_bytes: int = 250 * 1024 * 1024
    video_generation_provider: str = "sora"
    openai_video_model: str = "sora-2-pro"
    openai_video_size: str = "1920x1080"
    openai_video_use_input_reference: bool = False
    video_poll_seconds: float = 10.0
    video_timeout_seconds: int = 1800

    @classmethod
    def from_env(cls) -> Settings:
        app_env = _env("APP_ENV", "development").lower()
        volume = _env("VIDEO_VOLUME_PATH")
        if not volume:
            if app_env in {"local", "test", "development"}:
                volume = str(Path.cwd() / ".local-video-volume")
            else:
                raise RuntimeError("VIDEO_VOLUME_PATH is required")
        jobs_table = _env("VIDEO_JOBS_TABLE") or _table_from_volume(
            volume, "video_jobs"
        )
        events_table = _env("VIDEO_EVENTS_TABLE") or _table_from_volume(
            volume, "video_generation_events"
        )
        return cls(
            app_env=app_env,
            databricks_host=_env("DATABRICKS_HOST").rstrip("/"),
            volume_root=Path(volume),
            preprocessing_job_id=_optional_int("VIDEO_PREPROCESSING_JOB_ID"),
            scene_video_job_id=_optional_int("VIDEO_SCENE_JOB_ID"),
            assembly_job_id=_optional_int("VIDEO_ASSEMBLY_JOB_ID"),
            character_service_url=_env("CHARACTER_SERVICE_URL").rstrip("/"),
            character_service_app_name=_env("CHARACTER_SERVICE_APP_NAME"),
            openai_model=_env("OPENAI_PLANNER_MODEL", "gpt-5.6"),
            openai_image_model=_env(
                "OPENAI_IMAGE_MODEL", "gpt-image-2"
            ),
            transcription_model=_env(
                "OPENAI_TRANSCRIPTION_MODEL", "gpt-4o-transcribe"
            ),
            gemini_video_model=_env(
                "GEMINI_VIDEO_MODEL", "veo-3.1-generate-preview"
            ),
            prompt_version=_env("VIDEO_PROMPT_VERSION", "video-workflow-v1"),
            openai_secret_scope=_env(
                "OPENAI_SECRET_SCOPE", "orpheus_character_secrets"
            ),
            openai_secret_key=_env("OPENAI_SECRET_KEY", "openai_api_key"),
            gemini_secret_scope=_env(
                "GEMINI_SECRET_SCOPE", "orpheus_video_secrets"
            ),
            gemini_secret_key=_env("GEMINI_SECRET_KEY", "gemini_api_key"),
            worker_proxy_token_key=_env(
                "WORKER_PROXY_TOKEN_KEY", "worker_proxy_token"
            ),
            provider_proxy_url=_env("VIDEO_PROVIDER_PROXY_URL").rstrip("/"),
            provider_proxy_app_name=_env("VIDEO_PROVIDER_PROXY_APP_NAME"),
            warehouse_id=_env("DATABRICKS_WAREHOUSE_ID"),
            jobs_table=jobs_table,
            events_table=events_table,
            video_generation_provider=_env(
                "VIDEO_GENERATION_PROVIDER", "sora"
            ).lower(),
            openai_video_model=_env("OPENAI_VIDEO_MODEL", "sora-2-pro"),
            openai_video_size=_env("OPENAI_VIDEO_SIZE", "1920x1080"),
            openai_video_use_input_reference=(
                _env("OPENAI_VIDEO_USE_INPUT_REFERENCE", "false").lower()
                in {"1", "true", "yes"}
            ),
            video_poll_seconds=float(_env("VIDEO_POLL_SECONDS", "10")),
            video_timeout_seconds=int(_env("VIDEO_TIMEOUT_SECONDS", "1800")),
        )

    @property
    def local_execution(self) -> bool:
        return self.app_env in {"local", "test", "development"}

    @property
    def video_model(self) -> str:
        if self.video_generation_provider == "sora":
            return self.openai_video_model
        return self.gemini_video_model

    @property
    def video_durations(self) -> tuple[int, ...]:
        if self.video_generation_provider == "sora":
            return (20, 16, 12, 8, 4)
        return (8, 6, 4)

    def require_app_runtime(self) -> None:
        missing = [
            name
            for name, value in (
                ("VIDEO_PREPROCESSING_JOB_ID", self.preprocessing_job_id),
                ("VIDEO_SCENE_JOB_ID", self.scene_video_job_id),
                ("VIDEO_ASSEMBLY_JOB_ID", self.assembly_job_id),
                ("DATABRICKS_HOST", self.databricks_host),
                ("CHARACTER_SERVICE_URL", self.character_service_url),
                ("DATABRICKS_WAREHOUSE_ID", self.warehouse_id),
                ("VIDEO_JOBS_TABLE", self.jobs_table),
                ("VIDEO_EVENTS_TABLE", self.events_table),
            )
            if value in {None, ""}
        ]
        if missing:
            raise RuntimeError(f"Missing App configuration: {', '.join(missing)}")

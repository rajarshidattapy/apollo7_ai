from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_MODEL = "gpt-image-2-2026-04-21"
DEFAULT_PROMPT_VERSION = "character-v1"


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


@dataclass(frozen=True)
class Settings:
    app_env: str
    databricks_host: str
    generation_job_id: int | None
    warehouse_id: str
    volume_root: Path
    jobs_table: str
    events_table: str
    databricks_costs_table: str
    model: str
    prompt_version: str
    secret_scope: str
    secret_key: str
    max_upload_bytes: int = 20 * 1024 * 1024
    max_image_edge: int = 4096
    openai_attempts: int = 3
    openai_concurrency: int = 3

    @classmethod
    def from_env(cls) -> Settings:
        app_env = _env("APP_ENV", "development").lower()
        volume_value = _env("CHARACTER_VOLUME_PATH")
        if not volume_value:
            if app_env in {"local", "test", "development"}:
                volume_value = str(Path.cwd() / ".local-volume")
            else:
                raise RuntimeError(
                    "CHARACTER_VOLUME_PATH is required outside local development"
                )

        volume_path = Path(volume_value)
        catalog_name = "orpheus_ai"
        schema_name = "character_generation"
        parts = volume_path.parts
        if len(parts) >= 5 and parts[1] == "Volumes":
            catalog_name, schema_name = parts[2], parts[3]
        table_prefix = f"{catalog_name}.{schema_name}"
        job_id_value = _env("CHARACTER_GENERATION_JOB_ID")
        return cls(
            app_env=app_env,
            databricks_host=_env("DATABRICKS_HOST").rstrip("/"),
            generation_job_id=int(job_id_value) if job_id_value else None,
            warehouse_id=_env("DATABRICKS_WAREHOUSE_ID"),
            volume_root=volume_path,
            jobs_table=_env(
                "CHARACTER_JOBS_TABLE",
                f"{table_prefix}.character_jobs",
            ),
            events_table=_env(
                "CHARACTER_EVENTS_TABLE",
                f"{table_prefix}.character_generation_events",
            ),
            databricks_costs_table=_env(
                "CHARACTER_DATABRICKS_COSTS_TABLE",
                f"{table_prefix}.character_databricks_costs",
            ),
            model=_env("OPENAI_IMAGE_MODEL", DEFAULT_MODEL),
            prompt_version=_env("CHARACTER_PROMPT_VERSION", DEFAULT_PROMPT_VERSION),
            secret_scope=_env("OPENAI_SECRET_SCOPE", "orpheus_character_secrets"),
            secret_key=_env("OPENAI_SECRET_KEY", "openai_api_key"),
        )

    def require_app_runtime(self) -> None:
        if self.generation_job_id is None:
            raise RuntimeError("CHARACTER_GENERATION_JOB_ID is not configured")
        if not self.databricks_host:
            raise RuntimeError("DATABRICKS_HOST is not configured")

    @property
    def volume_uri(self) -> str:
        return self.volume_root.as_posix().rstrip("/")

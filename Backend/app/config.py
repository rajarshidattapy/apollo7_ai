from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    app_env: str = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    app_name: str = "OrpheusAI Backend"

    # Prefer DATABASE_URL. Or set PGHOST/PGUSER/PGDATABASE(/PGPASSWORD) for Lakebase.
    database_url: str | None = None
    pg_host: str | None = Field(
        default=None, validation_alias=AliasChoices("PGHOST", "pg_host")
    )
    pg_port: int = Field(
        default=5432, validation_alias=AliasChoices("PGPORT", "pg_port")
    )
    pg_database: str = Field(
        default="databricks_postgres",
        validation_alias=AliasChoices("PGDATABASE", "pg_database"),
    )
    pg_user: str | None = Field(
        default=None, validation_alias=AliasChoices("PGUSER", "pg_user")
    )
    pg_password: str | None = Field(
        default=None, validation_alias=AliasChoices("PGPASSWORD", "pg_password")
    )

    # password = native Postgres role password (simplest for MVP)
    # oauth = Databricks service principal + rotating Lakebase tokens
    database_auth_mode: str = "password"
    # None = auto (SSL on for Lakebase hosts / oauth). Set true/false to override.
    database_ssl: bool | None = None

    databricks_host: str | None = None
    databricks_client_id: str | None = None
    databricks_client_secret: str | None = None
    lakebase_endpoint: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "LAKEBASE_ENDPOINT", "ENDPOINT_NAME", "lakebase_endpoint"
        ),
    )

    redis_url: str = "redis://localhost:6379/0"

    openai_api_key: str | None = None
    openai_reasoning_model: str = "gpt-4o"
    openai_screenplay_model: str = "gpt-4o"
    openai_transcription_model: str = "whisper-1"

    object_storage_endpoint: str | None = None
    object_storage_bucket: str = "orpheus-assets"
    object_storage_access_key: str | None = None
    object_storage_secret_key: str | None = None
    object_storage_local_path: str = "./storage"

    media_service_base_url: str = "http://localhost:8001"
    media_service_token: str | None = None
    media_webhook_secret: str = "dev-webhook-secret"
    character_service_base_url: str = "http://localhost:8002"
    character_service_token: str | None = None
    audio_service_base_url: str = "http://localhost:8003"
    audio_service_token: str | None = None
    seedance_service_base_url: str | None = None
    seedance_service_token: str | None = None
    cinematic_media_mode: str = "local"
    cinematic_video_provider: str = "veo_3_1"
    cinematic_worker_proxy_token: str | None = None
    cinematic_orchestrator_poll_seconds: float = 3.0
    cinematic_orchestrator_max_seconds: int = 1800

    director_min_score: float = 7.5
    max_scene_revisions: int = 2
    agent_timeout_seconds: int = 120
    media_job_timeout_seconds: int = 900

    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    sql_echo: bool = False

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def use_local_storage(self) -> bool:
        return not self.object_storage_endpoint

    @property
    def use_lakebase_oauth(self) -> bool:
        return self.database_auth_mode.lower() == "oauth"


settings = Settings()

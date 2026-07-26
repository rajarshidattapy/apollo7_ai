from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    app_name: str = "OrpheusAI GenAI Microservice"
    app_env: str = "development"
    host: str = "0.0.0.0"
    port: int = 8001
    enable_legacy_scene_api: bool = False

    # LLM provider keys (optional for scaffold)
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o"
    openai_api_base_url: str = "https://api.openai.com/v1"
    anthropic_api_key: str | None = None
    gemini_api_key: str | None = None
    gemini_planner_model: str = "gemini-3.5-flash"
    gemini_image_model: str = "gemini-3.1-flash-image"
    gemini_omni_model: str = "gemini-omni-flash-preview"
    veo_model: str = "veo-3.1-generate-preview"

settings = Settings()

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "OrpheusAI GenAI Microservice"
    app_env: str = "development"
    host: str = "0.0.0.0"
    port: int = 8001

    # LLM provider keys (optional for scaffold)
    openai_api_key: str | None = None
    anthropic_api_key: str | None = None

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "OrpheusAI Backend"
    app_env: str = "development"
    host: str = "0.0.0.0"
    port: int = 8000
    genai_service_url: str = "http://localhost:8001"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()

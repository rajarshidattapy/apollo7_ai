from openai import AsyncOpenAI

from app.config import settings
from app.core.errors import AppError

_client: AsyncOpenAI | None = None


def get_openai_client() -> AsyncOpenAI:
    global _client
    if not settings.openai_api_key:
        raise AppError(
            code="OPENAI_NOT_CONFIGURED",
            message="OPENAI_API_KEY is not set. Add it to your .env file.",
            status_code=503,
        )
    if _client is None:
        _client = AsyncOpenAI(
            api_key=settings.openai_api_key,
            timeout=settings.agent_timeout_seconds,
        )
    return _client


def is_openai_configured() -> bool:
    return bool(settings.openai_api_key)

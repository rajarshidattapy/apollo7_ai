import httpx

from app.config import settings
from app.models import StoryGenerateRequest, StoryGenerateResponse


async def generate_story_via_genai(prompt: str) -> StoryGenerateResponse:
    """Forward story generation request to the GenAI microservice."""
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(
            f"{settings.genai_service_url}/api/generate",
            json=StoryGenerateRequest(prompt=prompt).model_dump(),
        )
        response.raise_for_status()
        data = response.json()
        return StoryGenerateResponse(**data)

"""OpenAI-backed story generation service."""

import httpx

from app.config import settings
from app.models import GenerateResponse, new_id


async def generate_story(prompt: str) -> GenerateResponse:
    api_key = (settings.openai_api_key or "").strip()
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is required for story generation.")
    async with httpx.AsyncClient(
        base_url=settings.openai_api_base_url,
        timeout=120,
    ) as client:
        response = await client.post(
            "/responses",
            json={
                "model": settings.openai_model,
                "instructions": (
                    "Write a polished short-form audio drama screenplay with a strong "
                    "hook, escalating conflict, climax, and satisfying resolution. "
                    "Use clear scene headings plus speaker-labelled dialogue and "
                    "narration. Return only the screenplay."
                ),
                "input": prompt,
            },
            headers={
                "Authorization": f"Bearer {api_key}",
                "Accept": "application/json",
            },
        )
        response.raise_for_status()
        payload = response.json()
    story = str(payload.get("output_text") or "").strip()
    if not story:
        for item in payload.get("output") or []:
            for content in item.get("content") or []:
                if content.get("type") == "output_text" and content.get("text"):
                    story = str(content["text"]).strip()
                    break
            if story:
                break
    if not story:
        raise ValueError("OpenAI returned no screenplay text.")
    return GenerateResponse(story=story, id=new_id())

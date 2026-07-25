from datetime import datetime, timezone
from uuid import uuid4

from pydantic import BaseModel, Field


class StoryGenerateRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=2000)


class StoryGenerateResponse(BaseModel):
    story: str
    id: str


class Story(BaseModel):
    id: str
    title: str
    prompt: str
    content: str
    created_at: str


class StoryListResponse(BaseModel):
    stories: list[Story]


class HealthResponse(BaseModel):
    status: str
    service: str
    timestamp: str


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_story_id() -> str:
    return str(uuid4())

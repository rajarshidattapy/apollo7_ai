from datetime import datetime, timezone
from uuid import uuid4

from pydantic import BaseModel, Field


class GenerateRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=2000)


class GenerateResponse(BaseModel):
    story: str
    id: str


class HealthResponse(BaseModel):
    status: str
    service: str
    timestamp: str


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id() -> str:
    return str(uuid4())

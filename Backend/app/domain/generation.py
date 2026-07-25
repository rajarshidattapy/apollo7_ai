from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.domain.enums import GenerationStatus, GenerationType


class GenerationJob(BaseModel):
    id: UUID
    project_id: UUID
    scene_id: UUID
    job_type: GenerationType
    status: GenerationStatus
    request_payload: dict
    provider_job_id: str | None = None
    attempt: int
    idempotency_key: str
    output_asset_ids: list[UUID]
    error: str | None = None
    created_at: datetime
    updated_at: datetime

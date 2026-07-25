from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.enums import GenerationType


class MediaGenerationInput(BaseModel):
    prompt: str
    negative_prompt: str | None = None
    duration_seconds: float | None = None
    aspect_ratio: str | None = "16:9"
    language: str = "en"
    character_references: list[dict] = Field(default_factory=list)
    audio_reference_url: str | None = None


class MediaGenerationRequest(BaseModel):
    request_id: UUID
    project_id: UUID
    scene_id: UUID
    job_type: GenerationType
    priority: str = "normal"
    input: MediaGenerationInput | dict
    callback_url: str
    metadata: dict = Field(default_factory=dict)


class MediaGenerationResponse(BaseModel):
    provider_job_id: str
    status: str


class MediaOutputAsset(BaseModel):
    asset_type: str
    asset_url: str
    mime_type: str
    duration_seconds: float | None = None
    width: int | None = None
    height: int | None = None
    checksum: str | None = None


class MediaWebhookPayload(BaseModel):
    provider_job_id: str
    request_id: UUID
    status: str
    outputs: list[MediaOutputAsset] = Field(default_factory=list)
    provider_metadata: dict = Field(default_factory=dict)

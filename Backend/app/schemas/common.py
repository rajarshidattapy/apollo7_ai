from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.enums import OutputFormat, ProjectStatus, SourceType, WorkflowRunStatus
from app.domain.project import CreativePreferences


class HealthResponse(BaseModel):
    status: str
    service: str
    timestamp: datetime
    database: str = "unknown"
    redis: str = "unknown"


class AcceptedResponse(BaseModel):
    message: str
    workflow_run_id: UUID | None = None
    job_id: UUID | None = None


class ProjectCreateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    source_language: str = Field(default="en", max_length=16)
    target_languages: list[str] = Field(default_factory=lambda: ["en"])
    genre: str | None = None
    target_audience: str | None = None
    target_duration_seconds: int | None = Field(default=None, ge=30, le=3600)
    output_formats: list[OutputFormat] = Field(default_factory=lambda: [OutputFormat.AUDIO])
    creative_preferences: CreativePreferences = Field(default_factory=CreativePreferences)


class ProjectUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    genre: str | None = None
    target_audience: str | None = None
    target_duration_seconds: int | None = Field(default=None, ge=30, le=3600)
    target_languages: list[str] | None = None
    output_formats: list[OutputFormat] | None = None
    creative_preferences: CreativePreferences | None = None


class ProjectResponse(BaseModel):
    id: UUID
    owner_id: UUID
    title: str
    status: ProjectStatus
    source_language: str
    target_languages: list[str]
    genre: str | None
    target_audience: str | None
    target_duration_seconds: int | None
    output_formats: list[OutputFormat]
    creative_preferences: CreativePreferences
    current_workflow_run_id: UUID | None
    created_at: datetime
    updated_at: datetime


class ProjectStatusResponse(BaseModel):
    project_id: UUID
    status: ProjectStatus
    current_workflow_run_id: UUID | None
    current_stage: str | None
    workflow_status: WorkflowRunStatus | None


class SourceCreateTextRequest(BaseModel):
    text: str = Field(..., min_length=1)


class SourceResponse(BaseModel):
    id: UUID
    project_id: UUID
    source_type: SourceType
    original_filename: str | None
    mime_type: str | None
    normalized_text: str | None
    created_at: datetime

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.enums import OutputFormat, ProjectStatus


class CreativePreferences(BaseModel):
    tone: list[str] = Field(default_factory=list)
    visual_style: str | None = None
    music_style: str | None = None
    pacing: str | None = None
    narration_style: str | None = None


class Project(BaseModel):
    id: UUID
    owner_id: UUID
    title: str
    status: ProjectStatus
    source_language: str
    target_languages: list[str]
    genre: str | None = None
    target_audience: str | None = None
    target_duration_seconds: int | None = None
    output_formats: list[OutputFormat]
    creative_preferences: CreativePreferences
    current_workflow_run_id: UUID | None = None
    created_at: datetime
    updated_at: datetime

from uuid import UUID

from pydantic import BaseModel, Field


class StoryBeat(BaseModel):
    sequence: int
    title: str
    description: str
    emotional_tone: str | None = None


class NarrativeBlueprint(BaseModel):
    project_id: UUID
    version: int
    title: str
    logline: str
    synopsis: str
    genres: list[str]
    themes: list[str]
    tone: list[str]
    target_audience: str
    central_conflict: str
    story_arc: list[StoryBeat]
    ending: str
    estimated_duration_seconds: int
    character_candidates: list[str] = Field(default_factory=list)
    location_candidates: list[str] = Field(default_factory=list)
    ambiguities: list[str] = Field(default_factory=list)

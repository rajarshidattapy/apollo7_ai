from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.continuity import SceneVisualPackage, ShotContinuityPlan
from app.domain.enums import SceneStatus


class DialogueLine(BaseModel):
    character_id: UUID | None = None
    character_name: str
    text: str
    emotion: str | None = None
    start_offset_seconds: float | None = None
    end_offset_seconds: float | None = None
    line_id: str | None = None


class NarrationLine(BaseModel):
    text: str
    tone: str | None = None
    start_offset_seconds: float | None = None
    end_offset_seconds: float | None = None
    line_id: str | None = None


class EmotionalArc(BaseModel):
    start_emotion: str
    end_emotion: str
    intensity: float = Field(ge=0.0, le=1.0)


class ShotPlan(BaseModel):
    """Legacy lightweight shot stub — prefer ShotContinuityPlan for generation."""

    id: UUID
    sequence_number: int
    shot_type: str
    description: str
    duration_seconds: float
    camera_direction: str | None = None
    character_ids: list[UUID] = Field(default_factory=list)


class AudioDirection(BaseModel):
    music_style: str | None = None
    ambience: list[str] = Field(default_factory=list)
    sound_effects: list[str] = Field(default_factory=list)
    dialogue_mix_notes: str | None = None


class VisualDirection(BaseModel):
    lighting: str | None = None
    color_grade: str | None = None
    composition_notes: str | None = None
    style_references: list[str] = Field(default_factory=list)


class ScenePlan(BaseModel):
    id: UUID
    project_id: UUID
    sequence_number: int
    title: str
    narrative_purpose: str
    location: str
    time_of_day: str | None = None
    expected_duration_seconds: float
    character_ids: list[UUID]
    emotional_arc: EmotionalArc
    dialogue: list[DialogueLine]
    narration: list[NarrationLine]
    shot_plan: list[ShotPlan] = Field(
        default_factory=list,
        description="Legacy shot stubs",
    )
    visual_package: SceneVisualPackage | None = Field(
        default=None,
        description="Full continuity package: blocking, camera, beats, keyframes, audio",
    )
    audio_direction: AudioDirection
    visual_direction: VisualDirection
    continuity_requirements: list[str]
    status: SceneStatus
    version: int

    @property
    def continuity_shots(self) -> list[ShotContinuityPlan]:
        if self.visual_package:
            return self.visual_package.shots
        return []

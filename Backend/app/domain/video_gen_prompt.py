"""Payload for the video-generation microservice."""

from uuid import UUID

from pydantic import BaseModel, Field


class CameraAnglePrompt(BaseModel):
    angle_id: str
    shot_size: str = Field(description="e.g. wide, medium, close_up, over_shoulder")
    camera_angle: str = Field(description="e.g. eye_level, low, high, dutch")
    movement: str = Field(description="e.g. static, slow dolly in, handheld track")
    lens_mm: float | None = None
    composition_notes: str | None = None
    prompt_fragment: str = Field(
        description="Angle-specific visual instruction appended/used by the video model"
    )


class SceneVideoPrompt(BaseModel):
    scene_id: str
    sequence_number: int
    title: str
    source_screenplay_scene: int | None = Field(
        default=None,
        description="Original screenplay scene sequence_number this clip came from",
    )
    duration_seconds: float = Field(
        ge=2.0,
        le=30.0,
        description="Target clip length; usually 4–6s, longer for long dialogue",
    )
    start_seconds: float = Field(ge=0.0)
    end_seconds: float = Field(ge=0.0)
    fps: int = Field(default=24, ge=1)
    start_frame: int = Field(ge=0)
    end_frame: int = Field(ge=0)
    location: str | None = None
    characters_present: list[str] = Field(default_factory=list)
    dialogue_excerpt: str | None = None
    narration_excerpt: str | None = None
    emotional_beat: str | None = None
    video_prompt: str = Field(
        description="Primary cinematic prompt for this clip (setting, action, mood, lighting)"
    )
    negative_prompt: str = Field(
        default="identity drift, extra people, text overlays, subtitles, watermark, deformed hands"
    )
    camera_angles: list[CameraAnglePrompt] = Field(
        default_factory=list,
        description="Movie-style alternate angles the video API can generate for this beat",
    )
    start_frame_description: str = Field(
        description="Visual description of the opening keyframe"
    )
    end_frame_description: str = Field(
        description="Visual description of the closing keyframe (physically reachable from start)"
    )


class CharacterVideoPrompt(BaseModel):
    character_id: str
    name: str
    role: str | None = None
    consistency_prompt: str = Field(
        description="Single locked prompt used across all clips for identity consistency"
    )
    appearance: str
    wardrobe: str | None = None
    age_appearance: str | None = None
    distinguishing_features: list[str] = Field(default_factory=list)
    immutable_traits: list[str] = Field(default_factory=list)
    prohibited_changes: list[str] = Field(
        default_factory=lambda: [
            "no face identity change",
            "no wardrobe change mid-sequence unless scripted",
            "no age shift",
        ]
    )
    voice_notes: str | None = None


class VideoGenPromptLLMOutput(BaseModel):
    """Structured LLM output — screenplay is attached by the service afterward."""

    title: str
    scene_prompts: list[SceneVideoPrompt]
    character_prompts: list[CharacterVideoPrompt]
    generation_notes: str | None = None


class VideoGenPromptPackage(BaseModel):
    """Three-part package for the video generation microservice."""

    project_id: UUID
    title: str
    fps: int = 24
    total_duration_seconds: float
    total_frames: int
    scene_prompts: list[SceneVideoPrompt]
    character_prompts: list[CharacterVideoPrompt]
    screenplay: dict = Field(description="Latest screenplay payload with all changes")
    generation_notes: str | None = None

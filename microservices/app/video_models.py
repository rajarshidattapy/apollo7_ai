from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

ProviderName = Literal["auto", "gemini_omni", "veo"]
AspectRatio = Literal["16:9", "9:16"]
Resolution = Literal["720p", "1080p", "4k"]


class MediaAsset(BaseModel):
    """A resolvable local, HTTP(S), Gemini Files, or GCS media asset."""

    asset_id: str = Field(..., min_length=1)
    uri: str = Field(..., min_length=1)
    mime_type: str = Field(..., min_length=1)
    description: str = ""


class CharacterDefinition(BaseModel):
    character_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    canonical_appearance: str = Field(..., min_length=10)
    immutable_traits: list[str] = Field(default_factory=list)
    default_wardrobe: str = ""
    reference_images: list[MediaAsset] = Field(default_factory=list)
    voice_description: str = ""
    prohibited_changes: list[str] = Field(default_factory=list)


class LocationDefinition(BaseModel):
    location_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    canonical_description: str = Field(..., min_length=10)
    fixed_landmarks: list[str] = Field(default_factory=list)
    reference_images: list[MediaAsset] = Field(default_factory=list)


class ProjectBible(BaseModel):
    title: str = Field(..., min_length=1)
    logline: str = ""
    visual_style: str = Field(..., min_length=3)
    aspect_ratio: AspectRatio = "16:9"
    resolution: Resolution = "720p"
    fps: Literal[24] = 24
    color_script: str = ""
    lighting_rules: list[str] = Field(default_factory=list)
    camera_rules: list[str] = Field(default_factory=list)
    world_rules: list[str] = Field(default_factory=list)
    global_negative_constraints: list[str] = Field(
        default_factory=lambda: [
            "no identity drift",
            "no wardrobe changes",
            "no extra people",
            "no duplicated limbs or props",
            "no subtitles, captions, logos, or watermarks rendered in the scene",
            "no unrequested cuts",
        ]
    )
    characters: list[CharacterDefinition] = Field(default_factory=list)
    locations: list[LocationDefinition] = Field(default_factory=list)

    @model_validator(mode="after")
    def ids_are_unique(self) -> ProjectBible:
        character_ids = [item.character_id for item in self.characters]
        location_ids = [item.location_id for item in self.locations]
        if len(character_ids) != len(set(character_ids)):
            raise ValueError("project character_id values must be unique")
        if len(location_ids) != len(set(location_ids)):
            raise ValueError("project location_id values must be unique")
        return self


class CharacterBlocking(BaseModel):
    character_id: str
    wardrobe: str = ""
    screen_position: str = ""
    body_orientation: str = ""
    gaze_target: str = ""
    pose: str = ""
    expression: str = ""
    action: str = ""
    held_props: list[str] = Field(default_factory=list)
    visible_condition: str = ""


class ContinuitySnapshot(BaseModel):
    characters: list[CharacterBlocking] = Field(default_factory=list)
    location_state: str = ""
    prop_state: list[str] = Field(default_factory=list)
    weather: str = ""
    lighting: str = ""
    screen_direction: str = ""


class CameraPlan(BaseModel):
    shot_size: str = Field(..., min_length=2)
    angle: str = Field(..., min_length=2)
    lens: str = ""
    height: str = "eye level"
    movement: str = "locked off"
    focus: str = ""
    composition: str = ""


class TimedBeat(BaseModel):
    start_seconds: float = Field(..., ge=0)
    end_seconds: float = Field(..., gt=0)
    visual_action: str = Field(..., min_length=2)
    speaker_character_id: str | None = None
    exact_dialogue: str | None = None
    performance: str = ""
    sound: str = ""

    @model_validator(mode="after")
    def valid_range(self) -> TimedBeat:
        if self.end_seconds <= self.start_seconds:
            raise ValueError("timed beat end_seconds must be after start_seconds")
        if self.exact_dialogue and not self.speaker_character_id:
            raise ValueError("exact_dialogue requires speaker_character_id")
        return self


class AudioPlan(BaseModel):
    asset: MediaAsset | None = None
    duration_seconds: float | None = Field(default=None, gt=0)
    source_start_seconds: float = Field(default=0, ge=0)
    source_end_seconds: float | None = Field(default=None, gt=0)
    dialogue_is_final: bool = True
    final_mix_strategy: Literal["replace", "mix", "model_native"] = "replace"
    ambience: str = ""
    music: str = ""
    sync_tolerance_frames: int = Field(default=2, ge=0, le=12)

    @model_validator(mode="after")
    def source_range_is_valid(self) -> AudioPlan:
        if (
            self.source_end_seconds is not None
            and self.source_end_seconds <= self.source_start_seconds
        ):
            raise ValueError("audio source_end_seconds must follow source_start_seconds")
        return self


class ShotSpec(BaseModel):
    shot_id: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    story_beat: str = Field(..., min_length=3)
    duration_seconds: float = Field(..., ge=3, le=10)
    location_id: str = Field(..., min_length=1)
    time_of_day: str = ""
    character_ids: list[str] = Field(default_factory=list)
    camera: CameraPlan
    continuity_in: ContinuitySnapshot
    continuity_out: ContinuitySnapshot
    timed_beats: list[TimedBeat] = Field(..., min_length=1)
    start_frame: MediaAsset | None = None
    end_frame: MediaAsset | None = None
    audio: AudioPlan | None = None
    visual_emphasis: str = ""
    negative_constraints: list[str] = Field(default_factory=list)
    seed: int | None = Field(default=None, ge=0, le=4_294_967_295)

    @model_validator(mode="after")
    def beats_fit_shot(self) -> ShotSpec:
        ordered = sorted(self.timed_beats, key=lambda item: item.start_seconds)
        for beat in ordered:
            if beat.end_seconds > self.duration_seconds + 0.001:
                raise ValueError(
                    f"timed beat ending at {beat.end_seconds}s exceeds "
                    f"{self.duration_seconds}s shot duration"
                )
        return self


class SceneSpec(BaseModel):
    scene_id: str = Field(..., min_length=1)
    sequence_number: int = Field(..., ge=1)
    title: str = Field(..., min_length=1)
    narrative_purpose: str = Field(..., min_length=3)
    emotional_arc: str = ""
    continuity_from_previous: Literal[
        "continuous",
        "time_cut",
        "location_cut",
        "montage",
        "not_applicable",
    ] = "continuous"
    shots: list[ShotSpec] = Field(..., min_length=1)

    @model_validator(mode="after")
    def shot_ids_are_unique(self) -> SceneSpec:
        shot_ids = [shot.shot_id for shot in self.shots]
        if len(shot_ids) != len(set(shot_ids)):
            raise ValueError("shot_id values must be unique within a scene")
        return self


class CompileSceneRequest(BaseModel):
    project: ProjectBible
    scene: SceneSpec
    provider: ProviderName = "auto"
    model: str | None = None


class CompileSequenceRequest(BaseModel):
    project: ProjectBible
    scenes: list[SceneSpec] = Field(..., min_length=1)
    provider: ProviderName = "auto"
    model: str | None = None


class PlanningPromptRequest(BaseModel):
    project: ProjectBible
    screenplay_scene: dict[str, Any]
    audio_cues: list[dict[str, Any]] = Field(default_factory=list)
    provider: ProviderName = "auto"


class PlanningPromptResponse(BaseModel):
    system_prompt: str
    user_prompt: str
    response_schema: dict[str, Any]


class CompiledShot(BaseModel):
    shot_id: str
    provider: Literal["gemini_omni", "veo"]
    model: str
    provider_duration_seconds: int
    start_keyframe_prompt: str
    end_keyframe_prompt: str | None
    video_prompt: str
    negative_prompt: str
    keyframe_reference_manifest: list[dict[str, Any]]
    media_manifest: list[dict[str, Any]]
    provider_request: dict[str, Any]
    postprocess: list[dict[str, Any]]
    warnings: list[str]


class CompiledScene(BaseModel):
    scene_id: str
    shots: list[CompiledShot]
    warnings: list[str]


class CompiledSequence(BaseModel):
    title: str
    scenes: list[CompiledScene]
    warnings: list[str]

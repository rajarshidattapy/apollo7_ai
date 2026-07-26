"""Per-shot / per-scene visual continuity contracts for media generation."""

from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.enums import (
    AudioMixMode,
    CameraAngle,
    CameraMovement,
    SceneTransitionType,
    ScreenPosition,
    ShotSize,
)


class CharacterBlocking(BaseModel):
    """Where a character is and what they are doing in a shot."""

    character_id: UUID | None = None
    character_name: str
    screen_position: ScreenPosition = ScreenPosition.CENTER
    orientation: str | None = Field(
        default=None,
        description="Facing direction e.g. 'toward camera', 'profile left', '3/4 away'",
    )
    gaze: str | None = Field(
        default=None,
        description="Where eyes look e.g. 'at Mukherjee', 'out window right'",
    )
    expression: str | None = None
    pose: str | None = None
    action: str | None = None
    held_props: list[str] = Field(default_factory=list)


class CameraPlan(BaseModel):
    shot_size: ShotSize = ShotSize.MEDIUM
    angle: CameraAngle = CameraAngle.EYE_LEVEL
    lens_mm: float | None = Field(default=None, description="Focal length in mm")
    camera_height: str | None = Field(
        default=None,
        description="e.g. 'eye height standing', 'dashboard height', 'low bumper'",
    )
    movement: CameraMovement = CameraMovement.STATIC
    movement_notes: str | None = None
    focus: str | None = Field(
        default=None,
        description="Focus subject e.g. 'Rahul face sharp, rain bokeh'",
    )
    composition: str | None = Field(
        default=None,
        description="Composition rule e.g. 'rule of thirds left', 'center frame symmetry'",
    )
    depth_of_field: str | None = None


class TimedBeat(BaseModel):
    """Exact action/dialogue mapped onto the timeline in seconds."""

    beat_id: str
    start_seconds: float = Field(ge=0.0)
    end_seconds: float = Field(ge=0.0)
    action: str | None = None
    dialogue_line_id: str | None = None
    dialogue_text: str | None = None
    speaker_name: str | None = None
    camera_note: str | None = None
    audio_note: str | None = None


class ContinuitySnapshot(BaseModel):
    """Explicit state of the world at a boundary (in or out of a shot/scene)."""

    characters: dict[str, str] = Field(
        default_factory=dict,
        description="character_name → state summary e.g. 'phone in right hand, wet hair'",
    )
    props: dict[str, str] = Field(
        default_factory=dict,
        description="prop_name → state e.g. 'SUV rear door open'",
    )
    weather: str | None = None
    lighting: str | None = None
    screen_direction: str | None = Field(
        default=None,
        description="Axis of action e.g. 'travel left-to-right on highway'",
    )
    time_of_day: str | None = None
    notes: list[str] = Field(default_factory=list)


class ContinuityBridge(BaseModel):
    continuity_in: ContinuitySnapshot = Field(default_factory=ContinuitySnapshot)
    continuity_out: ContinuitySnapshot = Field(default_factory=ContinuitySnapshot)


class KeyframeSpec(BaseModel):
    """A still that anchors generation — start required, end optional if reachable."""

    description: str
    blocking: list[CharacterBlocking] = Field(default_factory=list)
    camera: CameraPlan = Field(default_factory=CameraPlan)
    reference_image_url: str | None = None
    reference_asset_id: UUID | None = None
    physically_reachable_from_start: bool = True


class FinalAudioSpec(BaseModel):
    """Locked audio that video must sync against."""

    audio_asset_id: UUID | None = None
    audio_url: str | None = None
    duration_seconds: float = Field(ge=0.0)
    dialogue_timestamps: list[TimedBeat] = Field(default_factory=list)
    mix_mode: AudioMixMode = AudioMixMode.REPLACE
    replaces_generated_audio: bool = Field(
        default=True,
        description="If true, final audio replaces model-generated audio; else mix",
    )
    language: str = "en"


class NegativeConstraints(BaseModel):
    """Hard rejects for the generator / director."""

    no_identity_drift: bool = True
    no_wardrobe_changes: bool = True
    no_extra_people: bool = True
    no_unintended_cuts: bool = True
    no_rendered_captions: bool = True
    custom: list[str] = Field(default_factory=list)

    def as_prompt_lines(self) -> list[str]:
        lines: list[str] = []
        if self.no_identity_drift:
            lines.append("no identity drift")
        if self.no_wardrobe_changes:
            lines.append("no unauthorized wardrobe changes")
        if self.no_extra_people:
            lines.append("no extra people")
        if self.no_unintended_cuts:
            lines.append("no unintended cuts")
        if self.no_rendered_captions:
            lines.append("no rendered captions or subtitles")
        lines.extend(self.custom)
        return lines


class ShotContinuityPlan(BaseModel):
    """Full visual contract for one shot inside a scene."""

    id: UUID
    sequence_number: int
    description: str
    duration_seconds: float = Field(gt=0.0)
    transition_from_previous: SceneTransitionType = SceneTransitionType.CONTINUOUS
    blocking: list[CharacterBlocking] = Field(default_factory=list)
    camera: CameraPlan = Field(default_factory=CameraPlan)
    timed_beats: list[TimedBeat] = Field(default_factory=list)
    continuity: ContinuityBridge = Field(default_factory=ContinuityBridge)
    start_keyframe: KeyframeSpec
    end_keyframe: KeyframeSpec | None = None
    negative_constraints: NegativeConstraints = Field(default_factory=NegativeConstraints)
    character_ids: list[UUID] = Field(default_factory=list)
    location_id: UUID | None = None


class SceneVisualPackage(BaseModel):
    """Everything media generation needs beyond dialogue/narration text."""

    location_id: UUID | None = None
    location_name: str | None = None
    transition_into_scene: SceneTransitionType = SceneTransitionType.LOCATION_CUT
    continuity: ContinuityBridge = Field(default_factory=ContinuityBridge)
    shots: list[ShotContinuityPlan] = Field(default_factory=list)
    final_audio: FinalAudioSpec | None = None
    negative_constraints: NegativeConstraints = Field(default_factory=NegativeConstraints)
    style_bible_version: int | None = None
    character_bible_ids: list[UUID] = Field(default_factory=list)

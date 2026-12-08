from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.continuity import (
    ContinuityBridge,
    FinalAudioSpec,
    KeyframeSpec,
    NegativeConstraints,
    ShotContinuityPlan,
)
from app.domain.enums import GenerationType
from app.domain.production_bible import (
    CharacterBibleEntry,
    LocationBibleEntry,
    StyleBible,
)


class MediaGenerationInput(BaseModel):
    prompt: str
    negative_prompt: str | None = None
    duration_seconds: float | None = None
    aspect_ratio: str | None = "16:9"
    language: str = "en"
    character_references: list[dict] = Field(default_factory=list)
    audio_reference_url: str | None = None

    # Visual continuity context for the media service
    style_bible: StyleBible | None = None
    character_bibles: list[CharacterBibleEntry] = Field(default_factory=list)
    location_bible: LocationBibleEntry | None = None
    shot_plan: ShotContinuityPlan | None = None
    continuity: ContinuityBridge | None = None
    start_keyframe: KeyframeSpec | None = None
    end_keyframe: KeyframeSpec | None = None
    final_audio: FinalAudioSpec | None = None
    negative_constraints: NegativeConstraints = Field(default_factory=NegativeConstraints)

    def build_negative_prompt(self) -> str:
        base = [p.strip() for p in (self.negative_prompt or "").split(",") if p.strip()]
        merged = base + self.negative_constraints.as_prompt_lines()
        # de-dupe preserving order
        seen: set[str] = set()
        out: list[str] = []
        for item in merged:
            key = item.lower()
            if key not in seen:
                seen.add(key)
                out.append(item)
        return ", ".join(out)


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

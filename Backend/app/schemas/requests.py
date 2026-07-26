from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.enums import GenerationType
from app.domain.screenplay import ScreenplayParameters


class ScreenplayTweakRequest(BaseModel):
    instruction: str = Field(..., min_length=1, description="Natural language tweak instruction")
    scene_number: int | None = None
    dialogue_line_id: str | None = None
    parameters: ScreenplayParameters | None = Field(
        default=None,
        description="Override generation parameters for this tweak",
    )
    preserve: list[str] = Field(
        default_factory=list,
        description="Elements that must not change e.g. 'ending', 'character names'",
    )


class ScreenplayParametersUpdateRequest(BaseModel):
    parameters: ScreenplayParameters


class ScreenplayPatchRequest(BaseModel):
    payload: dict


class CharacterCastRequest(BaseModel):
    voice_profile_id: str | None = None
    visual_reference_asset_id: UUID | None = None


class CharacterLockRequest(BaseModel):
    job_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1, max_length=255)
    role: str = Field(..., min_length=1, max_length=255)
    notes: str | None = Field(default=None, max_length=4000)


class SceneGenerateRequest(BaseModel):
    job_types: list[GenerationType] = Field(default_factory=lambda: [GenerationType.NARRATION])


class SceneRegenerateRequest(BaseModel):
    job_types: list[GenerationType]
    preserve: list[str] = Field(default_factory=list)
    correction_instruction: str | None = None


class ExportCreateRequest(BaseModel):
    format: str = "audio"
    language: str = "en"

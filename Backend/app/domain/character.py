from uuid import UUID

from pydantic import BaseModel, Field


class CharacterRelationship(BaseModel):
    character_name: str
    relationship_type: str
    description: str


class VisualIdentity(BaseModel):
    description: str
    age_range: str | None = None
    clothing_style: str | None = None
    color_palette: list[str] = Field(default_factory=list)
    distinguishing_features: list[str] = Field(default_factory=list)


class VoiceIdentity(BaseModel):
    description: str
    pitch: str | None = None
    pace: str | None = None
    accent: str | None = None
    emotional_range: str | None = None


class CharacterProfile(BaseModel):
    id: UUID
    project_id: UUID
    canonical_name: str
    role: str
    age_description: str | None = None
    personality_traits: list[str]
    motivations: list[str]
    relationships: list[CharacterRelationship]
    speaking_style: str
    cultural_context: str | None = None
    visual_identity: VisualIdentity
    voice_identity: VoiceIdentity
    continuity_rules: list[str]
    reference_asset_ids: list[UUID]
    version: int

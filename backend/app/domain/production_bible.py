"""Project-level visual continuity bibles for consistent media generation."""

from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.enums import AspectRatio, RealismLevel, VisualMedium


class StyleBible(BaseModel):
    """Project-wide visual grammar — applies to every scene/shot."""

    visual_medium: VisualMedium = VisualMedium.CINEMATIC_LIVE_ACTION
    realism: RealismLevel = RealismLevel.REALISTIC
    palette: list[str] = Field(
        default_factory=list,
        description="Canonical color names/hex values that dominate the project",
    )
    lighting_rules: list[str] = Field(
        default_factory=list,
        description="Global lighting constraints e.g. 'soft key from window left', 'no hard noon sun'",
    )
    aspect_ratio: AspectRatio = AspectRatio.WIDESCREEN_16_9
    camera_grammar: list[str] = Field(
        default_factory=list,
        description="Allowed camera language e.g. 'motivated handheld only in chase', 'no crash zooms'",
    )
    lens_defaults: list[str] = Field(
        default_factory=list,
        description="Preferred focal lengths e.g. '35mm dialogue', '85mm portraits'",
    )
    grain_texture: str | None = None
    forbidden_looks: list[str] = Field(
        default_factory=list,
        description="Looks that must never appear e.g. 'anime eyes', 'neon cyberpunk grade'",
    )


class CharacterAppearance(BaseModel):
    age_appearance: str | None = None
    ethnicity_or_region: str | None = None
    body_type: str | None = None
    height_relative: str | None = Field(
        default=None,
        description="Relative height vs other cast e.g. 'taller than Rahul'",
    )
    face: str | None = None
    hair: str | None = None
    eyes: str | None = None
    skin: str | None = None
    distinguishing_features: list[str] = Field(default_factory=list)


class CharacterWardrobe(BaseModel):
    default_outfit: str
    color_palette: list[str] = Field(default_factory=list)
    accessories: list[str] = Field(default_factory=list)
    footwear: str | None = None
    weather_variants: dict[str, str] = Field(
        default_factory=dict,
        description="Map weather/condition → outfit variant",
    )


class CharacterBibleEntry(BaseModel):
    """Stable visual identity for one character — no identity drift across shots."""

    character_id: UUID
    canonical_name: str
    aliases: list[str] = Field(default_factory=list)
    role: str | None = None
    appearance: CharacterAppearance = Field(default_factory=CharacterAppearance)
    immutable_traits: list[str] = Field(
        default_factory=list,
        description="Traits that must never change across the project",
    )
    wardrobe: CharacterWardrobe | None = None
    prohibited_changes: list[str] = Field(
        default_factory=list,
        description="e.g. 'no beard growth mid-scene', 'no costume color change'",
    )
    reference_image_urls: list[str] = Field(default_factory=list)
    reference_asset_ids: list[UUID] = Field(default_factory=list)
    version: int = 1


class LocationLandmark(BaseModel):
    name: str
    description: str
    screen_side: str | None = Field(
        default=None,
        description="Where it usually sits in frame e.g. 'background left'",
    )


class LocationLightSource(BaseModel):
    name: str
    type: str = Field(description="e.g. practical lamp, overcast sky, headlights")
    direction: str | None = None
    color_temperature: str | None = None
    intensity: str | None = None


class LocationBibleEntry(BaseModel):
    """Fixed geometry and lighting for a recurring location."""

    location_id: UUID
    canonical_name: str
    aliases: list[str] = Field(default_factory=list)
    description: str
    fixed_geometry: list[str] = Field(
        default_factory=list,
        description="Permanent spatial facts e.g. 'SUV rear faces camera on pickup lane'",
    )
    landmarks: list[LocationLandmark] = Field(default_factory=list)
    light_sources: list[LocationLightSource] = Field(default_factory=list)
    time_of_day_default: str | None = None
    weather_default: str | None = None
    reference_image_urls: list[str] = Field(default_factory=list)
    reference_asset_ids: list[UUID] = Field(default_factory=list)
    prohibited_changes: list[str] = Field(default_factory=list)
    version: int = 1


class ProjectProductionBible(BaseModel):
    """Top-level continuity package attached to a project."""

    project_id: UUID
    version: int = 1
    style: StyleBible = Field(default_factory=StyleBible)
    characters: list[CharacterBibleEntry] = Field(default_factory=list)
    locations: list[LocationBibleEntry] = Field(default_factory=list)
    global_negative_constraints: list[str] = Field(
        default_factory=lambda: [
            "no identity drift",
            "no unauthorized wardrobe changes",
            "no extra people",
            "no unintended cuts",
            "no rendered captions or subtitles",
        ]
    )

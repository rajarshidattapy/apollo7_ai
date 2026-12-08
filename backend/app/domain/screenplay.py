from uuid import UUID

from pydantic import BaseModel, Field

# Canonical performance tag vocabularies (used by analyzer + generator)
EMOTIONAL_STATES = ["excited", "nervous", "frustrated", "sorrowful", "calm"]
REACTIONS = ["sigh", "laughs", "gulps", "gasps", "whispers"]
COGNITIVE_BEATS = ["pauses", "hesitates", "stammers", "resigned tone"]
TONE_CUES = ["cheerfully", "flatly", "deadpan", "playfully"]

GENRE_OPTIONS = [
    "comedy",
    "tragedy",
    "thriller",
    "horror",
    "drama",
    "romance",
    "action",
    "mystery",
    "fantasy",
    "sci-fi",
]


class DopamineBeat(BaseModel):
    story_percent: float = Field(ge=0.0, le=100.0, description="Position in story 0-100%")
    intensity: float = Field(ge=0.0, le=10.0, description="Dopamine/engagement intensity 0-10")
    label: str = Field(description="e.g. hook, rising_action, midpoint, climax, resolution")


class TensionPeak(BaseModel):
    story_percent: float = Field(ge=0.0, le=100.0)
    intensity: float = Field(ge=0.0, le=10.0)
    description: str


class PerformanceTagRecommendations(BaseModel):
    emotional_states: list[str] = Field(default_factory=list)
    reactions: list[str] = Field(default_factory=list)
    cognitive_beats: list[str] = Field(default_factory=list)
    tone_cues: list[str] = Field(default_factory=list)


class CharacterEmotionalProfile(BaseModel):
    name: str
    dominant_emotions: list[str]
    speaking_style: str
    suggested_tone_cues: list[str] = Field(default_factory=list)


class ScriptAnalysis(BaseModel):
    primary_genre: str
    secondary_genres: list[str] = Field(default_factory=list)
    dominant_emotions: list[str] = Field(default_factory=list)
    emotional_arc_summary: str
    climax_description: str
    climax_dopamine_score: float = Field(ge=0.0, le=10.0, description="Predicted climax engagement 0-10")
    dopamine_curve: list[DopamineBeat] = Field(default_factory=list)
    tension_peaks: list[TensionPeak] = Field(default_factory=list)
    recommended_tags: PerformanceTagRecommendations = Field(default_factory=PerformanceTagRecommendations)
    character_profiles: list[CharacterEmotionalProfile] = Field(default_factory=list)
    pacing_assessment: str
    audience_engagement_notes: str


class ScreenplayParameters(BaseModel):
    """Tweakable knobs passed to the LLM layer for generation and re-generation."""

    genre_emphasis: str | None = Field(
        default=None,
        description="Push genre e.g. 'more horror', 'lighter comedy'",
    )
    emotional_intensity: float = Field(default=0.6, ge=0.0, le=1.0)
    climax_dopamine_boost: float = Field(
        default=0.75,
        ge=0.0,
        le=1.0,
        description="How hard to push the climax moment",
    )
    pacing: str = Field(default="moderate", description="slow | moderate | fast")
    enabled_emotional_states: list[str] = Field(default_factory=lambda: list(EMOTIONAL_STATES))
    enabled_reactions: list[str] = Field(default_factory=lambda: list(REACTIONS))
    enabled_cognitive_beats: list[str] = Field(default_factory=lambda: list(COGNITIVE_BEATS))
    enabled_tone_cues: list[str] = Field(default_factory=lambda: list(TONE_CUES))
    custom_instruction: str | None = None

    @classmethod
    def from_analysis(cls, analysis: ScriptAnalysis) -> "ScreenplayParameters":
        tags = analysis.recommended_tags
        return cls(
            genre_emphasis=analysis.primary_genre,
            emotional_intensity=min(analysis.climax_dopamine_score / 10.0, 1.0),
            climax_dopamine_boost=min(analysis.climax_dopamine_score / 10.0, 1.0),
            enabled_emotional_states=tags.emotional_states or list(EMOTIONAL_STATES),
            enabled_reactions=tags.reactions or list(REACTIONS),
            enabled_cognitive_beats=tags.cognitive_beats or list(COGNITIVE_BEATS),
            enabled_tone_cues=tags.tone_cues or list(TONE_CUES),
        )


class TaggedDialogueLine(BaseModel):
    id: str
    character_name: str
    text: str
    emotional_state: str | None = None
    reaction: str | None = None
    cognitive_beat: str | None = None
    tone_cue: str | None = None
    formatted_line: str = Field(
        description="Full line with bracket tags for TTS e.g. [nervous] [pauses] I... I can't do this."
    )


class TaggedNarrationLine(BaseModel):
    id: str
    text: str
    tone_cue: str | None = None
    emotional_state: str | None = None
    formatted_line: str


class ScreenplayScene(BaseModel):
    sequence_number: int
    title: str
    narrative_purpose: str
    location: str | None = None
    emotional_arc: str | None = None
    dopamine_intensity: float = Field(default=5.0, ge=0.0, le=10.0)
    dialogue: list[TaggedDialogueLine] = Field(default_factory=list)
    narration: list[TaggedNarrationLine] = Field(default_factory=list)


class Screenplay(BaseModel):
    version: int
    title: str
    analysis: ScriptAnalysis
    parameters: ScreenplayParameters
    scenes: list[ScreenplayScene]
    generation_notes: str | None = None

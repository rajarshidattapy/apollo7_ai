from uuid import UUID

from pydantic import BaseModel

from app.domain.screenplay import (
    COGNITIVE_BEATS,
    EMOTIONAL_STATES,
    GENRE_OPTIONS,
    REACTIONS,
    TONE_CUES,
    Screenplay,
    ScreenplayParameters,
    ScriptAnalysis,
)


class TagVocabularyResponse(BaseModel):
    emotional_states: list[str]
    reactions: list[str]
    cognitive_beats: list[str]
    tone_cues: list[str]
    genres: list[str]


class ScriptAnalysisResponse(BaseModel):
    project_id: UUID
    version: int
    analysis: ScriptAnalysis
    parameters: ScreenplayParameters


class ScreenplayResponse(BaseModel):
    screenplay: Screenplay


class ScreenplayGenerateResponse(BaseModel):
    screenplay: Screenplay
    warnings: list[str] = []


TAG_VOCABULARY = TagVocabularyResponse(
    emotional_states=EMOTIONAL_STATES,
    reactions=REACTIONS,
    cognitive_beats=COGNITIVE_BEATS,
    tone_cues=TONE_CUES,
    genres=GENRE_OPTIONS,
)

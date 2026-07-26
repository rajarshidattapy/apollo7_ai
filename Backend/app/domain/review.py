from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.enums import IssueCategory, IssueSeverity, RevisionTarget


class ReviewScores(BaseModel):
    narrative_alignment: float = Field(ge=0.0, le=10.0)
    character_consistency: float = Field(ge=0.0, le=10.0)
    emotional_delivery: float = Field(ge=0.0, le=10.0)
    visual_quality: float = Field(ge=0.0, le=10.0)
    audio_quality: float = Field(ge=0.0, le=10.0)
    pacing: float = Field(ge=0.0, le=10.0)
    synchronization: float = Field(ge=0.0, le=10.0)
    continuity: float = Field(ge=0.0, le=10.0)
    localization_quality: float = Field(ge=0.0, le=10.0)


class ReviewIssue(BaseModel):
    category: IssueCategory
    severity: IssueSeverity
    start_time: float | None = None
    end_time: float | None = None
    asset_ids: list[UUID] = Field(default_factory=list)
    description: str
    evidence: str
    target_service: RevisionTarget
    correction_instruction: str
    preserve: list[str] = Field(default_factory=list)

class DirectorReview(BaseModel):
    id: UUID
    project_id: UUID
    scene_id: UUID
    generation_version: int
    scores: ReviewScores
    overall_score: float
    approved: bool
    confidence: float
    issues: list[ReviewIssue]
    summary: str


class CriticReview(BaseModel):
    id: UUID
    project_id: UUID
    scene_id: UUID | None = None
    hook_strength: float
    narrative_clarity: float
    emotional_impact: float
    audience_engagement: float
    pacing_score: float
    strengths: list[str]
    weaknesses: list[str]
    engagement_risks: list[str]
    suggested_improvements: list[str]
    summary: str

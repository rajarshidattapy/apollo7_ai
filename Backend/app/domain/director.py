"""AI Director domain — creative vision, review, and recalibration contracts."""

from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.enums import IssueCategory, IssueSeverity, RevisionTarget
from app.domain.review import ReviewIssue, ReviewScores


class CreativeVision(BaseModel):
    """Project-level creative intent established before / during production."""

    project_id: UUID
    logline_vision: str
    emotional_journey: list[str] = Field(
        default_factory=list,
        description="How audience feeling should evolve across the story",
    )
    visual_language: list[str] = Field(default_factory=list)
    audio_language: list[str] = Field(default_factory=list)
    pacing_strategy: str | None = None
    genre_tone_notes: str | None = None
    continuity_priorities: list[str] = Field(default_factory=list)
    evaluation_strictness: str = Field(
        default="cinematic",
        description="social_clip | cinematic | audio_drama",
    )
    locked_rules: list[str] = Field(
        default_factory=list,
        description="Rules creators locked that must not be regenerated away",
    )


class SceneDirectionPlan(BaseModel):
    scene_sequence: int | None = None
    narrative_purpose: str
    emotional_objective: str
    pacing: str | None = None
    visual_composition: list[str] = Field(default_factory=list)
    camera_notes: list[str] = Field(default_factory=list)
    performance_notes: list[str] = Field(default_factory=list)
    dialogue_delivery: list[str] = Field(default_factory=list)
    soundscape: list[str] = Field(default_factory=list)
    transition_out: str | None = None
    expected_duration_seconds: float | None = None


class TechnicalMetrics(BaseModel):
    """Deterministic evaluator results — never invented by the LLM."""

    loudness_lufs: float | None = None
    peak_db: float | None = None
    clipping_detected: bool | None = None
    silence_ratio: float | None = None
    speaking_rate_wpm: float | None = None
    blur_score: float | None = None
    black_frame_ratio: float | None = None
    brightness_jump_score: float | None = None
    sync_score: float | None = None
    hard_technical_failure: bool = False
    notes: list[str] = Field(default_factory=list)


class CorrectionInstruction(BaseModel):
    target_service: RevisionTarget
    category: IssueCategory
    severity: IssueSeverity
    start_time: float | None = None
    end_time: float | None = None
    instruction: str
    preserve: list[str] = Field(default_factory=list)
    evidence: str | None = None


class DirectorReviewResult(BaseModel):
    """Full director review output for one scene generation attempt."""

    id: UUID
    project_id: UUID
    scene_id: UUID
    generation_version: int
    scores: ReviewScores
    overall_score: float = Field(ge=0.0, le=10.0)
    approved: bool
    confidence: float = Field(ge=0.0, le=1.0)
    issues: list[ReviewIssue] = Field(default_factory=list)
    corrections: list[CorrectionInstruction] = Field(default_factory=list)
    summary: str
    scene_direction: SceneDirectionPlan | None = None
    technical_metrics_used: TechnicalMetrics | None = None
    revision_count: int = 0
    escalate_to_human: bool = False
    evidence_highlights: list[str] = Field(default_factory=list)
    llm_recommended_approve: bool = Field(
        default=False,
        exclude=True,
        description="Raw LLM approve suggestion before policy; not persisted",
    )


class RecalibrationResult(BaseModel):
    """Compare previous vs revised generation and decide next action."""

    scene_id: UUID
    previous_review_id: UUID
    new_review: DirectorReviewResult
    improved: bool
    residual_issues: list[str] = Field(default_factory=list)
    new_inconsistencies: list[str] = Field(default_factory=list)
    recommendation: str = Field(
        description="approve | revise_again | escalate_human"
    )
    comparison_summary: str


class DirectorVisionLLMOutput(BaseModel):
    logline_vision: str
    emotional_journey: list[str]
    visual_language: list[str]
    audio_language: list[str]
    pacing_strategy: str
    genre_tone_notes: str
    continuity_priorities: list[str]
    evaluation_strictness: str = "cinematic"
    locked_rules: list[str] = Field(default_factory=list)


class DirectorReviewLLMOutput(BaseModel):
    scores: ReviewScores
    overall_score: float
    recommended_approve: bool
    confidence: float
    issues: list[ReviewIssue]
    corrections: list[CorrectionInstruction]
    summary: str
    scene_direction: SceneDirectionPlan | None = None
    evidence_highlights: list[str] = Field(default_factory=list)


class RecalibrationLLMOutput(BaseModel):
    improved: bool
    residual_issues: list[str]
    new_inconsistencies: list[str]
    recommendation: str
    comparison_summary: str
    revised_scores: ReviewScores
    revised_overall_score: float
    revised_recommended_approve: bool
    revised_confidence: float
    revised_issues: list[ReviewIssue] = Field(default_factory=list)
    revised_corrections: list[CorrectionInstruction] = Field(default_factory=list)
    revised_summary: str


class ContinuityBreach(BaseModel):
    """Cross-scene inconsistency the Director wants fixed or escalated to humans."""

    category: IssueCategory = IssueCategory.CONTINUITY
    severity: IssueSeverity
    scene_ids: list[UUID] = Field(default_factory=list)
    description: str
    evidence: str
    target_service: RevisionTarget = RevisionTarget.SCENE_COMPOSITION
    correction_instruction: str
    preserve: list[str] = Field(default_factory=list)
    requires_human: bool = False


class ProjectContinuityReport(BaseModel):
    """Episode / project-level consistency review across all scenes."""

    id: UUID
    project_id: UUID
    character_consistency_score: float = Field(ge=0.0, le=10.0)
    wardrobe_prop_score: float = Field(ge=0.0, le=10.0)
    emotional_arc_score: float = Field(ge=0.0, le=10.0)
    lighting_style_score: float = Field(ge=0.0, le=10.0)
    audio_grammar_score: float = Field(ge=0.0, le=10.0)
    global_pacing_score: float = Field(ge=0.0, le=10.0)
    narrative_information_score: float = Field(ge=0.0, le=10.0)
    overall_consistency_score: float = Field(ge=0.0, le=10.0)
    confidence: float = Field(ge=0.0, le=1.0)
    breaches: list[ContinuityBreach] = Field(default_factory=list)
    corrections: list[CorrectionInstruction] = Field(default_factory=list)
    summary: str
    recommended_action: str = Field(
        description="approve_project | revise_scenes | escalate_human"
    )
    escalate_to_human: bool = False
    human_override_applied: bool = False
    human_notes: str | None = None


class ProjectContinuityLLMOutput(BaseModel):
    character_consistency_score: float
    wardrobe_prop_score: float
    emotional_arc_score: float
    lighting_style_score: float
    audio_grammar_score: float
    global_pacing_score: float
    narrative_information_score: float
    overall_consistency_score: float
    confidence: float
    breaches: list[ContinuityBreach] = Field(default_factory=list)
    corrections: list[CorrectionInstruction] = Field(default_factory=list)
    summary: str
    recommended_action: str


class HumanDirectorOverride(BaseModel):
    """Creator / human layer decision that overrides or steers the Director."""

    action: str = Field(
        description=(
            "approve_scene | reject_scene | lock_scene | approve_continuity | "
            "reject_continuity | apply_corrections | update_locked_rules"
        )
    )
    scene_id: UUID | None = None
    review_id: UUID | None = None
    continuity_report_id: UUID | None = None
    notes: str | None = None
    locked_rules: list[str] = Field(default_factory=list)
    corrections: list[CorrectionInstruction] = Field(default_factory=list)
    force_approve: bool = False

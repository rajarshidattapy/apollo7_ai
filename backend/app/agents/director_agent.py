"""AI Director agent — creative vision, multimodal review, recalibration."""

from __future__ import annotations

import json
from uuid import UUID, uuid4

from app.agents.base import AgentContext, AgentResult
from app.agents.prompts.director_prompts import (
    DIRECTOR_CONTINUITY_SYSTEM,
    DIRECTOR_CONTINUITY_USER,
    DIRECTOR_RECALIBRATE_SYSTEM,
    DIRECTOR_RECALIBRATE_USER,
    DIRECTOR_REVIEW_SYSTEM,
    DIRECTOR_REVIEW_USER,
    DIRECTOR_VISION_SYSTEM,
    DIRECTOR_VISION_USER,
)
from app.config import settings
from app.domain.director import (
    ContinuityBreach,
    CorrectionInstruction,
    CreativeVision,
    DirectorReviewLLMOutput,
    DirectorReviewResult,
    DirectorVisionLLMOutput,
    ProjectContinuityLLMOutput,
    ProjectContinuityReport,
    RecalibrationLLMOutput,
    RecalibrationResult,
    SceneDirectionPlan,
    TechnicalMetrics,
)
from app.domain.enums import IssueCategory, IssueSeverity, RevisionTarget
from app.domain.review import ReviewIssue, ReviewScores
from app.integrations.llm.client import is_openai_configured
from app.integrations.llm.structured_output import complete_structured

PROMPT_VERSION = "director_agent_v2"


def _dumps(obj: object, limit: int = 60000) -> str:
    return json.dumps(obj, indent=2, default=str)[:limit]


def _director_model() -> str:
    return settings.openai_reasoning_model


class DirectorAgent:
    name = "director_agent"

    async def establish_vision(self, context: AgentContext) -> AgentResult[CreativeVision]:
        title = context.inputs.get("title") or "Untitled"
        genre = context.inputs.get("genre")
        audience = context.inputs.get("audience")
        preferences = context.inputs.get("preferences") or {}
        screenplay = context.inputs.get("screenplay") or {}
        style = context.inputs.get("style") or {}

        if is_openai_configured():
            llm = await self._vision_openai(
                title, genre, audience, preferences, screenplay, style
            )
            data = llm.data
        else:
            llm = self._vision_mock(title, genre, audience)
            data = llm.data

        vision = CreativeVision(
            project_id=context.project_id,
            logline_vision=data.logline_vision,
            emotional_journey=data.emotional_journey,
            visual_language=data.visual_language,
            audio_language=data.audio_language,
            pacing_strategy=data.pacing_strategy,
            genre_tone_notes=data.genre_tone_notes,
            continuity_priorities=data.continuity_priorities,
            evaluation_strictness=data.evaluation_strictness or "cinematic",
            locked_rules=data.locked_rules,
        )
        return AgentResult(
            data=vision,
            model=llm.model,
            prompt_version=PROMPT_VERSION,
            input_tokens=llm.input_tokens,
            output_tokens=llm.output_tokens,
            latency_ms=llm.latency_ms,
            warnings=llm.warnings,
        )

    async def review_scene(self, context: AgentContext) -> AgentResult[DirectorReviewResult]:
        review_id = uuid4()
        project_id: UUID = context.project_id
        scene_id: UUID = context.inputs["scene_id"]
        generation_version = int(context.inputs.get("generation_version") or 1)
        revision_count = int(context.inputs.get("revision_count") or 0)
        min_score = float(context.inputs.get("min_score") or 7.5)
        metrics_raw = context.inputs.get("technical_metrics")
        metrics = (
            TechnicalMetrics.model_validate(metrics_raw)
            if metrics_raw
            else None
        )

        if is_openai_configured():
            llm = await self._review_openai(context)
            parsed = llm.data
        else:
            llm = self._review_mock(context)
            parsed = llm.data

        issues = parsed.issues
        corrections = parsed.corrections or [
            CorrectionInstruction(
                target_service=i.target_service,
                category=i.category,
                severity=i.severity,
                start_time=i.start_time,
                end_time=i.end_time,
                instruction=i.correction_instruction,
                preserve=i.preserve,
                evidence=i.evidence,
            )
            for i in issues
        ]

        result = DirectorReviewResult(
            id=review_id,
            project_id=project_id,
            scene_id=scene_id,
            generation_version=generation_version,
            scores=parsed.scores,
            overall_score=parsed.overall_score,
            approved=False,  # service applies approval policy
            confidence=parsed.confidence,
            issues=issues,
            corrections=corrections,
            summary=parsed.summary,
            scene_direction=parsed.scene_direction,
            technical_metrics_used=metrics,
            revision_count=revision_count,
            escalate_to_human=False,
            evidence_highlights=parsed.evidence_highlights,
            llm_recommended_approve=parsed.recommended_approve,
        )
        _ = min_score

        return AgentResult(
            data=result,
            model=llm.model,
            prompt_version=PROMPT_VERSION,
            input_tokens=llm.input_tokens,
            output_tokens=llm.output_tokens,
            latency_ms=llm.latency_ms,
            warnings=llm.warnings,
        )

    async def recalibrate(self, context: AgentContext) -> AgentResult[RecalibrationResult]:
        previous = context.inputs["previous_review"]
        scene_id: UUID = context.inputs["scene_id"]
        previous_review_id: UUID = context.inputs["previous_review_id"]
        generation_version = int(context.inputs.get("generation_version") or 1)
        revision_count = int(context.inputs.get("revision_count") or 0)
        metrics_raw = context.inputs.get("technical_metrics")
        metrics = (
            TechnicalMetrics.model_validate(metrics_raw) if metrics_raw else None
        )

        if is_openai_configured():
            llm = await self._recalibrate_openai(context)
            parsed = llm.data
        else:
            llm = self._recalibrate_mock(context)
            parsed = llm.data

        new_review = DirectorReviewResult(
            id=uuid4(),
            project_id=context.project_id,
            scene_id=scene_id,
            generation_version=generation_version,
            scores=parsed.revised_scores,
            overall_score=parsed.revised_overall_score,
            approved=False,
            confidence=parsed.revised_confidence,
            issues=parsed.revised_issues,
            corrections=parsed.revised_corrections
            or [
                CorrectionInstruction(
                    target_service=i.target_service,
                    category=i.category,
                    severity=i.severity,
                    start_time=i.start_time,
                    end_time=i.end_time,
                    instruction=i.correction_instruction,
                    preserve=i.preserve,
                    evidence=i.evidence,
                )
                for i in parsed.revised_issues
            ],
            summary=parsed.revised_summary,
            technical_metrics_used=metrics,
            revision_count=revision_count,
            escalate_to_human=parsed.recommendation == "escalate_human",
            evidence_highlights=parsed.residual_issues[:5],
            llm_recommended_approve=parsed.revised_recommended_approve,
        )

        result = RecalibrationResult(
            scene_id=scene_id,
            previous_review_id=previous_review_id,
            new_review=new_review,
            improved=parsed.improved,
            residual_issues=parsed.residual_issues,
            new_inconsistencies=parsed.new_inconsistencies,
            recommendation=parsed.recommendation,
            comparison_summary=parsed.comparison_summary,
        )
        _ = previous
        return AgentResult(
            data=result,
            model=llm.model,
            prompt_version=PROMPT_VERSION,
            input_tokens=llm.input_tokens,
            output_tokens=llm.output_tokens,
            latency_ms=llm.latency_ms,
            warnings=llm.warnings,
        )

    async def review_project_continuity(
        self, context: AgentContext
    ) -> AgentResult[ProjectContinuityReport]:
        report_id = uuid4()
        min_score = float(context.inputs.get("min_score") or 7.5)

        if is_openai_configured():
            llm = await self._continuity_openai(context)
            parsed = llm.data
        else:
            llm = self._continuity_mock(context)
            parsed = llm.data

        escalate = (
            parsed.recommended_action == "escalate_human"
            or any(b.requires_human for b in parsed.breaches)
            or parsed.overall_consistency_score < min_score
        )
        if escalate and parsed.recommended_action == "approve_project":
            recommended = "escalate_human"
        else:
            recommended = parsed.recommended_action

        report = ProjectContinuityReport(
            id=report_id,
            project_id=context.project_id,
            character_consistency_score=parsed.character_consistency_score,
            wardrobe_prop_score=parsed.wardrobe_prop_score,
            emotional_arc_score=parsed.emotional_arc_score,
            lighting_style_score=parsed.lighting_style_score,
            audio_grammar_score=parsed.audio_grammar_score,
            global_pacing_score=parsed.global_pacing_score,
            narrative_information_score=parsed.narrative_information_score,
            overall_consistency_score=parsed.overall_consistency_score,
            confidence=parsed.confidence,
            breaches=parsed.breaches,
            corrections=parsed.corrections
            or [
                CorrectionInstruction(
                    target_service=b.target_service,
                    category=b.category,
                    severity=b.severity,
                    instruction=b.correction_instruction,
                    preserve=b.preserve,
                    evidence=b.evidence,
                )
                for b in parsed.breaches
            ],
            summary=parsed.summary,
            recommended_action=recommended,
            escalate_to_human=escalate or recommended == "escalate_human",
        )
        return AgentResult(
            data=report,
            model=llm.model,
            prompt_version=PROMPT_VERSION,
            input_tokens=llm.input_tokens,
            output_tokens=llm.output_tokens,
            latency_ms=llm.latency_ms,
            warnings=llm.warnings,
        )

    async def _vision_openai(
        self,
        title: str,
        genre: str | None,
        audience: str | None,
        preferences: dict,
        screenplay: dict,
        style: dict,
    ) -> AgentResult[DirectorVisionLLMOutput]:
        user_prompt = DIRECTOR_VISION_USER.format(
            title=title,
            genre=genre or "unspecified",
            audience=audience or "general",
            preferences_json=_dumps(preferences, 8000),
            screenplay_json=_dumps(screenplay, 50000),
            style_json=_dumps(style, 8000),
        )
        parsed, usage = await complete_structured(
            system_prompt=DIRECTOR_VISION_SYSTEM,
            user_prompt=user_prompt,
            output_model=DirectorVisionLLMOutput,
            model=_director_model(),
        )
        return AgentResult(
            data=parsed,
            model=usage.model,
            prompt_version=PROMPT_VERSION,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            latency_ms=usage.latency_ms,
        )

    def _vision_mock(
        self, title: str, genre: str | None, audience: str | None
    ) -> AgentResult[DirectorVisionLLMOutput]:
        g = (genre or "drama").lower()
        return AgentResult(
            data=DirectorVisionLLMOutput(
                logline_vision=(
                    f"Tell '{title}' as a coherent cinematic experience where every "
                    f"scene serves the emotional arc of a {g} for {audience or 'a general audience'}."
                ),
                emotional_journey=[
                    "Curiosity and gentle invitation",
                    "Rising tension and stakes",
                    "Emotional peak / revelation",
                    "Release and lasting aftertaste",
                ],
                visual_language=[
                    "Motivated practical lighting",
                    "Composition that guides eye to emotional subject",
                    "Camera distance that matches intimacy of the beat",
                ],
                audio_language=[
                    "Dialogue leads; music supports emotion without drowning speech",
                    "Ambience establishes place before intensifying plot",
                    "Pauses as punctuation for fear, wonder, or resolve",
                ],
                pacing_strategy="Build slowly, accelerate into climax, leave space for landing.",
                genre_tone_notes=f"Honor {g} conventions without flattening character specificity.",
                continuity_priorities=[
                    "Wardrobe and props across adjacent scenes",
                    "Emotional escalation must feel earned",
                    "Lighting grammar consistency within location",
                ],
                evaluation_strictness="cinematic",
                locked_rules=[],
            ),
            model="mock",
            prompt_version=PROMPT_VERSION,
        )

    async def _review_openai(self, context: AgentContext) -> AgentResult[DirectorReviewLLMOutput]:
        user_prompt = DIRECTOR_REVIEW_USER.format(
            title=context.inputs.get("title") or "Untitled",
            scene_id=str(context.inputs["scene_id"]),
            generation_version=context.inputs.get("generation_version") or 1,
            revision_count=context.inputs.get("revision_count") or 0,
            min_score=context.inputs.get("min_score") or 7.5,
            vision_json=_dumps(context.inputs.get("vision") or {}, 12000),
            scene_json=_dumps(context.inputs.get("scene") or {}, 20000),
            continuity_context_json=_dumps(
                context.inputs.get("continuity_context") or {}, 20000
            ),
            assets_json=_dumps(context.inputs.get("asset_urls") or [], 8000),
            transcript_json=_dumps(context.inputs.get("transcript") or [], 12000),
            metrics_json=_dumps(context.inputs.get("technical_metrics") or {}, 4000),
            notes=context.inputs.get("notes") or "(none)",
        )
        parsed, usage = await complete_structured(
            system_prompt=DIRECTOR_REVIEW_SYSTEM,
            user_prompt=user_prompt,
            output_model=DirectorReviewLLMOutput,
            model=_director_model(),
        )
        return AgentResult(
            data=parsed,
            model=usage.model,
            prompt_version=PROMPT_VERSION,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            latency_ms=usage.latency_ms,
        )

    def _review_mock(self, context: AgentContext) -> AgentResult[DirectorReviewLLMOutput]:
        metrics = context.inputs.get("technical_metrics") or {}
        hard_fail = bool(metrics.get("hard_technical_failure"))
        assets = context.inputs.get("asset_urls") or []
        has_assets = bool(assets)

        base = 8.2 if has_assets and not hard_fail else 6.4
        if hard_fail:
            base = 4.0

        scores = ReviewScores(
            narrative_alignment=min(10.0, base + 0.6),
            character_consistency=min(10.0, base + 0.3),
            emotional_delivery=max(0.0, base - 1.2),
            visual_quality=min(10.0, base + 0.1),
            audio_quality=max(0.0, base - 0.4),
            pacing=min(10.0, base),
            synchronization=min(10.0, base + 0.2),
            continuity=min(10.0, base + 0.4),
            localization_quality=min(10.0, base + 0.5),
        )
        overall = round(sum(scores.model_dump().values()) / 9, 2)

        issues: list[ReviewIssue] = []
        corrections: list[CorrectionInstruction] = []
        if hard_fail or overall < 7.5:
            issue = ReviewIssue(
                category=IssueCategory.EMOTION if not hard_fail else IssueCategory.AUDIO,
                severity=IssueSeverity.CRITICAL if hard_fail else IssueSeverity.HIGH,
                start_time=0.0,
                end_time=6.0,
                description=(
                    "Hard technical failure reported by metrics."
                    if hard_fail
                    else "Emotional delivery undersells the beat described in the scene plan."
                ),
                evidence=(
                    "technical_metrics.hard_technical_failure=true"
                    if hard_fail
                    else "Mock review: dialogue/performance feels flatter than scene emotional objective."
                ),
                target_service=(
                    RevisionTarget.AUDIO_GENERATION
                    if hard_fail
                    else RevisionTarget.VIDEO_GENERATION
                ),
                correction_instruction=(
                    "Fix clipping/silence/broken frames before creative re-review."
                    if hard_fail
                    else "Regenerate the primary performance beat with clearer emotional intent; preserve wardrobe and framing that already match continuity."
                ),
                preserve=["approved character reference", "location lighting grammar"],
            )
            issues.append(issue)
            corrections.append(
                CorrectionInstruction(
                    target_service=issue.target_service,
                    category=issue.category,
                    severity=issue.severity,
                    start_time=issue.start_time,
                    end_time=issue.end_time,
                    instruction=issue.correction_instruction,
                    preserve=issue.preserve,
                    evidence=issue.evidence,
                )
            )

        return AgentResult(
            data=DirectorReviewLLMOutput(
                scores=scores,
                overall_score=overall,
                recommended_approve=overall >= 7.5 and not hard_fail and not issues,
                confidence=0.55 if not has_assets else 0.72,
                issues=issues,
                corrections=corrections,
                summary=(
                    "Mock director review — provide asset URLs and technical_metrics for richer scoring."
                    if not has_assets
                    else f"Mock director review overall={overall}."
                ),
                scene_direction=SceneDirectionPlan(
                    narrative_purpose="Advance story beat as planned",
                    emotional_objective="Match screenplay emotional intent",
                    pacing="Hold on key reaction; cut on motivation",
                    visual_composition=["Subject-weighted frame", "Readable silhouette"],
                    camera_notes=["Prefer motivated moves over decorative ones"],
                    performance_notes=["Subtext before volume"],
                    dialogue_delivery=["Clear diction; breathe before turn"],
                    soundscape=["Dialogue lead", "Supportive ambience"],
                ),
                evidence_highlights=[i.evidence for i in issues] or ["No critical issues in mock pass"],
            ),
            model="mock",
            prompt_version=PROMPT_VERSION,
        )

    async def _recalibrate_openai(
        self, context: AgentContext
    ) -> AgentResult[RecalibrationLLMOutput]:
        user_prompt = DIRECTOR_RECALIBRATE_USER.format(
            scene_id=str(context.inputs["scene_id"]),
            previous_review_json=_dumps(context.inputs.get("previous_review") or {}, 25000),
            continuity_context_json=_dumps(
                context.inputs.get("continuity_context") or {}, 15000
            ),
            assets_json=_dumps(context.inputs.get("asset_urls") or [], 8000),
            transcript_json=_dumps(context.inputs.get("transcript") or [], 12000),
            metrics_json=_dumps(context.inputs.get("technical_metrics") or {}, 4000),
            max_revisions=context.inputs.get("max_revisions") or 2,
            revision_count=context.inputs.get("revision_count") or 0,
            min_score=context.inputs.get("min_score") or 7.5,
        )
        parsed, usage = await complete_structured(
            system_prompt=DIRECTOR_RECALIBRATE_SYSTEM,
            user_prompt=user_prompt,
            output_model=RecalibrationLLMOutput,
            model=_director_model(),
        )
        return AgentResult(
            data=parsed,
            model=usage.model,
            prompt_version=PROMPT_VERSION,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            latency_ms=usage.latency_ms,
        )

    def _recalibrate_mock(
        self, context: AgentContext
    ) -> AgentResult[RecalibrationLLMOutput]:
        prev = context.inputs.get("previous_review") or {}
        prev_scores = prev.get("scores") or {}
        revision_count = int(context.inputs.get("revision_count") or 0)
        max_revisions = int(context.inputs.get("max_revisions") or 2)
        metrics = context.inputs.get("technical_metrics") or {}
        hard_fail = bool(metrics.get("hard_technical_failure"))

        def bump(key: str, delta: float = 0.8) -> float:
            return min(10.0, float(prev_scores.get(key, 6.0)) + delta)

        scores = ReviewScores(
            narrative_alignment=bump("narrative_alignment", 0.4),
            character_consistency=bump("character_consistency", 0.3),
            emotional_delivery=bump("emotional_delivery", 1.2),
            visual_quality=bump("visual_quality", 0.5),
            audio_quality=bump("audio_quality", 0.6),
            pacing=bump("pacing", 0.4),
            synchronization=bump("synchronization", 0.3),
            continuity=bump("continuity", 0.2),
            localization_quality=bump("localization_quality", 0.2),
        )
        overall = round(sum(scores.model_dump().values()) / 9, 2)
        approve = overall >= float(context.inputs.get("min_score") or 7.5) and not hard_fail
        if hard_fail:
            recommendation = (
                "escalate_human" if revision_count >= max_revisions else "revise_again"
            )
        elif approve:
            recommendation = "approve"
        elif revision_count >= max_revisions:
            recommendation = "escalate_human"
        else:
            recommendation = "revise_again"

        issues: list[ReviewIssue] = []
        corrections: list[CorrectionInstruction] = []
        if not approve:
            issue = ReviewIssue(
                category=IssueCategory.PACING,
                severity=IssueSeverity.MEDIUM,
                description="Residual pacing softness after revision.",
                evidence="Mock recalibration: still slightly under target energy.",
                target_service=RevisionTarget.FINAL_EDITING,
                correction_instruction="Tighten middle beats; preserve corrected emotional delivery.",
                preserve=["corrected emotional delivery"],
            )
            issues.append(issue)
            corrections.append(
                CorrectionInstruction(
                    target_service=issue.target_service,
                    category=issue.category,
                    severity=issue.severity,
                    instruction=issue.correction_instruction,
                    preserve=issue.preserve,
                    evidence=issue.evidence,
                )
            )

        return AgentResult(
            data=RecalibrationLLMOutput(
                improved=True,
                residual_issues=[i.description for i in issues],
                new_inconsistencies=[],
                recommendation=recommendation,
                comparison_summary=(
                    f"Mock recalibration improved overall to {overall}; "
                    f"recommend {recommendation}."
                ),
                revised_scores=scores,
                revised_overall_score=overall,
                revised_recommended_approve=approve,
                revised_confidence=0.7,
                revised_issues=issues,
                revised_corrections=corrections,
                revised_summary=f"Revised generation scored {overall}/10 after recalibration.",
            ),
            model="mock",
            prompt_version=PROMPT_VERSION,
        )

    async def _continuity_openai(
        self, context: AgentContext
    ) -> AgentResult[ProjectContinuityLLMOutput]:
        user_prompt = DIRECTOR_CONTINUITY_USER.format(
            title=context.inputs.get("title") or "Untitled",
            genre=context.inputs.get("genre") or "unspecified",
            vision_json=_dumps(context.inputs.get("vision") or {}, 12000),
            screenplay_json=_dumps(context.inputs.get("screenplay") or {}, 40000),
            scenes_json=_dumps(context.inputs.get("scenes") or [], 30000),
            reviews_json=_dumps(context.inputs.get("reviews") or [], 25000),
            assets_index_json=_dumps(context.inputs.get("assets_index") or {}, 10000),
            human_json=_dumps(context.inputs.get("human") or {}, 5000),
            min_score=context.inputs.get("min_score") or 7.5,
        )
        parsed, usage = await complete_structured(
            system_prompt=DIRECTOR_CONTINUITY_SYSTEM,
            user_prompt=user_prompt,
            output_model=ProjectContinuityLLMOutput,
            model=_director_model(),
        )
        return AgentResult(
            data=parsed,
            model=usage.model,
            prompt_version=PROMPT_VERSION,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            latency_ms=usage.latency_ms,
        )

    def _continuity_mock(
        self, context: AgentContext
    ) -> AgentResult[ProjectContinuityLLMOutput]:
        scenes = context.inputs.get("scenes") or []
        reviews = context.inputs.get("reviews") or []
        multi = len(scenes) > 1
        score = 8.4 if multi else 7.8
        breaches: list[ContinuityBreach] = []
        corrections: list[CorrectionInstruction] = []
        if multi and len(reviews) >= 1:
            breach = ContinuityBreach(
                severity=IssueSeverity.MEDIUM,
                scene_ids=[],
                description=(
                    "Mock continuity watch: verify wardrobe/prop and emotional-arc "
                    "continuity across adjacent scenes before final approval."
                ),
                evidence="Project has multiple scenes; human should confirm arc consistency.",
                target_service=RevisionTarget.SCENE_COMPOSITION,
                correction_instruction=(
                    "Cross-check character wardrobe and emotional progression between "
                    "scene N and N+1; regenerate only the inconsistent beat."
                ),
                preserve=["approved character identity", "locked creative vision rules"],
                requires_human=True,
            )
            breaches.append(breach)
            corrections.append(
                CorrectionInstruction(
                    target_service=breach.target_service,
                    category=breach.category,
                    severity=breach.severity,
                    instruction=breach.correction_instruction,
                    preserve=breach.preserve,
                    evidence=breach.evidence,
                )
            )
            score = 7.2

        action = "escalate_human" if breaches else "approve_project"
        return AgentResult(
            data=ProjectContinuityLLMOutput(
                character_consistency_score=score,
                wardrobe_prop_score=score - 0.2,
                emotional_arc_score=score - 0.4,
                lighting_style_score=score,
                audio_grammar_score=score + 0.1,
                global_pacing_score=score - 0.3,
                narrative_information_score=score,
                overall_consistency_score=round(score - 0.1, 2),
                confidence=0.6,
                breaches=breaches,
                corrections=corrections,
                summary=(
                    "Mock project continuity review — escalate ambiguous continuity "
                    "calls to the human layer for recalibration."
                ),
                recommended_action=action,
            ),
            model="mock",
            prompt_version=PROMPT_VERSION,
        )


director_agent = DirectorAgent()

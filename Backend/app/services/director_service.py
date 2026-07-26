"""AI Director service — vision, scene review, recalibration, revision jobs."""

from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from app.agents.base import AgentContext
from app.agents.director_agent import director_agent
from app.config import settings
from app.core.errors import AppError
from app.domain.director import (
    CorrectionInstruction,
    CreativeVision,
    DirectorReviewResult,
    HumanDirectorOverride,
    ProjectContinuityReport,
    RecalibrationResult,
    TechnicalMetrics,
)
from app.domain.enums import (
    GenerationType,
    IssueCategory,
    IssueSeverity,
    ProjectStatus,
    RevisionTarget,
    SceneStatus,
)
from app.domain.production_bible import ProjectProductionBible
from app.models.orm import (
    AgentRunORM,
    DirectorReviewORM,
    ProjectORM,
    RevisionJobORM,
    SceneORM,
)
from app.orchestration.engine import orchestration_engine
from app.orchestration.revision_router import revision_router
from app.services.generation_service import generation_service
from app.services.screenplay_service import screenplay_service

REVISION_TARGET_TO_JOBS: dict[RevisionTarget, list[GenerationType]] = {
    RevisionTarget.AUDIO_GENERATION: [
        GenerationType.NARRATION,
        GenerationType.CHARACTER_DIALOGUE,
        GenerationType.BACKGROUND_MUSIC,
        GenerationType.SOUND_EFFECTS,
    ],
    RevisionTarget.VIDEO_GENERATION: [
        GenerationType.VIDEO_SHOT,
        GenerationType.STORYBOARD,
        GenerationType.CHARACTER_REFERENCE,
    ],
    RevisionTarget.SCENE_COMPOSITION: [GenerationType.SCENE_COMPOSITION],
    RevisionTarget.FINAL_EDITING: [GenerationType.FINAL_SCENE_RENDER],
}


def apply_approval_policy(
    review: DirectorReviewResult,
    *,
    min_score: float | None = None,
    max_revisions: int | None = None,
) -> DirectorReviewResult:
    """Spec §9.7 — scores + critical issues + technical hard fail + revision budget."""
    min_score = min_score if min_score is not None else settings.director_min_score
    max_revisions = (
        max_revisions if max_revisions is not None else settings.max_scene_revisions
    )
    metrics = review.technical_metrics_used
    hard_fail = bool(metrics and metrics.hard_technical_failure)
    has_critical = any(i.severity == IssueSeverity.CRITICAL for i in review.issues)

    approved = (
        not hard_fail
        and not has_critical
        and review.overall_score >= min_score
        and review.scores.narrative_alignment >= 8.0
        and review.scores.continuity >= 7.0
    )
    if (
        approved
        and not review.llm_recommended_approve
        and review.overall_score < min_score + 0.5
    ):
        approved = False

    escalate = (not approved) and review.revision_count >= max_revisions
    review.approved = approved
    review.escalate_to_human = escalate or review.escalate_to_human
    return review


class DirectorService:
    async def get_vision(self, project: ProjectORM) -> CreativeVision | None:
        raw = (project.creative_preferences or {}).get("director_vision")
        if not raw:
            return None
        return CreativeVision.model_validate(raw)

    async def save_vision(
        self, session: AsyncSession, project: ProjectORM, vision: CreativeVision
    ) -> CreativeVision:
        prefs = dict(project.creative_preferences or {})
        prefs["director_vision"] = vision.model_dump(mode="json")
        project.creative_preferences = prefs
        flag_modified(project, "creative_preferences")
        await session.flush()
        return vision

    async def establish_vision(
        self, session: AsyncSession, project: ProjectORM
    ) -> CreativeVision:
        screenplay = await screenplay_service.get_latest(session, project.id)
        style: dict = {}
        raw_bible = (project.creative_preferences or {}).get("production_bible")
        if raw_bible:
            try:
                style = ProjectProductionBible.model_validate(raw_bible).style.model_dump(
                    mode="json"
                )
            except Exception:
                style = {}

        ctx = AgentContext(
            project_id=project.id,
            workflow_run_id=project.current_workflow_run_id,
            inputs={
                "title": project.title,
                "genre": project.genre,
                "audience": project.target_audience,
                "preferences": project.creative_preferences or {},
                "screenplay": screenplay,
                "style": style,
            },
        )
        result = await director_agent.establish_vision(ctx)
        session.add(
            AgentRunORM(
                project_id=project.id,
                agent_name=director_agent.name,
                model=result.model,
                prompt_version=result.prompt_version,
                output={"action": "establish_vision"},
                latency_ms=result.latency_ms,
                input_tokens=result.input_tokens,
                output_tokens=result.output_tokens,
            )
        )
        return await self.save_vision(session, project, result.data)

    async def upsert_vision(
        self,
        session: AsyncSession,
        project: ProjectORM,
        updates: dict,
    ) -> CreativeVision:
        current = await self.get_vision(project)
        if not current:
            current = await self.establish_vision(session, project)
        data = current.model_dump(mode="json")
        for key, value in updates.items():
            if value is not None:
                data[key] = value
        data["project_id"] = str(project.id)
        vision = CreativeVision.model_validate(data)
        return await self.save_vision(session, project, vision)

    async def _revision_count(self, session: AsyncSession, scene_id: UUID) -> int:
        result = await session.execute(
            select(func.count())
            .select_from(RevisionJobORM)
            .where(RevisionJobORM.scene_id == scene_id)
        )
        return int(result.scalar_one() or 0)

    async def _build_continuity_context(
        self,
        session: AsyncSession,
        project: ProjectORM,
        scene_id: UUID | None = None,
    ) -> dict:
        """Sibling scenes + latest reviews + locked human rules for consistency."""
        vision = await self.get_vision(project)
        scenes_result = await session.execute(
            select(SceneORM).where(
                SceneORM.project_id == project.id,
                SceneORM.deleted_at.is_(None),
            )
        )
        scenes = scenes_result.scalars().all()
        sibling_summaries = []
        for s in scenes:
            if scene_id and s.id == scene_id:
                continue
            payload = s.payload or {}
            sibling_summaries.append(
                {
                    "scene_id": str(s.id),
                    "status": s.status,
                    "version": s.version,
                    "title": payload.get("title"),
                    "sequence": payload.get("sequence") or payload.get("scene_number"),
                    "emotional_objective": payload.get("emotional_objective"),
                    "visual_package": payload.get("visual_package"),
                    "location": payload.get("location"),
                    "characters": payload.get("characters"),
                }
            )

        reviews_result = await session.execute(
            select(DirectorReviewORM)
            .where(DirectorReviewORM.project_id == project.id)
            .order_by(DirectorReviewORM.created_at.desc())
        )
        latest_by_scene: dict[str, dict] = {}
        for r in reviews_result.scalars().all():
            key = str(r.scene_id)
            if key not in latest_by_scene:
                payload = r.payload or {}
                latest_by_scene[key] = {
                    "review_id": str(r.id),
                    "scene_id": key,
                    "generation_version": r.generation_version,
                    "overall_score": payload.get("overall_score"),
                    "approved": payload.get("approved"),
                    "summary": payload.get("summary"),
                    "issues": payload.get("issues") or [],
                    "continuity_score": (payload.get("scores") or {}).get("continuity"),
                    "character_consistency": (payload.get("scores") or {}).get(
                        "character_consistency"
                    ),
                }

        prefs = project.creative_preferences or {}
        return {
            "vision_continuity_priorities": (vision.continuity_priorities if vision else []),
            "locked_rules": (vision.locked_rules if vision else [])
            + list(prefs.get("director_locked_rules") or []),
            "human_notes": prefs.get("director_human_notes"),
            "sibling_scenes": sibling_summaries,
            "latest_reviews_by_scene": list(latest_by_scene.values()),
            "last_continuity_report": prefs.get("director_continuity_report"),
        }

    async def _transition_if_needed(
        self,
        session: AsyncSession,
        project: ProjectORM,
        target: ProjectStatus,
        event_type: str,
    ) -> None:
        current = ProjectStatus(project.status)
        if current == target:
            return
        # Bridge planning → generating → reviewing when jumping into director review
        if (
            target == ProjectStatus.REVIEWING_MEDIA
            and current == ProjectStatus.PLANNING_PRODUCTION
        ):
            await orchestration_engine.transition_project(
                session,
                project,
                ProjectStatus.GENERATING_MEDIA,
                project.current_workflow_run_id,
                event_type="director_review_bridge_generating",
            )
            current = ProjectStatus(project.status)
        if current == target:
            return
        await orchestration_engine.transition_project(
            session,
            project,
            target,
            project.current_workflow_run_id,
            event_type=event_type,
        )

    async def review_scene(
        self,
        session: AsyncSession,
        project: ProjectORM,
        scene_id: UUID,
        *,
        generation_version: int = 1,
        asset_urls: list[str] | None = None,
        transcript: list[dict] | None = None,
        technical_metrics: TechnicalMetrics | None = None,
        notes: str | None = None,
        create_revision_jobs: bool = True,
    ) -> tuple[DirectorReviewResult, list[dict]]:
        scene = await session.get(SceneORM, scene_id)
        if not scene or scene.project_id != project.id:
            raise AppError(code="SCENE_NOT_FOUND", message="Scene not found.", status_code=404)

        vision = await self.get_vision(project)
        if not vision:
            vision = await self.establish_vision(session, project)

        revision_count = await self._revision_count(session, scene_id)
        scene.status = SceneStatus.UNDER_DIRECTOR_REVIEW
        await self._transition_if_needed(
            session,
            project,
            ProjectStatus.REVIEWING_MEDIA,
            "director_review_started",
        )

        continuity_context = await self._build_continuity_context(
            session, project, scene_id
        )
        ctx = AgentContext(
            project_id=project.id,
            workflow_run_id=project.current_workflow_run_id,
            inputs={
                "title": project.title,
                "scene_id": scene_id,
                "generation_version": generation_version,
                "revision_count": revision_count,
                "min_score": settings.director_min_score,
                "vision": vision.model_dump(mode="json"),
                "scene": scene.payload or {},
                "continuity_context": continuity_context,
                "asset_urls": asset_urls or [],
                "transcript": transcript or [],
                "technical_metrics": (
                    technical_metrics.model_dump(mode="json") if technical_metrics else {}
                ),
                "notes": notes,
            },
        )
        agent_result = await director_agent.review_scene(ctx)
        review = apply_approval_policy(agent_result.data)

        session.add(
            AgentRunORM(
                project_id=project.id,
                agent_name=director_agent.name,
                model=agent_result.model,
                prompt_version=agent_result.prompt_version,
                output={
                    "action": "review_scene",
                    "scene_id": str(scene_id),
                    "overall_score": review.overall_score,
                    "approved": review.approved,
                },
                latency_ms=agent_result.latency_ms,
                input_tokens=agent_result.input_tokens,
                output_tokens=agent_result.output_tokens,
            )
        )
        session.add(
            DirectorReviewORM(
                id=review.id,
                project_id=project.id,
                scene_id=scene_id,
                generation_version=generation_version,
                payload=review.model_dump(mode="json"),
            )
        )

        revision_job_payloads: list[dict] = []
        if review.approved:
            scene.status = SceneStatus.APPROVED
        elif review.escalate_to_human:
            scene.status = SceneStatus.UNDER_DIRECTOR_REVIEW
            await self._transition_if_needed(
                session,
                project,
                ProjectStatus.AWAITING_HUMAN_REVIEW,
                "director_escalated_human",
            )
        else:
            scene.status = SceneStatus.REVISION_REQUIRED
            await self._transition_if_needed(
                session,
                project,
                ProjectStatus.REVISION_REQUIRED,
                "director_revision_required",
            )
            if create_revision_jobs:
                jobs = await self._persist_revision_jobs(
                    session, project.id, scene_id, review.corrections
                )
                revision_job_payloads = [
                    {
                        "id": str(j.id),
                        "target": j.target,
                        "status": j.status,
                        "instruction": j.instruction,
                        "preserve": j.preserve,
                    }
                    for j in jobs
                ]

        await session.flush()
        return review, revision_job_payloads

    async def recalibrate_scene(
        self,
        session: AsyncSession,
        project: ProjectORM,
        scene_id: UUID,
        *,
        previous_review_id: UUID,
        generation_version: int,
        asset_urls: list[str] | None = None,
        transcript: list[dict] | None = None,
        technical_metrics: TechnicalMetrics | None = None,
        create_revision_jobs: bool = True,
    ) -> tuple[RecalibrationResult, list[dict]]:
        scene = await session.get(SceneORM, scene_id)
        if not scene or scene.project_id != project.id:
            raise AppError(code="SCENE_NOT_FOUND", message="Scene not found.", status_code=404)

        prev_orm = await session.get(DirectorReviewORM, previous_review_id)
        if (
            not prev_orm
            or prev_orm.project_id != project.id
            or prev_orm.scene_id != scene_id
        ):
            raise AppError(
                code="DIRECTOR_REVIEW_NOT_FOUND",
                message="Previous director review not found for this scene.",
                status_code=404,
            )

        revision_count = await self._revision_count(session, scene_id)
        scene.status = SceneStatus.UNDER_DIRECTOR_REVIEW
        await self._transition_if_needed(
            session,
            project,
            ProjectStatus.REVIEWING_MEDIA,
            "director_recalibration_started",
        )

        continuity_context = await self._build_continuity_context(
            session, project, scene_id
        )
        ctx = AgentContext(
            project_id=project.id,
            workflow_run_id=project.current_workflow_run_id,
            inputs={
                "scene_id": scene_id,
                "previous_review_id": previous_review_id,
                "previous_review": prev_orm.payload,
                "generation_version": generation_version,
                "revision_count": revision_count,
                "max_revisions": settings.max_scene_revisions,
                "min_score": settings.director_min_score,
                "continuity_context": continuity_context,
                "asset_urls": asset_urls or [],
                "transcript": transcript or [],
                "technical_metrics": (
                    technical_metrics.model_dump(mode="json") if technical_metrics else {}
                ),
            },
        )
        agent_result = await director_agent.recalibrate(ctx)
        payload = agent_result.data
        new_review = apply_approval_policy(payload.new_review)
        if new_review.approved:
            payload.recommendation = "approve"
        elif new_review.escalate_to_human:
            payload.recommendation = "escalate_human"
        elif payload.recommendation == "approve":
            payload.recommendation = "revise_again"
        payload.new_review = new_review

        session.add(
            AgentRunORM(
                project_id=project.id,
                agent_name=director_agent.name,
                model=agent_result.model,
                prompt_version=agent_result.prompt_version,
                output={
                    "action": "recalibrate",
                    "scene_id": str(scene_id),
                    "recommendation": payload.recommendation,
                    "overall_score": new_review.overall_score,
                },
                latency_ms=agent_result.latency_ms,
                input_tokens=agent_result.input_tokens,
                output_tokens=agent_result.output_tokens,
            )
        )
        session.add(
            DirectorReviewORM(
                id=new_review.id,
                project_id=project.id,
                scene_id=scene_id,
                generation_version=generation_version,
                payload=new_review.model_dump(mode="json"),
            )
        )

        revision_job_payloads: list[dict] = []
        if new_review.approved:
            scene.status = SceneStatus.APPROVED
        elif new_review.escalate_to_human or payload.recommendation == "escalate_human":
            scene.status = SceneStatus.UNDER_DIRECTOR_REVIEW
            await self._transition_if_needed(
                session,
                project,
                ProjectStatus.AWAITING_HUMAN_REVIEW,
                "director_escalated_human",
            )
        else:
            scene.status = SceneStatus.REVISION_REQUIRED
            await self._transition_if_needed(
                session,
                project,
                ProjectStatus.REVISION_REQUIRED,
                "director_revision_required",
            )
            if create_revision_jobs:
                jobs = await self._persist_revision_jobs(
                    session, project.id, scene_id, new_review.corrections
                )
                revision_job_payloads = [
                    {
                        "id": str(j.id),
                        "target": j.target,
                        "status": j.status,
                        "instruction": j.instruction,
                        "preserve": j.preserve,
                    }
                    for j in jobs
                ]

        await session.flush()
        return payload, revision_job_payloads

    async def regenerate_from_review(
        self,
        session: AsyncSession,
        project: ProjectORM,
        scene_id: UUID,
        *,
        job_types: list[GenerationType] | None = None,
        preserve: list[str] | None = None,
        correction_instruction: str | None = None,
        review_id: UUID | None = None,
    ) -> dict:
        scene = await session.get(SceneORM, scene_id)
        if not scene or scene.project_id != project.id:
            raise AppError(code="SCENE_NOT_FOUND", message="Scene not found.", status_code=404)

        review_payload = await self._load_review_payload(
            session, project.id, scene_id, review_id
        )
        corrections = self._corrections_from_review(
            review_payload, correction_instruction, preserve
        )

        resolved_jobs: list[GenerationType] = list(job_types or [])
        if not resolved_jobs:
            seen: set[GenerationType] = set()
            for c in corrections:
                for jt in REVISION_TARGET_TO_JOBS.get(c.target_service, []):
                    if jt not in seen:
                        seen.add(jt)
                        resolved_jobs.append(jt)
            if not resolved_jobs:
                resolved_jobs = [GenerationType.FINAL_SCENE_RENDER]

        merged_preserve: list[str] = list(preserve or [])
        for c in corrections:
            for p in c.preserve:
                if p not in merged_preserve:
                    merged_preserve.append(p)

        instruction_blob = (
            correction_instruction
            or "; ".join(c.instruction for c in corrections)
            or "Targeted director revision"
        )

        revision_jobs = await self._persist_revision_jobs(
            session, project.id, scene_id, corrections
        )

        payload = dict(scene.payload or {})
        payload["director_revision"] = {
            "instruction": instruction_blob,
            "preserve": merged_preserve,
            "review_id": str(review_id) if review_id else None,
        }
        scene.payload = payload
        flag_modified(scene, "payload")
        scene.status = SceneStatus.GENERATING
        scene.version = int(scene.version or 1) + 1

        jobs = await generation_service.create_scene_jobs(
            session, project.id, scene, resolved_jobs
        )
        await self._transition_if_needed(
            session,
            project,
            ProjectStatus.GENERATING_MEDIA,
            "director_regenerate_started",
        )
        await session.flush()
        return {
            "scene_id": str(scene_id),
            "generation_version": scene.version,
            "revision_jobs": [
                {
                    "id": str(j.id),
                    "target": j.target,
                    "status": j.status,
                    "instruction": j.instruction,
                    "preserve": j.preserve,
                }
                for j in revision_jobs
            ],
            "jobs": [
                {"id": str(j.id), "job_type": j.job_type, "status": j.status} for j in jobs
            ],
            "preserve": merged_preserve,
            "correction_instruction": instruction_blob,
        }

    async def _load_review_payload(
        self,
        session: AsyncSession,
        project_id: UUID,
        scene_id: UUID,
        review_id: UUID | None,
    ) -> dict | None:
        if review_id:
            orm = await session.get(DirectorReviewORM, review_id)
            if not orm or orm.scene_id != scene_id or orm.project_id != project_id:
                raise AppError(
                    code="DIRECTOR_REVIEW_NOT_FOUND",
                    message="Director review not found.",
                    status_code=404,
                )
            return orm.payload

        result = await session.execute(
            select(DirectorReviewORM)
            .where(
                DirectorReviewORM.project_id == project_id,
                DirectorReviewORM.scene_id == scene_id,
            )
            .order_by(DirectorReviewORM.created_at.desc())
            .limit(1)
        )
        latest = result.scalar_one_or_none()
        return latest.payload if latest else None

    def _corrections_from_review(
        self,
        review_payload: dict | None,
        correction_instruction: str | None,
        preserve: list[str] | None,
    ) -> list[CorrectionInstruction]:
        corrections: list[CorrectionInstruction] = []
        if review_payload:
            for c in review_payload.get("corrections") or []:
                try:
                    corrections.append(CorrectionInstruction.model_validate(c))
                except Exception:
                    continue
            if not corrections:
                for issue in review_payload.get("issues") or []:
                    try:
                        corrections.append(
                            CorrectionInstruction(
                                target_service=issue["target_service"],
                                category=issue["category"],
                                severity=issue["severity"],
                                start_time=issue.get("start_time"),
                                end_time=issue.get("end_time"),
                                instruction=issue.get("correction_instruction")
                                or correction_instruction
                                or "Revise failing component",
                                preserve=issue.get("preserve") or preserve or [],
                                evidence=issue.get("evidence"),
                            )
                        )
                    except Exception:
                        continue

        if not corrections:
            corrections = [
                CorrectionInstruction(
                    target_service=RevisionTarget.SCENE_COMPOSITION,
                    category=IssueCategory.VISUAL,
                    severity=IssueSeverity.HIGH,
                    instruction=correction_instruction or "Targeted director revision",
                    preserve=preserve or [],
                )
            ]
        return corrections

    async def _persist_revision_jobs(
        self,
        session: AsyncSession,
        project_id: UUID,
        scene_id: UUID,
        corrections: list[CorrectionInstruction],
    ) -> list[RevisionJobORM]:
        routed = revision_router.route_corrections(corrections)
        jobs: list[RevisionJobORM] = []
        for item in routed:
            job = RevisionJobORM(
                id=uuid4(),
                project_id=project_id,
                scene_id=scene_id,
                target=str(item["target"]),
                instruction=item["instruction"],
                preserve=item.get("preserve") or [],
                status="pending",
            )
            session.add(job)
            jobs.append(job)
        return jobs


    async def review_project_continuity(
        self,
        session: AsyncSession,
        project: ProjectORM,
        *,
        assets_index: dict | None = None,
        create_revision_jobs: bool = True,
    ) -> tuple[ProjectContinuityReport, list[dict]]:
        vision = await self.get_vision(project)
        if not vision:
            vision = await self.establish_vision(session, project)

        screenplay = await screenplay_service.get_latest(session, project.id)
        scenes_result = await session.execute(
            select(SceneORM).where(
                SceneORM.project_id == project.id,
                SceneORM.deleted_at.is_(None),
            )
        )
        scenes = [
            {
                "id": str(s.id),
                "status": s.status,
                "version": s.version,
                "payload": s.payload or {},
            }
            for s in scenes_result.scalars().all()
        ]
        continuity_context = await self._build_continuity_context(session, project)
        prefs = project.creative_preferences or {}

        ctx = AgentContext(
            project_id=project.id,
            workflow_run_id=project.current_workflow_run_id,
            inputs={
                "title": project.title,
                "genre": project.genre,
                "vision": vision.model_dump(mode="json"),
                "screenplay": screenplay,
                "scenes": scenes,
                "reviews": continuity_context.get("latest_reviews_by_scene") or [],
                "assets_index": assets_index or {},
                "human": {
                    "locked_rules": continuity_context.get("locked_rules") or [],
                    "notes": prefs.get("director_human_notes"),
                },
                "min_score": settings.director_min_score,
            },
        )
        agent_result = await director_agent.review_project_continuity(ctx)
        report = agent_result.data

        session.add(
            AgentRunORM(
                project_id=project.id,
                agent_name=director_agent.name,
                model=agent_result.model,
                prompt_version=agent_result.prompt_version,
                output={
                    "action": "project_continuity",
                    "overall_consistency_score": report.overall_consistency_score,
                    "recommended_action": report.recommended_action,
                    "escalate_to_human": report.escalate_to_human,
                },
                latency_ms=agent_result.latency_ms,
                input_tokens=agent_result.input_tokens,
                output_tokens=agent_result.output_tokens,
            )
        )

        prefs = dict(project.creative_preferences or {})
        prefs["director_continuity_report"] = report.model_dump(mode="json")
        project.creative_preferences = prefs
        flag_modified(project, "creative_preferences")

        revision_job_payloads: list[dict] = []
        if report.escalate_to_human or report.recommended_action == "escalate_human":
            await self._transition_if_needed(
                session,
                project,
                ProjectStatus.AWAITING_HUMAN_REVIEW,
                "director_continuity_escalated_human",
            )
        elif report.recommended_action == "revise_scenes" and create_revision_jobs:
            await self._transition_if_needed(
                session,
                project,
                ProjectStatus.REVISION_REQUIRED,
                "director_continuity_revision_required",
            )
            # Attach jobs to first affected scene when possible
            for correction in report.corrections:
                scene_for_job: UUID | None = None
                for breach in report.breaches:
                    if breach.scene_ids:
                        scene_for_job = breach.scene_ids[0]
                        break
                if scene_for_job is None and scenes:
                    scene_for_job = UUID(scenes[0]["id"])
                if scene_for_job is None:
                    continue
                jobs = await self._persist_revision_jobs(
                    session, project.id, scene_for_job, [correction]
                )
                revision_job_payloads.extend(
                    {
                        "id": str(j.id),
                        "scene_id": str(scene_for_job),
                        "target": j.target,
                        "status": j.status,
                        "instruction": j.instruction,
                        "preserve": j.preserve,
                    }
                    for j in jobs
                )
        elif report.recommended_action == "approve_project":
            await self._transition_if_needed(
                session,
                project,
                ProjectStatus.FINAL_REVIEW,
                "director_continuity_approved",
            )

        await session.flush()
        return report, revision_job_payloads

    async def get_continuity_report(
        self, project: ProjectORM
    ) -> ProjectContinuityReport | None:
        raw = (project.creative_preferences or {}).get("director_continuity_report")
        if not raw:
            return None
        return ProjectContinuityReport.model_validate(raw)

    async def apply_human_override(
        self,
        session: AsyncSession,
        project: ProjectORM,
        override: HumanDirectorOverride,
    ) -> dict:
        """Human layer: approve/reject/lock and steer recalibration."""
        prefs = dict(project.creative_preferences or {})
        if override.notes:
            prefs["director_human_notes"] = override.notes
        if override.locked_rules:
            existing = list(prefs.get("director_locked_rules") or [])
            for rule in override.locked_rules:
                if rule not in existing:
                    existing.append(rule)
            prefs["director_locked_rules"] = existing
            vision = await self.get_vision(project)
            if vision:
                merged = list(dict.fromkeys([*vision.locked_rules, *override.locked_rules]))
                vision.locked_rules = merged
                await self.save_vision(session, project, vision)

        result: dict = {
            "action": override.action,
            "notes": override.notes,
            "model": settings.openai_reasoning_model,
        }

        if override.action in {"approve_scene", "reject_scene", "lock_scene"}:
            if not override.scene_id:
                raise AppError(
                    code="SCENE_ID_REQUIRED",
                    message="scene_id is required for scene human overrides.",
                    status_code=422,
                )
            scene = await session.get(SceneORM, override.scene_id)
            if not scene or scene.project_id != project.id:
                raise AppError(
                    code="SCENE_NOT_FOUND", message="Scene not found.", status_code=404
                )

            if override.action == "approve_scene" or override.force_approve:
                scene.status = SceneStatus.APPROVED
                result["scene_status"] = SceneStatus.APPROVED
            elif override.action == "reject_scene":
                scene.status = SceneStatus.REVISION_REQUIRED
                result["scene_status"] = SceneStatus.REVISION_REQUIRED
                corrections = override.corrections
                if corrections:
                    jobs = await self._persist_revision_jobs(
                        session, project.id, scene.id, corrections
                    )
                    result["revision_jobs"] = [
                        {"id": str(j.id), "target": j.target, "instruction": j.instruction}
                        for j in jobs
                    ]
                await self._transition_if_needed(
                    session,
                    project,
                    ProjectStatus.REVISION_REQUIRED,
                    "human_rejected_scene",
                )
            elif override.action == "lock_scene":
                payload = dict(scene.payload or {})
                payload["director_locked"] = True
                payload["director_lock_notes"] = override.notes
                scene.payload = payload
                flag_modified(scene, "payload")
                scene.status = SceneStatus.APPROVED
                result["scene_status"] = SceneStatus.APPROVED
                result["locked"] = True

            if override.review_id:
                orm = await session.get(DirectorReviewORM, override.review_id)
                if orm and orm.project_id == project.id:
                    payload = dict(orm.payload or {})
                    payload["human_override"] = {
                        "action": override.action,
                        "notes": override.notes,
                        "force_approve": override.force_approve,
                    }
                    if override.force_approve or override.action == "approve_scene":
                        payload["approved"] = True
                        payload["escalate_to_human"] = False
                    orm.payload = payload
                    flag_modified(orm, "payload")
                    result["review_id"] = str(orm.id)

        elif override.action in {"approve_continuity", "reject_continuity"}:
            raw = prefs.get("director_continuity_report")
            if not raw:
                raise AppError(
                    code="CONTINUITY_REPORT_NOT_FOUND",
                    message="No continuity report to override. POST /director/continuity first.",
                    status_code=404,
                )
            report = ProjectContinuityReport.model_validate(raw)
            if (
                override.continuity_report_id
                and report.id != override.continuity_report_id
            ):
                raise AppError(
                    code="CONTINUITY_REPORT_MISMATCH",
                    message="continuity_report_id does not match stored report.",
                    status_code=409,
                )
            report.human_override_applied = True
            report.human_notes = override.notes
            if override.action == "approve_continuity" or override.force_approve:
                report.recommended_action = "approve_project"
                report.escalate_to_human = False
                await self._transition_if_needed(
                    session,
                    project,
                    ProjectStatus.FINAL_REVIEW,
                    "human_approved_continuity",
                )
            else:
                report.recommended_action = "revise_scenes"
                report.escalate_to_human = False
                if override.corrections:
                    report.corrections = override.corrections
                await self._transition_if_needed(
                    session,
                    project,
                    ProjectStatus.REVISION_REQUIRED,
                    "human_rejected_continuity",
                )
                if override.corrections:
                    scenes_result = await session.execute(
                        select(SceneORM).where(
                            SceneORM.project_id == project.id,
                            SceneORM.deleted_at.is_(None),
                        )
                    )
                    first = scenes_result.scalars().first()
                    if first:
                        jobs = await self._persist_revision_jobs(
                            session, project.id, first.id, override.corrections
                        )
                        result["revision_jobs"] = [
                            {"id": str(j.id), "target": j.target} for j in jobs
                        ]
            prefs["director_continuity_report"] = report.model_dump(mode="json")
            result["continuity_report"] = prefs["director_continuity_report"]

        elif override.action == "apply_corrections":
            if not override.scene_id or not override.corrections:
                raise AppError(
                    code="CORRECTIONS_REQUIRED",
                    message="scene_id and corrections are required.",
                    status_code=422,
                )
            jobs = await self._persist_revision_jobs(
                session, project.id, override.scene_id, override.corrections
            )
            result["revision_jobs"] = [
                {"id": str(j.id), "target": j.target, "instruction": j.instruction}
                for j in jobs
            ]
            await self._transition_if_needed(
                session,
                project,
                ProjectStatus.REVISION_REQUIRED,
                "human_applied_corrections",
            )

        elif override.action == "update_locked_rules":
            result["locked_rules"] = prefs.get("director_locked_rules") or []

        else:
            raise AppError(
                code="UNKNOWN_HUMAN_ACTION",
                message=f"Unsupported human override action: {override.action}",
                status_code=422,
            )

        project.creative_preferences = prefs
        flag_modified(project, "creative_preferences")
        await session.flush()
        result["creative_preferences_keys"] = list(prefs.keys())
        return result


director_service = DirectorService()

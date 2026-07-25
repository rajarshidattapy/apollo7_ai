import hashlib
import time

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentContext, AgentResult
from app.agents.prompts.screenplay_prompts import ANALYZE_SYSTEM_PROMPT, ANALYZE_USER_TEMPLATE
from app.domain.screenplay import (
    CharacterEmotionalProfile,
    DopamineBeat,
    PerformanceTagRecommendations,
    ScriptAnalysis,
    ScreenplayParameters,
    TensionPeak,
)
from app.integrations.llm.client import is_openai_configured
from app.integrations.llm.structured_output import complete_structured
from app.models.orm import AgentRunORM, ScriptAnalysisORM

PROMPT_VERSION = "screenplay_analyzer_v1"


class ScriptAnalyzerAgent:
    name = "script_analyzer"

    async def run(self, context: AgentContext) -> AgentResult[ScriptAnalysis]:
        script_text = context.inputs["normalized_text"]
        title = context.inputs.get("title", "Untitled")
        target_audience = context.inputs.get("target_audience", "general")
        target_duration = context.inputs.get("target_duration_seconds", 180)

        if is_openai_configured():
            return await self._run_openai(script_text, title, target_audience, target_duration)

        return self._run_mock(script_text, title)

    async def _run_openai(
        self,
        script_text: str,
        title: str,
        target_audience: str,
        target_duration: int,
    ) -> AgentResult[ScriptAnalysis]:
        user_prompt = ANALYZE_USER_TEMPLATE.format(
            script_text=script_text[:50000],
            title=title,
            target_audience=target_audience,
            target_duration=target_duration,
        )
        analysis, usage = await complete_structured(
            system_prompt=ANALYZE_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            output_model=ScriptAnalysis,
        )
        return AgentResult(
            data=analysis,
            model=usage.model,
            prompt_version=PROMPT_VERSION,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            latency_ms=usage.latency_ms,
        )

    def _run_mock(self, script_text: str, title: str) -> AgentResult[ScriptAnalysis]:
        start = time.monotonic()
        word_count = len(script_text.split())
        analysis = ScriptAnalysis(
            primary_genre="drama",
            secondary_genres=["mystery"],
            dominant_emotions=["tension", "hope", "fear"],
            emotional_arc_summary="The story builds from calm introduction through rising conflict to an emotional climax.",
            climax_description="The pivotal confrontation where stakes are highest.",
            climax_dopamine_score=7.5,
            dopamine_curve=[
                DopamineBeat(story_percent=0, intensity=6.0, label="hook"),
                DopamineBeat(story_percent=25, intensity=4.5, label="setup"),
                DopamineBeat(story_percent=50, intensity=6.5, label="midpoint"),
                DopamineBeat(story_percent=75, intensity=8.0, label="rising_action"),
                DopamineBeat(story_percent=90, intensity=9.0, label="climax"),
                DopamineBeat(story_percent=100, intensity=5.0, label="resolution"),
            ],
            tension_peaks=[
                TensionPeak(story_percent=50, intensity=7.0, description="Midpoint reveal"),
                TensionPeak(story_percent=90, intensity=9.0, description="Climax confrontation"),
            ],
            recommended_tags=PerformanceTagRecommendations(
                emotional_states=["nervous", "frustrated", "calm"],
                reactions=["sigh", "gasps", "whispers"],
                cognitive_beats=["pauses", "hesitates"],
                tone_cues=["flatly", "deadpan"],
            ),
            character_profiles=[
                CharacterEmotionalProfile(
                    name="Protagonist",
                    dominant_emotions=["determined", "conflicted"],
                    speaking_style="Direct but emotionally guarded",
                    suggested_tone_cues=["flatly", "hesitates"],
                )
            ],
            pacing_assessment="moderate" if word_count < 2000 else "fast",
            audience_engagement_notes=f"Mock analysis for '{title}'. Set OPENAI_API_KEY for real inference.",
        )
        latency = int((time.monotonic() - start) * 1000)
        return AgentResult(
            data=analysis,
            model="mock-analyzer",
            prompt_version=PROMPT_VERSION,
            latency_ms=latency,
            warnings=["OPENAI_API_KEY not set — using mock analysis."],
        )

    async def persist(
        self,
        session: AsyncSession,
        context: AgentContext,
        result: AgentResult[ScriptAnalysis],
        parameters: ScreenplayParameters,
    ) -> ScriptAnalysisORM:
        script_text = context.inputs.get("normalized_text", "")
        source_hash = hashlib.sha256(script_text.encode()).hexdigest()

        existing = await self._latest_for_project(session, context.project_id)
        version = (existing.version + 1) if existing else 1

        row = ScriptAnalysisORM(
            project_id=context.project_id,
            version=version,
            analysis=result.data.model_dump(mode="json"),
            parameters=parameters.model_dump(mode="json"),
            source_hash=source_hash,
        )
        session.add(row)
        session.add(
            AgentRunORM(
                project_id=context.project_id,
                agent_name=self.name,
                model=result.model,
                prompt_version=result.prompt_version,
                input_hash=source_hash,
                output=result.data.model_dump(mode="json"),
                latency_ms=result.latency_ms,
                input_tokens=result.input_tokens,
                output_tokens=result.output_tokens,
            )
        )
        await session.flush()
        return row

    async def _latest_for_project(
        self,
        session: AsyncSession,
        project_id,
    ) -> ScriptAnalysisORM | None:
        from sqlalchemy import select

        result = await session.execute(
            select(ScriptAnalysisORM)
            .where(ScriptAnalysisORM.project_id == project_id)
            .order_by(ScriptAnalysisORM.version.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()


script_analyzer_agent = ScriptAnalyzerAgent()

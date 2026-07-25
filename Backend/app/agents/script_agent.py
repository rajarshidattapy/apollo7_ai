import json
import time
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentContext, AgentResult
from app.agents.prompts.screenplay_prompts import (
    GENERATE_SYSTEM_PROMPT,
    GENERATE_USER_TEMPLATE,
    TWEAK_SYSTEM_PROMPT,
    TWEAK_USER_TEMPLATE,
)
from app.domain.screenplay import Screenplay, ScreenplayParameters, ScriptAnalysis
from app.integrations.llm.client import is_openai_configured
from app.integrations.llm.structured_output import complete_json, complete_structured
from app.models.orm import AgentRunORM, ScreenplayVersionORM

PROMPT_VERSION = "screenplay_agent_v1"


class ScreenplayAgent:
    name = "screenplay_agent"

    async def run(self, context: AgentContext) -> AgentResult[Screenplay]:
        mode = context.inputs.get("mode", "generate")
        if mode == "tweak":
            return await self._tweak(context)
        return await self._generate(context)

    async def _generate(self, context: AgentContext) -> AgentResult[Screenplay]:
        script_text = context.inputs["normalized_text"]
        analysis = ScriptAnalysis.model_validate(context.inputs["analysis"])
        parameters = ScreenplayParameters.model_validate(context.inputs["parameters"])
        title = context.inputs.get("title", analysis.primary_genre.title())
        version = context.inputs.get("version", 1)

        if is_openai_configured():
            return await self._generate_openai(
                script_text, analysis, parameters, title, version
            )
        return self._generate_mock(script_text, analysis, parameters, title, version)

    async def _generate_openai(
        self,
        script_text: str,
        analysis: ScriptAnalysis,
        parameters: ScreenplayParameters,
        title: str,
        version: int,
    ) -> AgentResult[Screenplay]:
        user_prompt = GENERATE_USER_TEMPLATE.format(
            script_text=script_text[:50000],
            analysis_json=json.dumps(analysis.model_dump(mode="json"), indent=2),
            parameters_json=json.dumps(parameters.model_dump(mode="json"), indent=2),
            title=title,
        )
        screenplay, usage = await complete_structured(
            system_prompt=GENERATE_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            output_model=Screenplay,
        )
        screenplay.version = version
        screenplay.analysis = analysis
        screenplay.parameters = parameters
        screenplay.title = title

        return AgentResult(
            data=screenplay,
            model=usage.model,
            prompt_version=PROMPT_VERSION,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            latency_ms=usage.latency_ms,
        )

    def _generate_mock(
        self,
        script_text: str,
        analysis: ScriptAnalysis,
        parameters: ScreenplayParameters,
        title: str,
        version: int,
    ) -> AgentResult[Screenplay]:
        from app.domain.screenplay import ScreenplayScene, TaggedDialogueLine, TaggedNarrationLine

        start = time.monotonic()
        excerpt = script_text[:300].strip()
        scenes = []

        for i, beat in enumerate(analysis.dopamine_curve[:3], start=1):
            line_id = str(uuid4())
            tag = (
                parameters.enabled_emotional_states[0]
                if parameters.enabled_emotional_states
                else "calm"
            )
            tone = (
                parameters.enabled_tone_cues[0]
                if parameters.enabled_tone_cues
                else "flatly"
            )
            scenes.append(
                ScreenplayScene(
                    sequence_number=i,
                    title=beat.label.replace("_", " ").title(),
                    narrative_purpose=f"Scene {i} — {beat.label}",
                    location="Primary setting",
                    emotional_arc=analysis.dominant_emotions[0] if analysis.dominant_emotions else "tense",
                    dopamine_intensity=beat.intensity,
                    dialogue=[
                        TaggedDialogueLine(
                            id=line_id,
                            character_name="Protagonist",
                            text="I never thought it would come to this.",
                            emotional_state=tag,
                            cognitive_beat="pauses",
                            tone_cue=tone,
                            formatted_line=f"[{tag}] [pauses] [{tone}] I never thought it would come to this.",
                        )
                    ],
                    narration=[
                        TaggedNarrationLine(
                            id=str(uuid4()),
                            text=excerpt if i == 1 else f"The story reaches {beat.label}.",
                            tone_cue=tone,
                            formatted_line=f"[{tone}] {excerpt if i == 1 else f'The story reaches {beat.label}.'}",
                        )
                    ],
                )
            )

        screenplay = Screenplay(
            version=version,
            title=title,
            analysis=analysis,
            parameters=parameters,
            scenes=scenes,
            generation_notes="Mock screenplay — set OPENAI_API_KEY for full LLM generation.",
        )
        latency = int((time.monotonic() - start) * 1000)
        return AgentResult(
            data=screenplay,
            model="mock-screenplay",
            prompt_version=PROMPT_VERSION,
            latency_ms=latency,
            warnings=["OPENAI_API_KEY not set — using mock screenplay."],
        )

    async def _tweak(self, context: AgentContext) -> AgentResult[Screenplay]:
        current = Screenplay.model_validate(context.inputs["current_screenplay"])
        parameters = ScreenplayParameters.model_validate(context.inputs["parameters"])
        instruction = context.inputs["instruction"]
        preserve = context.inputs.get("preserve", [])
        version = context.inputs.get("version", current.version + 1)

        if is_openai_configured():
            return await self._tweak_openai(
                current, parameters, instruction, preserve, version
            )
        return self._tweak_mock(current, parameters, instruction, version)

    async def _tweak_openai(
        self,
        current: Screenplay,
        parameters: ScreenplayParameters,
        instruction: str,
        preserve: list[str],
        version: int,
    ) -> AgentResult[Screenplay]:
        user_prompt = TWEAK_USER_TEMPLATE.format(
            instruction=instruction,
            parameters_json=json.dumps(parameters.model_dump(mode="json"), indent=2),
            preserve_list=json.dumps(preserve),
            screenplay_json=json.dumps(current.model_dump(mode="json"), indent=2),
        )
        llm_result = await complete_json(
            system_prompt=TWEAK_SYSTEM_PROMPT,
            user_prompt=user_prompt,
        )
        screenplay = Screenplay.model_validate(llm_result.data)
        screenplay.version = version
        screenplay.parameters = parameters
        return AgentResult(
            data=screenplay,
            model=llm_result.usage.model,
            prompt_version=PROMPT_VERSION,
            input_tokens=llm_result.usage.input_tokens,
            output_tokens=llm_result.usage.output_tokens,
            latency_ms=llm_result.usage.latency_ms,
        )

    def _tweak_mock(
        self,
        current: Screenplay,
        parameters: ScreenplayParameters,
        instruction: str,
        version: int,
    ) -> AgentResult[Screenplay]:
        start = time.monotonic()
        updated = current.model_copy(deep=True)
        updated.version = version
        updated.parameters = parameters
        updated.generation_notes = f"Tweak applied (mock): {instruction}"

        if updated.scenes and parameters.genre_emphasis:
            updated.scenes[0].emotional_arc = parameters.genre_emphasis

        if parameters.climax_dopamine_boost > 0.8 and len(updated.scenes) > 1:
            updated.scenes[-1].dopamine_intensity = min(
                10.0, updated.scenes[-1].dopamine_intensity + 1.5
            )

        latency = int((time.monotonic() - start) * 1000)
        return AgentResult(
            data=updated,
            model="mock-screenplay",
            prompt_version=PROMPT_VERSION,
            latency_ms=latency,
            warnings=["OPENAI_API_KEY not set — mock tweak applied."],
        )

    async def persist(
        self,
        session: AsyncSession,
        project_id,
        result: AgentResult[Screenplay],
    ) -> ScreenplayVersionORM:
        row = ScreenplayVersionORM(
            project_id=project_id,
            version=result.data.version,
            payload=result.data.model_dump(mode="json"),
        )
        session.add(row)
        session.add(
            AgentRunORM(
                project_id=project_id,
                agent_name=self.name,
                model=result.model,
                prompt_version=result.prompt_version,
                output={"version": result.data.version, "scene_count": len(result.data.scenes)},
                latency_ms=result.latency_ms,
                input_tokens=result.input_tokens,
                output_tokens=result.output_tokens,
            )
        )
        await session.flush()
        return row


screenplay_agent = ScreenplayAgent()

# Backward-compatible alias used by scene planner imports
script_agent = screenplay_agent

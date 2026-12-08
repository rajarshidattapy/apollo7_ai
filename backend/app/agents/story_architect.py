import hashlib
import time
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentContext, AgentResult
from app.domain.story import NarrativeBlueprint, StoryBeat
from app.models.orm import AgentRunORM, NarrativeBlueprintORM


class StoryArchitectAgent:
    name = "story_architect"

    async def run(self, context: AgentContext) -> AgentResult[NarrativeBlueprint]:
        start = time.monotonic()
        story_text = context.inputs.get("normalized_text", "")
        preferences = context.inputs.get("creative_preferences", {})
        target_duration = context.inputs.get("target_duration_seconds", 180)

        blueprint = NarrativeBlueprint(
            project_id=context.project_id,
            version=1,
            title=preferences.get("title", "Untitled Story"),
            logline=story_text[:200] if story_text else "A compelling story awaits.",
            synopsis=story_text[:1000] if story_text else "",
            genres=[preferences.get("genre", "drama")],
            themes=["identity", "transformation"],
            tone=preferences.get("tone", ["dramatic"]),
            target_audience=preferences.get("target_audience", "general"),
            central_conflict="The protagonist faces a defining challenge.",
            story_arc=[
                StoryBeat(sequence=1, title="Setup", description="Introduce the world and characters."),
                StoryBeat(sequence=2, title="Conflict", description="The central challenge emerges."),
                StoryBeat(sequence=3, title="Resolution", description="The story reaches its conclusion."),
            ],
            ending="The story concludes with meaningful change.",
            estimated_duration_seconds=target_duration,
            character_candidates=["Protagonist", "Antagonist"],
            location_candidates=["Primary setting"],
        )

        latency = int((time.monotonic() - start) * 1000)
        return AgentResult(data=blueprint, model="mock-architect", latency_ms=latency)

    async def persist(
        self,
        session: AsyncSession,
        context: AgentContext,
        result: AgentResult[NarrativeBlueprint],
    ) -> NarrativeBlueprintORM:
        input_hash = hashlib.sha256(
            context.inputs.get("normalized_text", "").encode()
        ).hexdigest()
        row = NarrativeBlueprintORM(
            project_id=context.project_id,
            version=result.data.version,
            payload=result.data.model_dump(mode="json"),
        )
        session.add(row)
        session.add(
            AgentRunORM(
                project_id=context.project_id,
                agent_name=self.name,
                model=result.model,
                prompt_version=result.prompt_version,
                input_hash=input_hash,
                output=result.data.model_dump(mode="json"),
                latency_ms=result.latency_ms,
                input_tokens=result.input_tokens,
                output_tokens=result.output_tokens,
            )
        )
        await session.flush()
        return row


story_architect_agent = StoryArchitectAgent()

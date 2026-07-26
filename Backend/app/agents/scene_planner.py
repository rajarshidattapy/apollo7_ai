import time
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentContext, AgentResult
from app.domain.continuity import SceneVisualPackage
from app.domain.enums import SceneStatus, SceneTransitionType
from app.domain.scene import AudioDirection, DialogueLine, EmotionalArc, NarrationLine, ScenePlan
from app.domain.scene import VisualDirection
from app.models.orm import AgentRunORM, SceneORM


class ScenePlannerAgent:
    name = "scene_planner"

    async def run(self, context: AgentContext) -> AgentResult[list[ScenePlan]]:
        start = time.monotonic()
        screenplay = context.inputs.get("screenplay", {})
        scenes: list[ScenePlan] = []

        for scene_data in screenplay.get("scenes", []):
            scene_id = uuid4()
            start_emotion = scene_data.get("emotional_arc", "calm")
            scenes.append(
                ScenePlan(
                    id=scene_id,
                    project_id=context.project_id,
                    sequence_number=scene_data["sequence_number"],
                    title=scene_data["title"],
                    narrative_purpose=scene_data.get("narrative_purpose", ""),
                    location=scene_data.get("location", "Primary location"),
                    expected_duration_seconds=60.0,
                    character_ids=[],
                    emotional_arc=EmotionalArc(
                        start_emotion=start_emotion,
                        end_emotion="tense",
                        intensity=min(scene_data.get("dopamine_intensity", 5.0) / 10.0, 1.0),
                    ),
                    dialogue=[
                        DialogueLine(
                            character_name=d.get("character_name", "Unknown"),
                            text=d.get("formatted_line") or d.get("text", ""),
                            emotion=d.get("emotional_state") or d.get("tone_cue"),
                        )
                        for d in scene_data.get("dialogue", [])
                    ],
                    narration=[
                        NarrationLine(
                            text=n.get("formatted_line") or n.get("text", ""),
                            tone=n.get("tone_cue") or n.get("emotional_state"),
                        )
                        for n in scene_data.get("narration", [])
                    ],
                    shot_plan=[],
                    visual_package=SceneVisualPackage(
                        location_name=scene_data.get("location"),
                        transition_into_scene=SceneTransitionType.LOCATION_CUT
                        if scene_data.get("sequence_number", 1) > 1
                        else SceneTransitionType.CONTINUOUS,
                        character_bible_ids=[],
                    ),
                    audio_direction=AudioDirection(),
                    visual_direction=VisualDirection(),
                    continuity_requirements=[
                        "no identity drift",
                        "no unauthorized wardrobe changes",
                        "preserve screen direction across cuts",
                    ],
                    status=SceneStatus.PLANNED,
                    version=1,
                )
            )

        latency = int((time.monotonic() - start) * 1000)
        return AgentResult(data=scenes, model="scene-planner", latency_ms=latency)

    async def persist(
        self,
        session: AsyncSession,
        project_id,
        result: AgentResult[list[ScenePlan]],
    ) -> list[SceneORM]:
        rows = []
        for scene in result.data:
            row = SceneORM(
                id=scene.id,
                project_id=project_id,
                version=scene.version,
                status=scene.status,
                payload=scene.model_dump(mode="json"),
            )
            session.add(row)
            rows.append(row)
        session.add(
            AgentRunORM(
                project_id=project_id,
                agent_name=self.name,
                model=result.model,
                prompt_version=result.prompt_version,
                output={"scene_count": len(result.data)},
                latency_ms=result.latency_ms,
            )
        )
        await session.flush()
        return rows


scene_planner_agent = ScenePlannerAgent()

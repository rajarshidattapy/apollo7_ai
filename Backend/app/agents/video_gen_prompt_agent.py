import json
import re
from uuid import UUID

from app.agents.base import AgentContext, AgentResult
from app.agents.prompts.video_gen_prompts import VIDEO_GEN_SYSTEM_PROMPT, VIDEO_GEN_USER_TEMPLATE
from app.domain.video_gen_prompt import (
    CameraAnglePrompt,
    CharacterVideoPrompt,
    SceneVideoPrompt,
    VideoGenPromptLLMOutput,
    VideoGenPromptPackage,
)
from app.integrations.llm.client import is_openai_configured
from app.integrations.llm.structured_output import complete_structured

PROMPT_VERSION = "video_gen_prompt_agent_v1"
FPS = 24


def _slug(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", name.strip().lower()).strip("_")
    return cleaned or "character"


class VideoGenPromptAgent:
    name = "video_gen_prompt_agent"

    async def run(self, context: AgentContext) -> AgentResult[VideoGenPromptPackage]:
        screenplay = context.inputs["screenplay"]
        title = context.inputs.get("title") or screenplay.get("title") or "Untitled"
        project_id: UUID = context.project_id
        style_bible = context.inputs.get("style_bible") or {}

        if is_openai_configured():
            result = await self._openai(title, screenplay, style_bible)
        else:
            result = self._mock(title, screenplay)

        package = self._assemble(project_id, screenplay, result.data)
        return AgentResult(
            data=package,
            model=result.model,
            prompt_version=PROMPT_VERSION,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            latency_ms=result.latency_ms,
            warnings=result.warnings,
        )

    async def _openai(
        self,
        title: str,
        screenplay: dict,
        style_bible: dict,
    ) -> AgentResult[VideoGenPromptLLMOutput]:
        user_prompt = VIDEO_GEN_USER_TEMPLATE.format(
            title=title,
            project_id=str(screenplay.get("project_id") or ""),
            screenplay_json=json.dumps(screenplay, indent=2)[:80000],
            style_bible_json=json.dumps(style_bible, indent=2)[:10000],
        )
        parsed, usage = await complete_structured(
            system_prompt=VIDEO_GEN_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            output_model=VideoGenPromptLLMOutput,
        )
        return AgentResult(
            data=parsed,
            model=usage.model,
            prompt_version=PROMPT_VERSION,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            latency_ms=usage.latency_ms,
        )

    def _mock(self, title: str, screenplay: dict) -> AgentResult[VideoGenPromptLLMOutput]:
        scenes_in = screenplay.get("scenes") or []
        scene_prompts: list[SceneVideoPrompt] = []
        cursor = 0.0
        names: set[str] = set()

        for idx, scene in enumerate(scenes_in, start=1):
            dialogue = scene.get("dialogue") or []
            narration = scene.get("narration") or []
            for d in dialogue:
                if d.get("character_name"):
                    names.add(d["character_name"])

            words = sum(len((d.get("text") or "").split()) for d in dialogue)
            words += sum(len((n.get("text") or "").split()) for n in narration)
            duration = min(max(5.0, 4.0 + words * 0.12), 14.0)
            if words < 8:
                duration = 5.0

            start = cursor
            end = cursor + duration
            cursor = end
            loc = scene.get("location") or "unspecified location"
            title_s = scene.get("title") or f"Scene {idx}"
            dialogue_excerpt = " / ".join(
                f"{d.get('character_name')}: {d.get('formatted_line') or d.get('text')}"
                for d in dialogue[:3]
            ) or None
            present = sorted(
                {d.get("character_name") for d in dialogue if d.get("character_name")}
            )

            video_prompt = (
                f"Cinematic live-action shot, {loc}. {title_s}. "
                f"Emotional beat: {scene.get('emotional_arc') or scene.get('narrative_purpose') or 'drama'}. "
                f"Photorealistic, grounded lighting, movie still quality, no text overlays."
            )
            scene_prompts.append(
                SceneVideoPrompt(
                    scene_id=f"vg_{idx:03d}",
                    sequence_number=idx,
                    title=title_s,
                    source_screenplay_scene=scene.get("sequence_number"),
                    duration_seconds=round(duration, 2),
                    start_seconds=round(start, 2),
                    end_seconds=round(end, 2),
                    fps=FPS,
                    start_frame=int(round(start * FPS)),
                    end_frame=int(round(end * FPS)),
                    location=loc,
                    characters_present=present,
                    dialogue_excerpt=dialogue_excerpt,
                    narration_excerpt=(
                        (narration[0].get("formatted_line") or narration[0].get("text"))
                        if narration
                        else None
                    ),
                    emotional_beat=scene.get("emotional_arc"),
                    video_prompt=video_prompt,
                    camera_angles=[
                        CameraAnglePrompt(
                            angle_id=f"a{idx}_wide",
                            shot_size="wide",
                            camera_angle="eye_level",
                            movement="static",
                            lens_mm=35,
                            composition_notes="establishing frame",
                            prompt_fragment="wide establishing shot, full environment visible",
                        ),
                        CameraAnglePrompt(
                            angle_id=f"a{idx}_med",
                            shot_size="medium",
                            camera_angle="eye_level",
                            movement="slow dolly in",
                            lens_mm=50,
                            composition_notes="rule of thirds",
                            prompt_fragment="medium shot on primary subject, shallow depth of field",
                        ),
                        CameraAnglePrompt(
                            angle_id=f"a{idx}_cu",
                            shot_size="close_up",
                            camera_angle="eye_level",
                            movement="static",
                            lens_mm=85,
                            composition_notes="emotional emphasis",
                            prompt_fragment="close-up on face, emotional detail, soft bokeh",
                        ),
                    ],
                    start_frame_description=(
                        f"Opening of '{title_s}' at {loc}, characters in place, cinematic stillness."
                    ),
                    end_frame_description=(
                        f"End of '{title_s}': action resolves into a hold suitable for the next cut."
                    ),
                )
            )

        analysis = screenplay.get("analysis") or {}
        profiles = analysis.get("character_profiles") or []
        character_prompts: list[CharacterVideoPrompt] = []
        if profiles:
            for p in profiles:
                name = p.get("name") or "Unknown"
                character_prompts.append(
                    CharacterVideoPrompt(
                        character_id=_slug(name),
                        name=name,
                        role="supporting",
                        consistency_prompt=(
                            f"Same person every shot: {name}. "
                            f"Style: {p.get('speaking_style') or 'natural'}. "
                            f"Emotions: {', '.join(p.get('dominant_emotions') or [])}."
                        ),
                        appearance=p.get("speaking_style") or f"Consistent likeness for {name}",
                        distinguishing_features=p.get("suggested_tone_cues") or [],
                        immutable_traits=p.get("dominant_emotions") or [],
                    )
                )
        else:
            for name in sorted(names) or ["Narrator"]:
                character_prompts.append(
                    CharacterVideoPrompt(
                        character_id=_slug(name),
                        name=name,
                        consistency_prompt=(
                            f"Locked identity for {name}, same face and wardrobe across all clips."
                        ),
                        appearance=f"Photorealistic portrayal of {name}",
                        immutable_traits=[
                            "same face",
                            "same hair",
                            "same wardrobe unless scripted",
                        ],
                    )
                )

        return AgentResult(
            data=VideoGenPromptLLMOutput(
                title=title,
                scene_prompts=scene_prompts,
                character_prompts=character_prompts,
                generation_notes="Mock video-gen package (set OPENAI_API_KEY for LLM planning).",
            ),
            model="mock-video-gen",
            prompt_version=PROMPT_VERSION,
        )

    def _assemble(
        self,
        project_id: UUID,
        screenplay: dict,
        llm_out: VideoGenPromptLLMOutput,
    ) -> VideoGenPromptPackage:
        package = VideoGenPromptPackage(
            project_id=project_id,
            title=llm_out.title,
            fps=FPS,
            total_duration_seconds=0.0,
            total_frames=0,
            scene_prompts=llm_out.scene_prompts,
            character_prompts=llm_out.character_prompts,
            screenplay=screenplay,
            generation_notes=llm_out.generation_notes,
        )
        return self._normalize_timeline(package)

    def _normalize_timeline(self, package: VideoGenPromptPackage) -> VideoGenPromptPackage:
        cursor = 0.0
        fixed: list[SceneVideoPrompt] = []
        for i, scene in enumerate(
            sorted(package.scene_prompts, key=lambda s: s.sequence_number), start=1
        ):
            duration = scene.duration_seconds
            if duration < 2:
                duration = 4.0
            start = cursor
            end = cursor + duration
            cursor = end
            fixed.append(
                scene.model_copy(
                    update={
                        "sequence_number": i,
                        "scene_id": scene.scene_id or f"vg_{i:03d}",
                        "duration_seconds": round(duration, 2),
                        "start_seconds": round(start, 2),
                        "end_seconds": round(end, 2),
                        "fps": FPS,
                        "start_frame": int(round(start * FPS)),
                        "end_frame": int(round(end * FPS)),
                    }
                )
            )
        package.scene_prompts = fixed
        package.total_duration_seconds = round(cursor, 2)
        package.total_frames = int(round(cursor * FPS))
        package.fps = FPS
        return package


video_gen_prompt_agent = VideoGenPromptAgent()

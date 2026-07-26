from __future__ import annotations

import json
from collections.abc import Callable
from typing import Generic, TypeVar

from pydantic import BaseModel, Field, model_validator

from app.config import settings
from app.domain.production import (
    CharacterSpec,
    CinematicProjectCreate,
    CinematicScript,
    CreativeBrief,
    LocationSpec,
    PropSpec,
    VisualBible,
)
from app.integrations.llm.client import is_openai_configured
from app.integrations.llm.structured_output import complete_structured

T = TypeVar("T", bound=BaseModel)

BRIEF_PROMPT_VERSION = "cinematic_brief_v1"
SCRIPT_PROMPT_VERSION = "cinematic_script_v1"
WORLD_PROMPT_VERSION = "cinematic_world_v2"
REVISION_PROMPT_VERSION = "cinematic_revision_v1"


class WorldDraft(BaseModel):
    characters: list[CharacterSpec] = Field(min_length=1, max_length=8)
    locations: list[LocationSpec] = Field(min_length=1, max_length=8)
    props: list[PropSpec] = Field(default_factory=list, max_length=12)
    visual_bible: VisualBible

    @model_validator(mode="after")
    def validate_unique_entities(self) -> WorldDraft:
        values = [*self.characters, *self.locations, *self.props]
        ids = [item.entity_id for item in values]
        if len(ids) != len(set(ids)):
            raise ValueError("World entity IDs must be unique.")
        return self

    # Compatibility helpers keep callers concise while the production model is
    # now correctly plural.
    @property
    def character(self) -> CharacterSpec:
        return self.characters[0]

    @property
    def location(self) -> LocationSpec:
        return self.locations[0]

    @property
    def prop(self) -> PropSpec:
        if not self.props:
            raise ValueError("This world has no recurring prop.")
        return self.props[0]


class DirectorDraft(BaseModel, Generic[T]):
    value: T
    model: str
    prompt_version: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    latency_ms: int = 0
    fallback: bool = False
    warning: str | None = None

    def metadata(self) -> dict[str, str | int | bool | None]:
        return {
            "model": self.model,
            "prompt_version": self.prompt_version,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "latency_ms": self.latency_ms,
            "fallback": self.fallback,
            "warning": self.warning,
        }


class CinematicDirector:
    async def draft_brief(
        self,
        data: CinematicProjectCreate,
        fallback: Callable[[], CreativeBrief],
    ) -> DirectorDraft[CreativeBrief]:
        return await self._complete_or_fallback(
            system_prompt=(
                "You are the development director for a short cinematic film. "
                "Turn the supplied story idea into a precise creative contract. "
                "Preserve concrete story facts; do not replace the premise with a "
                "generic film. The logline must name the protagonist, objective, "
                "obstacle, and stakes. The three story-spine entries must be setup, "
                "irreversible choice, and emotional resolution. Design for exactly "
                f"{data.target_duration_seconds} seconds, 16:9, live-action cinematic "
                "clarity, and a small continuity-safe cast. State assumptions rather "
                "than inventing uncertain user facts."
            ),
            user_prompt=json.dumps(data.model_dump(mode="json"), indent=2),
            output_model=CreativeBrief,
            prompt_version=BRIEF_PROMPT_VERSION,
            fallback=fallback,
        )

    async def draft_script(
        self,
        *,
        brief: CreativeBrief,
        story: str,
        fallback: Callable[[], CinematicScript],
    ) -> DirectorDraft[CinematicScript]:
        return await self._complete_or_fallback(
            system_prompt=(
                "You are a screenwriter and editor creating a four-to-eight-beat "
                "cinematic short. Every beat must be filmable as one continuous shot with one "
                "primary visible action. Use only facts supported by the story and "
                "approved brief. Build threshold, pressure, choice, consequence, and "
                "afterimage. Beat durations must be positive, no more than 12 seconds, "
                f"and sum exactly to {brief.duration_seconds} seconds. Narration must "
                "be concise enough to perform within its beat. Keep continuity facts "
                "concrete: identity, wardrobe, geography, screen direction, and prop "
                "state. For each beat, list every visible named character in "
                "character_names, the visible location in location_name, and every "
                "recurring visible object in prop_names. Dialogue entries use keys "
                "speaker and text and preserve exact words."
            ),
            user_prompt=json.dumps(
                {
                    "approved_brief": brief.model_dump(mode="json"),
                    "source_story": story,
                },
                indent=2,
            ),
            output_model=CinematicScript,
            prompt_version=SCRIPT_PROMPT_VERSION,
            fallback=fallback,
        )

    async def draft_world(
        self,
        *,
        brief: CreativeBrief,
        script: CinematicScript,
        story: str,
        fallback: Callable[[], WorldDraft],
    ) -> DirectorDraft[WorldDraft]:
        result = await self._complete_or_fallback(
            system_prompt=(
                "You are a production designer and casting director for a cinematic "
                "short. Create a reusable production library containing every named "
                "on-screen character, every distinct location, every recurring or "
                "continuity-critical prop, and one coherent visual bible. "
                "Derive them from the source and approved script, never from generic "
                "genre shorthand. Descriptions must be visual and reusable by image "
                "and video generation systems. Lock identity, wardrobe, geography, "
                "landmarks, material details, lighting states, and prohibited drift. "
                "Use stable lowercase entity IDs prefixed char_, loc_, and prop_. "
                "Include only entities that appear or materially affect the film. "
                "Avoid copyrighted characters, celebrities, logos, and gratuitous "
                "neon science-fiction styling."
            ),
            user_prompt=json.dumps(
                {
                    "approved_brief": brief.model_dump(mode="json"),
                    "approved_script": script.model_dump(mode="json"),
                    "source_story": story,
                },
                indent=2,
            ),
            output_model=WorldDraft,
            prompt_version=WORLD_PROMPT_VERSION,
            fallback=fallback,
        )
        self._normalize_world_ids(result.value)
        return result

    async def revise(
        self,
        *,
        current: BaseModel,
        instruction: str,
        preserve: list[str],
        output_model: type[T],
        fallback: Callable[[], T],
    ) -> DirectorDraft[T]:
        return await self._complete_or_fallback(
            system_prompt=(
                "You are revising one approved film-production object. Apply the "
                "requested change fully while retaining all facts the user asked to "
                "preserve and every unrelated field. Return the complete revised "
                "object, never a fragment or commentary. Do not add revision notes "
                "inside creative prose. Preserve stable entity IDs, exact timings, "
                "and schema invariants unless the instruction explicitly requires "
                "a change."
            ),
            user_prompt=json.dumps(
                {
                    "current_object": current.model_dump(mode="json"),
                    "requested_change": instruction,
                    "preserve": preserve,
                },
                indent=2,
            ),
            output_model=output_model,
            prompt_version=REVISION_PROMPT_VERSION,
            fallback=fallback,
        )

    @staticmethod
    def _normalize_world_ids(world: WorldDraft) -> None:
        def slug(value: str) -> str:
            cleaned = "".join(
                character.lower() if character.isalnum() else "_"
                for character in value
            )
            return "_".join(part for part in cleaned.split("_") if part)[:80]

        seen: set[str] = set()
        for prefix, values in (
            ("char", world.characters),
            ("loc", world.locations),
            ("prop", world.props),
        ):
            for index, item in enumerate(values, start=1):
                supplied = item.entity_id.strip().lower()
                supplied_is_valid = (
                    supplied.startswith(f"{prefix}_")
                    and supplied == slug(supplied)
                )
                base = (
                    supplied
                    if supplied_is_valid
                    else f"{prefix}_{slug(item.name) or index}"
                )
                candidate = base
                suffix = 2
                while candidate in seen:
                    candidate = f"{base}_{suffix}"
                    suffix += 1
                item.entity_id = candidate
                seen.add(candidate)

    @staticmethod
    async def _complete_or_fallback(
        *,
        system_prompt: str,
        user_prompt: str,
        output_model: type[T],
        prompt_version: str,
        fallback: Callable[[], T],
    ) -> DirectorDraft[T]:
        if not is_openai_configured():
            return DirectorDraft(
                value=fallback(),
                model="deterministic-local",
                prompt_version=prompt_version,
                fallback=True,
                warning="OPENAI_API_KEY is not configured.",
            )
        try:
            value, usage = await complete_structured(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                output_model=output_model,
                model=settings.openai_reasoning_model,
            )
            return DirectorDraft(
                value=value,
                model=usage.model,
                prompt_version=prompt_version,
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                latency_ms=usage.latency_ms,
            )
        except Exception as error:
            if settings.app_env.lower() in {"production", "staging"}:
                raise
            return DirectorDraft(
                value=fallback(),
                model="deterministic-local",
                prompt_version=prompt_version,
                fallback=True,
                warning=f"Director inference failed: {type(error).__name__}",
            )


cinematic_director = CinematicDirector()

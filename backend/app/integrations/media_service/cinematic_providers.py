from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.config import Settings, settings
from app.domain.production import GenerationPurpose, ShotSpec


class ProviderCapability(BaseModel):
    provider_id: str
    display_name: str
    configured: bool
    input_modalities: list[str]
    supports_human_references: bool
    max_image_references: int = 0
    supports_first_frame: bool = False
    supports_last_frame: bool = False
    supports_native_audio: bool = False
    supports_audio_reference: bool = False
    supports_multi_shot: bool = False
    supported_durations: list[int] = Field(default_factory=list)
    supported_resolutions: list[str] = Field(default_factory=list)
    cost_class: Literal["free", "standard", "premium"]
    role: str
    missing_resources: list[str] = Field(default_factory=list)


class ProviderRoute(BaseModel):
    provider_id: str
    purpose: GenerationPurpose
    reason: str


class CinematicProviderRegistry:
    def __init__(self, runtime: Settings = settings):
        self.settings = runtime

    def capabilities(self) -> list[ProviderCapability]:
        configured = bool(self.settings.openai_api_key)
        missing = [] if configured else ["OPENAI_API_KEY"]
        return [
            ProviderCapability(
                provider_id="openai_director",
                display_name="OpenAI structured director",
                configured=configured,
                input_modalities=["text"],
                supports_human_references=False,
                cost_class="standard",
                role=(
                    "Story development, timed screenplay, production design, "
                    "and continuity contracts."
                ),
                missing_resources=missing,
            ),
            ProviderCapability(
                provider_id="gpt_image_2",
                display_name="GPT Image 2",
                configured=configured,
                input_modalities=["text", "image"],
                supports_human_references=True,
                max_image_references=12,
                supported_resolutions=["draft", "high"],
                cost_class="standard",
                role="Identity portraits, world assets, props, edits, and keyframes.",
                missing_resources=missing,
            ),
            ProviderCapability(
                provider_id="sora_2_pro",
                display_name="Sora 2 Pro",
                configured=configured,
                input_modalities=["text"],
                supports_human_references=False,
                max_image_references=0,
                supports_first_frame=False,
                supports_last_frame=False,
                supports_native_audio=True,
                supported_durations=[4, 8, 12, 16, 20],
                supported_resolutions=["720p", "1080p"],
                cost_class="premium",
                role=(
                    "First-frame cinematic motion with synchronized native "
                    "audio through the OpenAI Videos API."
                ),
                missing_resources=missing,
            ),
            ProviderCapability(
                provider_id="openai_tts",
                display_name="OpenAI text to speech",
                configured=configured,
                input_modalities=["text"],
                supports_human_references=False,
                supports_native_audio=True,
                supported_durations=list(range(1, 301)),
                supported_resolutions=[],
                cost_class="standard",
                role="Narration and character performances through OpenAI speech.",
                missing_resources=missing,
            ),
        ]

    def route_video(
        self,
        shot: ShotSpec,
        purpose: GenerationPurpose,
        *,
        requires_audio_reference: bool = False,
    ) -> ProviderRoute:
        if self.settings.cinematic_media_mode != "openai":
            raise RuntimeError(
                "Only CINEMATIC_MEDIA_MODE=openai is supported."
            )
        capability = next(
            item for item in self.capabilities() if item.provider_id == "sora_2_pro"
        )
        if requires_audio_reference:
            raise RuntimeError(
                "OpenAI-only mode does not support audio-reference conditioning."
            )
        if not capability.configured:
            raise RuntimeError("OPENAI_API_KEY is required for Sora video generation.")
        return ProviderRoute(
            provider_id="sora_2_pro",
            purpose=purpose,
            reason="The shot is routed directly to the OpenAI Videos API.",
        )


cinematic_provider_registry = CinematicProviderRegistry()

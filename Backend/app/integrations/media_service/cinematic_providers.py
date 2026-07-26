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
        services_enabled = self.settings.cinematic_media_mode == "services"
        director_configured = bool(self.settings.openai_api_key)
        media_configured = bool(
            services_enabled
            and self.settings.media_service_base_url
            and self.settings.media_service_token
            and self.settings.cinematic_worker_proxy_token
        )
        character_configured = bool(
            services_enabled
            and self.settings.character_service_base_url
            and self.settings.character_service_token
            and media_configured
        )
        seedance_configured = bool(
            services_enabled
            and self.settings.seedance_service_base_url
            and self.settings.seedance_service_token
        )
        audio_configured = bool(
            services_enabled
            and self.settings.audio_service_base_url
            and self.settings.audio_service_token
        )
        selected_video_provider = self.settings.cinematic_video_provider
        return [
            ProviderCapability(
                provider_id="local_simulator",
                display_name="Local validation renderer",
                configured=True,
                input_modalities=["text", "timeline"],
                supports_human_references=False,
                supported_durations=list(range(1, 61)),
                supported_resolutions=["1080p"],
                cost_class="free",
                role="Deterministic end-to-end tests and review slates.",
            ),
            ProviderCapability(
                provider_id="openai_director",
                display_name="OpenAI structured director",
                configured=director_configured,
                input_modalities=["text"],
                supports_human_references=False,
                cost_class="standard",
                role=(
                    "Story development, timed screenplay, production design, "
                    "and continuity contracts."
                ),
                missing_resources=([] if director_configured else ["OPENAI_API_KEY"]),
            ),
            ProviderCapability(
                provider_id="gpt_image_2",
                display_name="GPT Image 2",
                configured=media_configured,
                input_modalities=["text", "image"],
                supports_human_references=True,
                max_image_references=12,
                supported_resolutions=["draft", "high"],
                cost_class="standard",
                role="Identity portraits, world assets, props, edits, and keyframes.",
                missing_resources=(
                    []
                    if media_configured
                    else [
                        "CINEMATIC_MEDIA_MODE=services",
                        "MEDIA_SERVICE_TOKEN",
                        "CINEMATIC_WORKER_PROXY_TOKEN",
                    ]
                ),
            ),
            ProviderCapability(
                provider_id="character_service",
                display_name="Orpheus Character Service",
                configured=character_configured,
                input_modalities=["image"],
                supports_human_references=True,
                max_image_references=1,
                supported_resolutions=["high"],
                cost_class="standard",
                role=(
                    "Normalizes approved identity portraits and creates the "
                    "multi-angle reference grid used by every shot."
                ),
                missing_resources=(
                    []
                    if character_configured
                    else [
                        "CHARACTER_SERVICE_BASE_URL",
                        "CHARACTER_SERVICE_TOKEN",
                    ]
                ),
            ),
            ProviderCapability(
                provider_id="sora_2_pro",
                display_name="Sora 2 Pro",
                configured=(
                    media_configured
                    and selected_video_provider == "sora_2_pro"
                ),
                input_modalities=["text", "image"],
                supports_human_references=False,
                max_image_references=1,
                supports_first_frame=True,
                supports_last_frame=False,
                supports_native_audio=True,
                supported_durations=[4, 8, 12, 16, 20],
                supported_resolutions=["720p", "1080p"],
                cost_class="premium",
                role=(
                    "First-frame cinematic motion with synchronized native "
                    "audio. Scheduled for API shutdown on September 24, 2026."
                ),
                missing_resources=(
                    []
                    if (
                        media_configured
                        and selected_video_provider == "sora_2_pro"
                    )
                    else [
                        "CINEMATIC_MEDIA_MODE=services",
                        "CINEMATIC_VIDEO_PROVIDER=sora_2_pro",
                        "MEDIA_SERVICE_TOKEN",
                        "CINEMATIC_WORKER_PROXY_TOKEN",
                    ]
                ),
            ),
            ProviderCapability(
                provider_id="veo_3_1",
                display_name="Veo 3.1",
                configured=(
                    media_configured
                    and selected_video_provider == "veo_3_1"
                ),
                input_modalities=["text", "image"],
                supports_human_references=True,
                max_image_references=3,
                supports_first_frame=True,
                supports_last_frame=True,
                supports_native_audio=True,
                supported_durations=[4, 6, 8],
                supported_resolutions=["720p", "1080p", "4k"],
                cost_class="premium",
                role="Anchored cinematic motion and final shots.",
                missing_resources=(
                    []
                    if (
                        media_configured
                        and selected_video_provider == "veo_3_1"
                    )
                    else [
                        "CINEMATIC_MEDIA_MODE=services",
                        "CINEMATIC_VIDEO_PROVIDER=veo_3_1",
                        "MEDIA_SERVICE_TOKEN",
                        "CINEMATIC_WORKER_PROXY_TOKEN",
                    ]
                ),
            ),
            ProviderCapability(
                provider_id="seedance_2",
                display_name="Seedance 2.0",
                configured=seedance_configured,
                input_modalities=["text", "image", "video", "audio"],
                supports_human_references=True,
                max_image_references=9,
                supports_audio_reference=True,
                supports_multi_shot=True,
                supported_durations=[5, 10, 15],
                supported_resolutions=["720p", "1080p"],
                cost_class="premium",
                role="Reference-heavy, audio-conditioned, and multi-shot work.",
                missing_resources=(
                    []
                    if seedance_configured
                    else [
                        "SEEDANCE_SERVICE_BASE_URL",
                        "SEEDANCE_SERVICE_TOKEN",
                    ]
                ),
            ),
            ProviderCapability(
                provider_id="elevenlabs",
                display_name="ElevenLabs",
                configured=audio_configured,
                input_modalities=["text", "audio"],
                supports_human_references=True,
                supports_audio_reference=True,
                supports_native_audio=True,
                supported_durations=list(range(1, 301)),
                supported_resolutions=[],
                cost_class="standard",
                role="Voice casting, performances, effects, ambience, and score.",
                missing_resources=(
                    []
                    if audio_configured
                    else ["AUDIO_SERVICE_BASE_URL", "AUDIO_SERVICE_TOKEN"]
                ),
            ),
        ]

    def route_video(
        self,
        shot: ShotSpec,
        purpose: GenerationPurpose,
        *,
        requires_audio_reference: bool = False,
    ) -> ProviderRoute:
        by_id = {item.provider_id: item for item in self.capabilities()}
        if self.settings.cinematic_media_mode == "local":
            return ProviderRoute(
                provider_id="local_simulator",
                purpose=purpose,
                reason="The project is configured for deterministic local validation.",
            )
        if requires_audio_reference and by_id["seedance_2"].configured:
            return ProviderRoute(
                provider_id="seedance_2",
                purpose=purpose,
                reason="The shot requires direct audio-reference conditioning.",
            )
        selected = self.settings.cinematic_video_provider
        if selected in by_id and by_id[selected].configured:
            return ProviderRoute(
                provider_id=selected,
                purpose=purpose,
                reason=(
                    "The shot is routed through the configured publication "
                    "provider and its approved provider-specific controls."
                ),
            )
        raise RuntimeError(
            "No configured video provider can satisfy the cinematic shot."
        )


cinematic_provider_registry = CinematicProviderRegistry()

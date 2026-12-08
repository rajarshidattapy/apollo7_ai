from __future__ import annotations

from tribe_service.models import CriticJobMetadata, ShotContext, SourceInfo
from tribe_service.scoring import (
    Calibration,
    EngagementScorer,
    RawAnalysis,
    RawWindow,
)


def source() -> SourceInfo:
    return SourceInfo(
        filename="scene.mp4",
        sha256="a" * 64,
        bytes=1024,
        duration_seconds=20,
        width=1920,
        height=1080,
        source_fps=24,
    )


def window(index: int, activation: float) -> RawWindow:
    return RawWindow(
        index=index,
        start_seconds=index * 10,
        end_seconds=(index + 1) * 10,
        timesteps=5,
        vertex_mean=activation,
        vertex_std=0.1,
        group_means={
            "visual": activation,
            "attention_control": activation,
            "language_semantic": activation,
            "auditory_speech": activation,
            "motor_somato": activation,
        },
    )


def scorer() -> EngagementScorer:
    return EngagementScorer(
        Calibration.load(None, default_pass_threshold=0.58)
    )


def test_high_activation_video_passes_without_retry_prompt() -> None:
    result = scorer().score(
        job_id="1" * 32,
        model_name="facebook/tribev2",
        metadata=CriticJobMetadata(),
        analysis=RawAnalysis(
            source=source(),
            windows=[window(0, 0.5), window(1, 0.45)],
        ),
    )

    assert result.passed is True
    assert result.overall_score > 0.8
    assert result.retry_prompt is None
    assert result.calibration.mode == "experimental_default"


def test_weak_window_produces_timestamped_generator_feedback() -> None:
    metadata = CriticJobMetadata(
        scene_id="scene-1",
        shots=[
            ShotContext(shot_id="shot-1", start_seconds=0, end_seconds=10),
            ShotContext(shot_id="shot-2", start_seconds=10, end_seconds=20),
        ],
    )
    result = scorer().score(
        job_id="2" * 32,
        model_name="facebook/tribev2",
        metadata=metadata,
        analysis=RawAnalysis(
            source=source(),
            windows=[window(0, 0.45), window(1, -0.45)],
        ),
    )

    assert result.passed is False
    assert result.generator_feedback.decision == "revise"
    assert result.retry_prompt
    assert result.issues[0].code == "weak_engagement_window"
    assert result.issues[0].shot_id == "shot-2"
    assert result.generator_feedback.revision_targets[0].start_seconds == 10

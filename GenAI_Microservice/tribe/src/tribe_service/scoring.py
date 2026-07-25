from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from statistics import fmean, pstdev

from .models import (
    CalibrationInfo,
    CriticIssue,
    CriticJobMetadata,
    CriticResult,
    GeneratorFeedback,
    RevisionTarget,
    ScoreDimension,
    SourceInfo,
    TimelineWindow,
    utc_now_iso,
)

DIMENSION_GROUPS = {
    "visual_engagement": "visual",
    "attention_control": "attention_control",
    "semantic_integration": "language_semantic",
    "social_audio_inference": "auditory_speech",
    "embodied_response": "motor_somato",
}

DIMENSION_INTERPRETATIONS = {
    "visual_engagement": "Predicted response in visual cortical regions.",
    "attention_control": "Predicted recruitment of attention and control regions.",
    "semantic_integration": (
        "Predicted recruitment of language/semantic regions from video."
    ),
    "social_audio_inference": (
        "Predicted response in auditory/speech-associated regions."
    ),
    "embodied_response": "Predicted motor and somatosensory response.",
    "temporal_coherence": "Stability of the engagement proxy across the full video.",
}

DEFAULT_WEIGHTS = {
    "visual_engagement": 0.34,
    "attention_control": 0.34,
    "semantic_integration": 0.16,
    "social_audio_inference": 0.06,
    "embodied_response": 0.10,
}


@dataclass(frozen=True)
class RawWindow:
    index: int
    start_seconds: float
    end_seconds: float
    timesteps: int
    vertex_mean: float
    vertex_std: float
    group_means: dict[str, float]


@dataclass(frozen=True)
class RawAnalysis:
    source: SourceInfo
    windows: list[RawWindow]


@dataclass(frozen=True)
class Calibration:
    centers: dict[str, float]
    scales: dict[str, float]
    weights: dict[str, float]
    pass_threshold: float
    minimum_window_score: float
    drop_threshold: float
    path: Path | None

    @classmethod
    def load(
        cls, path: Path | None, *, default_pass_threshold: float
    ) -> Calibration:
        if path is None:
            return cls(
                centers={name: 0.0 for name in DIMENSION_GROUPS},
                scales={name: 0.25 for name in DIMENSION_GROUPS},
                weights=dict(DEFAULT_WEIGHTS),
                pass_threshold=default_pass_threshold,
                minimum_window_score=0.46,
                drop_threshold=0.10,
                path=None,
            )
        payload = json.loads(path.read_text(encoding="utf-8"))
        centers = _number_map(payload.get("centers"), DIMENSION_GROUPS, 0.0)
        scales = _number_map(payload.get("scales"), DIMENSION_GROUPS, 0.25)
        if any(value <= 0 for value in scales.values()):
            raise ValueError("Calibration scales must be positive")
        weights = _number_map(payload.get("weights"), DIMENSION_GROUPS, 0.0)
        if sum(weights.values()) <= 0:
            raise ValueError("Calibration must contain at least one positive weight")
        return cls(
            centers=centers,
            scales=scales,
            weights=weights,
            pass_threshold=float(
                payload.get("pass_threshold", default_pass_threshold)
            ),
            minimum_window_score=float(
                payload.get("minimum_window_score", 0.46)
            ),
            drop_threshold=float(payload.get("drop_threshold", 0.10)),
            path=path,
        )


class EngagementScorer:
    def __init__(self, calibration: Calibration):
        self.calibration = calibration

    def score(
        self,
        *,
        job_id: str,
        model_name: str,
        metadata: CriticJobMetadata,
        analysis: RawAnalysis,
    ) -> CriticResult:
        if not analysis.windows:
            raise ValueError("TRIBE produced no analysis windows")
        scored_windows = [self._score_window(item) for item in analysis.windows]
        dimensions = self._dimensions(scored_windows, analysis.windows)
        coherence = dimensions["temporal_coherence"].score
        weighted = _weighted_mean(
            {
                name: dimensions[name].score
                for name in self.calibration.weights
            },
            self.calibration.weights,
        )
        overall = _clamp(weighted * 0.88 + coherence * 0.12)
        timeline = [
            TimelineWindow(
                index=raw.index,
                start_seconds=raw.start_seconds,
                end_seconds=raw.end_seconds,
                score=window_score,
                shot_id=_shot_for_window(
                    raw.start_seconds, raw.end_seconds, metadata
                ),
                dominant_dimension=max(dimension_scores, key=dimension_scores.get),
                weakest_dimension=min(dimension_scores, key=dimension_scores.get),
                dimension_scores=dimension_scores,
                raw_group_activations=dict(raw.group_means),
                timesteps=raw.timesteps,
            )
            for raw, (window_score, dimension_scores) in zip(
                analysis.windows, scored_windows, strict=True
            )
        ]
        issues = self._issues(
            overall=overall,
            dimensions=dimensions,
            timeline=timeline,
        )
        passed = (
            overall >= self.calibration.pass_threshold
            and not any(issue.severity == "critical" for issue in issues)
        )
        targets = _revision_targets(issues)
        retry_prompt = _retry_prompt(issues)
        feedback = GeneratorFeedback(
            decision="accept" if passed else "revise",
            retry_prompt=retry_prompt,
            revision_targets=targets,
            preserve=[
                "approved character identity and anchor frames",
                "continuity outside the listed revision windows",
                "successful visual beats that are not named in the corrections",
            ],
        )
        calibration_info = CalibrationInfo(
            mode=(
                "calibrated"
                if self.calibration.path is not None
                else "experimental_default"
            ),
            path=str(self.calibration.path) if self.calibration.path else None,
            confidence="medium" if self.calibration.path else "low",
            caveat=(
                "The score is an experimental engagement proxy derived from predicted "
                "fMRI responses. It is not a clinical measurement or a validated "
                "guarantee of audience preference. Calibrate it on held-out videos "
                "and outcome labels before treating the absolute score as predictive."
            ),
        )
        return CriticResult(
            job_id=job_id,
            project_id=metadata.project_id,
            scene_id=metadata.scene_id,
            attempt=metadata.attempt,
            passed=passed,
            overall_score=round(overall, 6),
            engagement_score=round(overall * 100),
            dimensions=dimensions,
            timeline=timeline,
            issues=issues,
            retry_prompt=retry_prompt,
            generator_feedback=feedback,
            source=analysis.source,
            model=model_name,
            calibration=calibration_info,
            created_at=utc_now_iso(),
        )

    def _score_window(
        self, window: RawWindow
    ) -> tuple[float, dict[str, float]]:
        dimensions = {
            name: _activation_score(
                window.group_means.get(group, 0.0),
                center=self.calibration.centers[name],
                scale=self.calibration.scales[name],
            )
            for name, group in DIMENSION_GROUPS.items()
        }
        return _weighted_mean(dimensions, self.calibration.weights), dimensions

    def _dimensions(
        self,
        scored_windows: list[tuple[float, dict[str, float]]],
        raw_windows: list[RawWindow],
    ) -> dict[str, ScoreDimension]:
        output: dict[str, ScoreDimension] = {}
        for name, group in DIMENSION_GROUPS.items():
            values = [item[1][name] for item in scored_windows]
            raw_values = [item.group_means.get(group, 0.0) for item in raw_windows]
            output[name] = ScoreDimension(
                score=round(fmean(values), 6),
                raw_mean_activation=round(fmean(raw_values), 8),
                trend=round(_trend(values), 6),
                interpretation=DIMENSION_INTERPRETATIONS[name],
            )
        window_scores = [item[0] for item in scored_windows]
        coherence = _clamp(1.0 - pstdev(window_scores) * 2.5)
        output["temporal_coherence"] = ScoreDimension(
            score=round(coherence, 6),
            raw_mean_activation=round(pstdev(window_scores), 8),
            trend=round(_trend(window_scores), 6),
            interpretation=DIMENSION_INTERPRETATIONS["temporal_coherence"],
        )
        return output

    def _issues(
        self,
        *,
        overall: float,
        dimensions: dict[str, ScoreDimension],
        timeline: list[TimelineWindow],
    ) -> list[CriticIssue]:
        issues: list[CriticIssue] = []
        weakest = min(timeline, key=lambda item: item.score)
        relative_drop = max(item.score for item in timeline) - weakest.score
        if (
            weakest.score < self.calibration.minimum_window_score
            or relative_drop >= self.calibration.drop_threshold
        ):
            issues.append(
                CriticIssue(
                    code="weak_engagement_window",
                    severity="critical" if weakest.score < 0.28 else "warning",
                    shot_id=weakest.shot_id,
                    timestamp_seconds=weakest.start_seconds,
                    end_seconds=weakest.end_seconds,
                    message=(
                        f"The {weakest.start_seconds:.1f}–{weakest.end_seconds:.1f}s "
                        "window is the weakest predicted engagement segment."
                    ),
                    correction=(
                        f"Revise {weakest.start_seconds:.1f}–"
                        f"{weakest.end_seconds:.1f}s with one clearer focal action, "
                        "stronger cause-and-effect, and a visually distinct change. "
                        "Preserve character identity and continuity."
                    ),
                )
            )
        attention = dimensions["attention_control"]
        if attention.score < 0.47:
            issues.append(
                CriticIssue(
                    code="weak_attention_control",
                    severity="warning",
                    timestamp_seconds=weakest.start_seconds,
                    end_seconds=weakest.end_seconds,
                    shot_id=weakest.shot_id,
                    message="The attention/control response proxy is weak.",
                    correction=(
                        "Reduce competing motion, establish one dominant subject, "
                        "and make the important action readable before adding camera "
                        "movement."
                    ),
                )
            )
        visual = dimensions["visual_engagement"]
        if visual.score < 0.47:
            issues.append(
                CriticIssue(
                    code="weak_visual_engagement",
                    severity="warning",
                    timestamp_seconds=weakest.start_seconds,
                    end_seconds=weakest.end_seconds,
                    shot_id=weakest.shot_id,
                    message="The visual-response proxy is weak.",
                    correction=(
                        "Increase subject/background separation, visual contrast, "
                        "and meaningful composition changes without introducing "
                        "identity drift or unnecessary cuts."
                    ),
                )
            )
        overall_trend = _trend([item.score for item in timeline])
        if overall_trend <= -self.calibration.drop_threshold:
            final = timeline[-1]
            issues.append(
                CriticIssue(
                    code="late_engagement_drop",
                    severity="warning",
                    timestamp_seconds=final.start_seconds,
                    end_seconds=final.end_seconds,
                    shot_id=final.shot_id,
                    message="The engagement proxy declines toward the ending.",
                    correction=(
                        "Escalate the final beat, reveal a consequential change, "
                        "and finish on a clear unresolved question or emotional turn."
                    ),
                )
            )
        if not issues and overall < self.calibration.pass_threshold:
            issues.append(
                CriticIssue(
                    code="engagement_below_threshold",
                    severity="warning",
                    timestamp_seconds=weakest.start_seconds,
                    end_seconds=weakest.end_seconds,
                    shot_id=weakest.shot_id,
                    message=(
                        "The overall engagement proxy is below the configured gate."
                    ),
                    correction=(
                        "Strengthen the central action and narrative consequence in "
                        "the weakest window while preserving approved anchors."
                    ),
                )
            )
        return issues


def _number_map(
    payload: object,
    keys: dict[str, str],
    default: float,
) -> dict[str, float]:
    values = payload if isinstance(payload, dict) else {}
    return {key: float(values.get(key, default)) for key in keys}


def _activation_score(value: float, *, center: float, scale: float) -> float:
    exponent = max(min((value - center) / scale, 60.0), -60.0)
    return 1.0 / (1.0 + math.exp(-exponent))


def _weighted_mean(values: dict[str, float], weights: dict[str, float]) -> float:
    total = sum(max(weight, 0.0) for weight in weights.values())
    if total <= 0:
        raise ValueError("At least one scoring weight must be positive")
    weighted_sum = sum(
        values[name] * max(weight, 0.0) for name, weight in weights.items()
    )
    return weighted_sum / total


def _trend(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    midpoint = max(len(values) // 2, 1)
    early = fmean(values[:midpoint])
    late = fmean(values[midpoint:])
    return late - early


def _shot_for_window(
    start_seconds: float,
    end_seconds: float,
    metadata: CriticJobMetadata,
) -> str | None:
    midpoint = (start_seconds + end_seconds) / 2
    for shot in metadata.shots:
        if shot.start_seconds <= midpoint < shot.end_seconds:
            return shot.shot_id
    return None


def _revision_targets(issues: list[CriticIssue]) -> list[RevisionTarget]:
    targets: list[RevisionTarget] = []
    seen: set[tuple[float, float, str | None]] = set()
    for issue in issues:
        if issue.timestamp_seconds is None or issue.end_seconds is None:
            continue
        key = (issue.timestamp_seconds, issue.end_seconds, issue.shot_id)
        if key in seen:
            existing = next(
                item
                for item in targets
                if (item.start_seconds, item.end_seconds, item.shot_id) == key
            )
            existing.changes.append(issue.correction)
            continue
        seen.add(key)
        targets.append(
            RevisionTarget(
                priority=len(targets) + 1,
                shot_id=issue.shot_id,
                start_seconds=issue.timestamp_seconds,
                end_seconds=issue.end_seconds,
                reason=issue.message,
                changes=[issue.correction],
            )
        )
    return targets


def _retry_prompt(issues: list[CriticIssue]) -> str | None:
    if not issues:
        return None
    corrections = " ".join(
        f"{index}. {issue.correction}"
        for index, issue in enumerate(issues[:3], start=1)
    )
    return (
        "Revise only the identified weak portions; preserve approved identity, "
        f"anchors, and continuity elsewhere. {corrections}"
    )


def _clamp(value: float) -> float:
    return min(max(value, 0.0), 1.0)

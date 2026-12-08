from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

from tribe_service.config import Settings
from tribe_service.media import VideoProbe
from tribe_service.runtime import TribeRuntime, _rows_for_window
from tribe_service.video_batching import _feature_cache_path


class FakeModel:
    def __init__(self) -> None:
        self.calls = 0
        self.events: pd.DataFrame | None = None

    def predict(
        self, *, events: pd.DataFrame, verbose: bool
    ) -> tuple[np.ndarray, list[SimpleNamespace]]:
        self.calls += 1
        self.events = events
        assert verbose is False
        predictions = np.arange(12, dtype=np.float32).reshape(6, 2)
        segments = [SimpleNamespace(start=float(index)) for index in range(6)]
        return predictions, segments


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        api_key="test-secret",
        model_name="facebook/tribev2",
        device="cpu",
        require_cuda=False,
        data_dir=tmp_path / "data",
        cache_dir=tmp_path / "cache",
        max_video_seconds=60,
        max_upload_bytes=1024 * 1024,
        clip_seconds=2,
        fps=10,
        pass_threshold=0.58,
        calibration_path=None,
        log_level="INFO",
    )


def test_analyze_uses_one_full_video_model_pass(tmp_path: Path, monkeypatch) -> None:
    model = FakeModel()
    runtime = TribeRuntime(_settings(tmp_path))
    runtime.model = model
    runtime.np = np
    runtime.pd = pd
    runtime.summarize_by_roi = lambda prediction, **_kwargs: [
        float(np.mean(prediction))
    ]
    runtime.group_indices = {
        "visual": [0],
        "auditory_speech": [0],
        "language_semantic": [0],
        "attention_control": [0],
        "motor_somato": [0],
    }

    monkeypatch.setattr(
        "tribe_service.runtime.probe_video",
        lambda *_args, **_kwargs: VideoProbe(
            duration_seconds=6,
            width=1280,
            height=720,
            fps=24,
            codec="h264",
        ),
    )
    clip_calls: list[tuple[float, float, int]] = []

    def fake_make_clip(
        _source: Path,
        destination: Path,
        *,
        offset_seconds: float,
        duration_seconds: float,
        fps: int,
    ) -> None:
        destination.touch()
        clip_calls.append((offset_seconds, duration_seconds, fps))

    monkeypatch.setattr("tribe_service.runtime.make_clip", fake_make_clip)
    progress: list[tuple[int, int, str]] = []
    source = tmp_path / "source.mp4"
    source.touch()

    result = runtime.analyze(
        path=source,
        original_filename="source.mp4",
        source_sha256="abc123",
        source_bytes=100,
        progress=lambda current, total, stage: progress.append((current, total, stage)),
    )

    assert model.calls == 1
    assert clip_calls == [(0.0, 6, 10)]
    assert model.events is not None
    assert len(model.events) == 1
    assert model.events.iloc[0]["duration"] == 6
    assert [window.timesteps for window in result.windows] == [2, 2, 2]
    assert [
        (window.start_seconds, window.end_seconds) for window in result.windows
    ] == [(0, 2), (2, 4), (4, 6)]
    assert progress == [
        (0, 3, "preprocessing_video"),
        (0, 3, "inferring_video"),
        (1, 3, "completed_window_1"),
        (2, 3, "completed_window_2"),
        (3, 3, "completed_window_3"),
    ]


def test_rows_for_overlapping_final_window() -> None:
    segments = [SimpleNamespace(start=float(index)) for index in range(58)]

    assert _rows_for_window(segments, start_seconds=40, end_seconds=50) == list(
        range(40, 50)
    )
    assert _rows_for_window(segments, start_seconds=48, end_seconds=58) == list(
        range(48, 58)
    )


def test_feature_cache_is_scoped_to_normalized_video() -> None:
    event = SimpleNamespace(filepath="/tmp/job/normalized.mp4")

    assert _feature_cache_path(event) == Path(
        "/tmp/job/normalized.mp4.orpheus-vjepa.npy"
    )

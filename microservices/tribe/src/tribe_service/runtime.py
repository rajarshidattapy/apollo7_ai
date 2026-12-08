from __future__ import annotations

import logging
import os
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .config import Settings
from .media import make_clip, probe_video, require_media_tools, window_offsets
from .models import SourceInfo
from .scoring import RawAnalysis, RawWindow
from .video_batching import enable_vjepa_batching

LOGGER = logging.getLogger(__name__)

ROI_GROUPS = {
    "visual": {
        "V1",
        "V2",
        "V3",
        "V4",
        "V3A",
        "V3B",
        "V6",
        "V6A",
        "V7",
        "LO1",
        "LO2",
        "LO3",
        "MT",
        "MST",
        "FFC",
        "PIT",
        "PHA1",
        "PHA2",
        "PHA3",
        "VMV1",
        "VMV2",
        "VMV3",
        "VVC",
    },
    "auditory_speech": {
        "A1",
        "A4",
        "A5",
        "LBelt",
        "MBelt",
        "PBelt",
        "RI",
        "STGa",
        "TA2",
        "STSda",
        "STSdp",
        "STSva",
        "STSvp",
    },
    "language_semantic": {
        "44",
        "45",
        "47l",
        "p47r",
        "IFJa",
        "IFJp",
        "IFSa",
        "IFSp",
        "TGd",
        "TGv",
        "TE1a",
        "TE1p",
        "TE2a",
        "TE2p",
    },
    "attention_control": {
        "FEF",
        "PEF",
        "IP0",
        "IP1",
        "IP2",
        "LIPd",
        "LIPv",
        "AIP",
        "MIP",
        "VIP",
        "8Av",
        "8Ad",
        "8BL",
        "8C",
        "9-46d",
        "9-46v",
        "SCEF",
    },
    "motor_somato": {
        "1",
        "2",
        "3a",
        "3b",
        "4",
        "5m",
        "5mv",
        "5L",
        "5hv",
        "6a",
        "6d",
        "6ma",
        "6mp",
        "6r",
        "6v",
        "24dd",
        "24dv",
    },
}

ProgressCallback = Callable[[int, int, str], None]


class TribeRuntime:
    """A single, process-wide TRIBE model runtime."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.model: Any | None = None
        self.np: Any | None = None
        self.pd: Any | None = None
        self.summarize_by_roi: Any | None = None
        self.group_indices: dict[str, list[int]] = {}
        self.gpu_name: str | None = None

    def initialize(self) -> None:
        require_media_tools()
        self.settings.cache_dir.mkdir(parents=True, exist_ok=True)
        self.settings.model_cache_dir.mkdir(parents=True, exist_ok=True)
        self.settings.mne_dir.mkdir(parents=True, exist_ok=True)
        os.environ.setdefault("HF_HOME", str(self.settings.cache_dir / "huggingface"))
        os.environ.setdefault("MNE_DATA", str(self.settings.mne_dir))

        import mne
        import numpy as np
        import pandas as pd
        import torch
        from tribev2.demo_utils import TribeModel
        from tribev2.utils import get_hcp_labels, summarize_by_roi

        enable_vjepa_batching(
            self.settings.video_batch_size,
            precision=self.settings.video_precision,
        )
        if self.settings.require_cuda and not torch.cuda.is_available():
            raise RuntimeError("CUDA is required but no CUDA GPU is available")
        if self.settings.device.startswith("cuda") and not torch.cuda.is_available():
            raise RuntimeError(
                f"TRIBE_DEVICE={self.settings.device} but CUDA is unavailable"
            )
        if torch.cuda.is_available():
            index = torch.cuda.current_device()
            properties = torch.cuda.get_device_properties(index)
            self.gpu_name = properties.name
            memory_gib = properties.total_memory / (1024**3)
            LOGGER.info("Using GPU %s with %.1f GiB VRAM", self.gpu_name, memory_gib)
            if self.settings.require_cuda and memory_gib < 20:
                raise RuntimeError(
                    f"TRIBE requires at least 20 GiB VRAM; found {memory_gib:.1f} GiB"
                )
            torch.set_float32_matmul_precision("high")

        lite_root = (self.settings.mne_dir / "mne-lite").resolve()
        subjects_dir = lite_root / "subjects"
        subjects_dir.mkdir(parents=True, exist_ok=True)
        mne.datasets.fetch_fsaverage(subjects_dir=subjects_dir, verbose=False)
        # TRIBE's HCP helper asks for the MNE sample path even though it only
        # needs the fsaverage subject. Point it at our small persistent cache.
        mne.datasets.sample.data_path = lambda *args, **kwargs: lite_root

        left = list(get_hcp_labels(mesh="fsaverage5", combine=False, hemi="left"))
        right = list(get_hcp_labels(mesh="fsaverage5", combine=False, hemi="right"))
        roi_labels = [f"{name}-lh" for name in left] + [f"{name}-rh" for name in right]
        self.group_indices = {
            group_name: [
                index
                for index, roi in enumerate(roi_labels)
                if _strip_hemi(roi) in members
            ]
            for group_name, members in ROI_GROUPS.items()
        }
        empty_groups = [
            name for name, indices in self.group_indices.items() if not indices
        ]
        if empty_groups:
            raise RuntimeError(
                "No HCP labels matched ROI groups: " + ", ".join(empty_groups)
            )

        LOGGER.info(
            "Loading %s; first startup downloads model weights",
            self.settings.model_name,
        )
        self.model = TribeModel.from_pretrained(
            self.settings.model_name,
            cache_folder=self.settings.model_cache_dir,
            device=self.settings.device,
            config_update={"data": {"features_to_use": ["video"]}},
        )
        self.np = np
        self.pd = pd
        self.summarize_by_roi = summarize_by_roi
        LOGGER.info("TRIBE runtime is ready")

    def analyze(
        self,
        *,
        path: Path,
        original_filename: str,
        source_sha256: str,
        source_bytes: int,
        progress: ProgressCallback,
    ) -> RawAnalysis:
        if self.model is None or self.np is None or self.pd is None:
            raise RuntimeError("TRIBE runtime has not been initialized")
        probe = probe_video(path, max_duration_seconds=self.settings.max_video_seconds)
        offsets = window_offsets(probe.duration_seconds, self.settings.clip_seconds)
        windows: list[RawWindow] = []
        total = len(offsets)
        with tempfile.TemporaryDirectory(prefix="tribe-clips-") as directory:
            clip_dir = Path(directory)
            normalized_path = clip_dir / "normalized.mp4"
            progress(0, total, "preprocessing_video")
            preprocessing_started = time.perf_counter()
            make_clip(
                path,
                normalized_path,
                offset_seconds=0.0,
                duration_seconds=probe.duration_seconds,
                fps=self.settings.fps,
            )
            preprocessing_seconds = time.perf_counter() - preprocessing_started

            events = self.pd.DataFrame(
                [
                    {
                        "type": "Video",
                        "filepath": str(normalized_path),
                        "start": 0.0,
                        "duration": probe.duration_seconds,
                        "timeline": "source-video",
                        "subject": "orpheus-critic",
                    }
                ]
            )
            progress(0, total, "inferring_video")
            inference_started = time.perf_counter()
            predictions, segments = self.model.predict(events=events, verbose=False)
            inference_seconds = time.perf_counter() - inference_started
            prediction_matrix = self.np.asarray(predictions, dtype=self.np.float32)
            if prediction_matrix.ndim != 2 or not prediction_matrix.shape[0]:
                raise RuntimeError(
                    "TRIBE returned an invalid prediction matrix with shape "
                    f"{prediction_matrix.shape}"
                )
            if prediction_matrix.shape[0] != len(segments):
                raise RuntimeError(
                    "TRIBE returned mismatched predictions and segments: "
                    f"{prediction_matrix.shape[0]} != {len(segments)}"
                )

            LOGGER.info(
                (
                    "Single-pass inference produced %d timesteps for %.2fs of "
                    "video (preprocess %.2fs, inference %.2fs)"
                ),
                prediction_matrix.shape[0],
                probe.duration_seconds,
                preprocessing_seconds,
                inference_seconds,
            )

            for index, offset in enumerate(offsets):
                duration = min(
                    self.settings.clip_seconds,
                    max(probe.duration_seconds - offset, 0.1),
                )
                end = min(offset + duration, probe.duration_seconds)
                row_indices = _rows_for_window(
                    segments,
                    start_seconds=offset,
                    end_seconds=end,
                )
                if not row_indices:
                    raise RuntimeError(
                        "TRIBE returned no predictions for critic window "
                        f"{index + 1} ({offset:.3f}s-{end:.3f}s)"
                    )
                window_matrix = prediction_matrix[row_indices]
                roi_matrix = self.np.stack(
                    [
                        self.np.asarray(
                            self.summarize_by_roi(
                                prediction,
                                hemi="both_separate",
                                mesh="fsaverage5",
                            ),
                            dtype=self.np.float32,
                        )
                        for prediction in window_matrix
                    ],
                    axis=0,
                )
                group_means = {
                    name: float(self.np.mean(roi_matrix[:, indices]))
                    for name, indices in self.group_indices.items()
                }
                windows.append(
                    RawWindow(
                        index=index,
                        start_seconds=round(offset, 6),
                        end_seconds=round(end, 6),
                        timesteps=int(window_matrix.shape[0]),
                        vertex_mean=float(self.np.mean(window_matrix)),
                        vertex_std=float(self.np.std(window_matrix)),
                        group_means=group_means,
                    )
                )
                progress(index + 1, total, f"completed_window_{index + 1}")
        source = SourceInfo(
            filename=original_filename,
            sha256=source_sha256,
            bytes=source_bytes,
            duration_seconds=round(probe.duration_seconds, 6),
            width=probe.width,
            height=probe.height,
            source_fps=round(probe.fps, 6),
        )
        return RawAnalysis(source=source, windows=windows)


def _strip_hemi(roi_name: str) -> str:
    return roi_name.removesuffix("-lh").removesuffix("-rh")


def _rows_for_window(
    segments: list[Any],
    *,
    start_seconds: float,
    end_seconds: float,
) -> list[int]:
    """Return prediction rows whose TR segment starts inside a critic window."""
    epsilon = 1e-6
    return [
        index
        for index, segment in enumerate(segments)
        if float(segment.start) >= start_seconds - epsilon
        and float(segment.start) < end_seconds - epsilon
    ]

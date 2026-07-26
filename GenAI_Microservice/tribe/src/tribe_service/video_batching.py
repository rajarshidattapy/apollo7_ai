from __future__ import annotations

import logging
import math
from collections.abc import Iterator
from pathlib import Path
from typing import Any

LOGGER = logging.getLogger(__name__)

_ENABLED_BATCH_SIZE: int | None = None
_ENABLED_PRECISION: str | None = None
_CACHED_VIDEO_MODEL: Any | None = None
_CACHED_VIDEO_MODEL_KEY: tuple[Any, ...] | None = None


def enable_vjepa_batching(batch_size: int, *, precision: str) -> None:
    """Batch V-JEPA clips inside Neuralset's otherwise serial video extractor."""
    global _ENABLED_BATCH_SIZE, _ENABLED_PRECISION

    from neuralset.extractors.video import HuggingFaceVideo

    if _ENABLED_BATCH_SIZE is not None:
        if batch_size != _ENABLED_BATCH_SIZE or precision != _ENABLED_PRECISION:
            raise RuntimeError(
                "V-JEPA batching was already configured as "
                f"batch={_ENABLED_BATCH_SIZE}, precision={_ENABLED_PRECISION}"
            )
        return

    _ENABLED_BATCH_SIZE = batch_size
    _ENABLED_PRECISION = precision
    HuggingFaceVideo._get_data = _batched_get_data  # type: ignore[method-assign]
    LOGGER.info(
        "Enabled V-JEPA clip batching with batch size %d and %s precision",
        batch_size,
        precision,
    )


def _batched_get_data(self: Any, events: list[Any]) -> Iterator[Any]:
    import numpy as np
    import torch
    from neuralset import base as nsbase
    from tqdm import tqdm

    if "vjepa2" not in self.image.model_name.lower():
        raise RuntimeError(
            "The optimized video extractor currently supports V-JEPA2 only; "
            f"received {self.image.model_name}"
        )
    if _ENABLED_BATCH_SIZE is None or _ENABLED_PRECISION is None:
        raise RuntimeError("V-JEPA batching was not configured")

    for event in events:
        frequency = event.frequency if self.frequency == "native" else self.frequency
        feature_cache = _feature_cache_path(event)
        if feature_cache.is_file():
            yield nsbase.TimedArray(
                data=np.load(feature_cache, allow_pickle=False),
                frequency=frequency,
                start=nsbase._UNSET_START,
                duration=event.duration,
            )
            continue

        model = _get_video_model(self)
        video = event.read()
        try:
            timestep_duration = (
                1 / frequency if self.clip_duration is None else self.clip_duration
            )
            frame_offsets = [
                index / model.num_frames * timestep_duration
                for index in reversed(range(model.num_frames))
            ]
            expected_frames = nsbase.Frequency(frequency).to_ind(event.duration)
            times = np.linspace(0, video.duration, expected_frames + 1)[1:]
            output: np.ndarray | None = None
            next_index = 0
            active_batch_size = _ENABLED_BATCH_SIZE
            progress = tqdm(
                total=len(times),
                desc=f"Encoding video (batch={active_batch_size})",
            )
            try:
                while next_index < len(times):
                    batch_times = times[next_index : next_index + active_batch_size]
                    clips = [
                        _read_clip_frames(
                            self,
                            video=video,
                            sample_time=float(sample_time),
                            frame_offsets=frame_offsets,
                        )
                        for sample_time in batch_times
                    ]
                    data = np.stack(clips, axis=0)
                    try:
                        hidden_states = _predict_hidden_states(
                            model,
                            data,
                            precision=_ENABLED_PRECISION,
                        )
                    except torch.cuda.OutOfMemoryError:
                        if active_batch_size == 1:
                            raise
                        reduced_batch_size = max(1, math.ceil(active_batch_size / 2))
                        LOGGER.warning(
                            (
                                "V-JEPA batch size %d exhausted GPU memory; "
                                "retrying with batch size %d"
                            ),
                            active_batch_size,
                            reduced_batch_size,
                        )
                        active_batch_size = reduced_batch_size
                        torch.cuda.empty_cache()
                        continue

                    if hidden_states.shape[0] != len(batch_times):
                        raise RuntimeError(
                            "V-JEPA returned an unexpected batch dimension: "
                            f"{hidden_states.shape[0]} != {len(batch_times)}"
                        )
                    for batch_index, hidden_state in enumerate(hidden_states):
                        embedding = (
                            self.image._aggregate_tokens(hidden_state)
                            .float()
                            .cpu()
                            .numpy()
                        )
                        if (
                            not self.image.cache_all_layers
                            and self.image.cache_n_layers is None
                        ):
                            embedding = self.image._aggregate_layers(embedding)
                        if output is None:
                            output = np.zeros(
                                (len(times), *embedding.shape),
                                dtype=np.float32,
                            )
                        output[next_index + batch_index] = embedding
                    next_index += len(batch_times)
                    progress.update(len(batch_times))
            finally:
                progress.close()

            if output is None:
                raise RuntimeError("V-JEPA did not produce any video embeddings")
            feature_data = output.transpose(list(range(1, output.ndim)) + [0]).astype(
                np.float32
            )
            np.save(feature_cache, feature_data, allow_pickle=False)
            yield nsbase.TimedArray(
                data=feature_data,
                frequency=frequency,
                start=nsbase._UNSET_START,
                duration=event.duration,
            )
        finally:
            video.close()


def _read_clip_frames(
    extractor: Any,
    *,
    video: Any,
    sample_time: float,
    frame_offsets: list[float],
) -> Any:
    import numpy as np

    images = [
        _video_frame(video, max(0, sample_time - offset)) for offset in frame_offsets
    ]
    if images and extractor.max_imsize is not None:
        factor = max(images[0].size) / extractor.max_imsize
        if factor > 1:
            size = tuple(math.floor(dimension / factor) for dimension in images[0].size)
            images = [image.resize(size) for image in images]
    return np.asarray([np.asarray(image) for image in images])


def _video_frame(video: Any, timestamp: float) -> Any:
    from neuralset.extractors.video import _VideoImage

    return _VideoImage(video=video, time=timestamp).read()


def _feature_cache_path(event: Any) -> Path:
    source = Path(str(event.filepath))
    return source.with_name(f"{source.name}.orpheus-vjepa.npy")


def _get_video_model(extractor: Any) -> Any:
    global _CACHED_VIDEO_MODEL, _CACHED_VIDEO_MODEL_KEY

    from neuralset.extractors.video import _HFVideoModel

    key = (
        extractor.image.model_name,
        extractor.image.pretrained,
        extractor.layer_type,
        extractor.num_frames,
        str(extractor.image.device),
    )
    if _CACHED_VIDEO_MODEL is None:
        model = _HFVideoModel(
            model_name=extractor.image.model_name,
            pretrained=extractor.image.pretrained,
            layer_type=extractor.layer_type,
            num_frames=extractor.num_frames,
        )
        if model.model.device.type == "cpu":
            model.model.to(extractor.image.device)
        _CACHED_VIDEO_MODEL = model
        _CACHED_VIDEO_MODEL_KEY = key
        LOGGER.info("Cached the V-JEPA model in GPU memory for subsequent jobs")
    elif key != _CACHED_VIDEO_MODEL_KEY:
        raise RuntimeError(
            "The cached V-JEPA model configuration does not match this extractor"
        )
    return _CACHED_VIDEO_MODEL


def _predict_hidden_states(
    model: Any,
    data: Any,
    *,
    precision: str,
) -> Any:
    import torch

    if precision == "fp32":
        return model.predict_hidden_states(data)
    dtype = torch.bfloat16 if precision == "bf16" else torch.float16
    if dtype is torch.bfloat16 and not torch.cuda.is_bf16_supported():
        LOGGER.warning("BF16 is unavailable on this GPU; falling back to FP16")
        dtype = torch.float16
    with torch.autocast(device_type="cuda", dtype=dtype):
        return model.predict_hidden_states(data)

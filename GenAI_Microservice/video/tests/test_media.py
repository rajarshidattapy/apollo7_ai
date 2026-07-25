from __future__ import annotations

import io
import wave

import pytest

from orpheus_video.media import MediaValidationError, validate_audio


def wav_bytes(duration_seconds: float, sample_rate: int = 8000) -> bytes:
    output = io.BytesIO()
    with wave.open(output, "wb") as value:
        value.setnchannels(1)
        value.setsampwidth(2)
        value.setframerate(sample_rate)
        value.writeframes(b"\0\0" * int(duration_seconds * sample_rate))
    return output.getvalue()


def test_audio_duration_accepts_250ms_tolerance() -> None:
    suffix, mime_type, duration = validate_audio(
        wav_bytes(1.2),
        filename="scene.wav",
        max_bytes=1_000_000,
        expected_duration=1.0,
    )
    assert suffix == ".wav"
    assert mime_type == "audio/wav"
    assert duration == pytest.approx(1.2, abs=0.02)


def test_audio_duration_rejects_mismatch_and_unknown_format() -> None:
    with pytest.raises(MediaValidationError, match="250 milliseconds"):
        validate_audio(
            wav_bytes(2.0),
            filename="scene.wav",
            max_bytes=1_000_000,
            expected_duration=1.0,
        )
    with pytest.raises(MediaValidationError, match="WAV"):
        validate_audio(
            b"not-audio",
            filename="scene.ogg",
            max_bytes=1_000_000,
            expected_duration=1.0,
        )

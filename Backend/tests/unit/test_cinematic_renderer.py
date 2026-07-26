import shutil
import subprocess
from pathlib import Path
from uuid import uuid4

import pytest
from app.integrations.media_service.cinematic_render import LocalCinematicRenderer

pytestmark = pytest.mark.skipif(
    not shutil.which("ffmpeg") or not shutil.which("ffprobe"),
    reason="ffmpeg and ffprobe are required for media conformance tests.",
)


def probe(path: Path) -> str:
    return subprocess.run(
        [
            shutil.which("ffprobe") or "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=codec_name,width,height,r_frame_rate",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1",
            path.as_posix(),
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def test_renderer_creates_reference_slate_and_silent_provider_master(
    tmp_path: Path,
) -> None:
    ffmpeg = shutil.which("ffmpeg") or "ffmpeg"
    renderer = LocalCinematicRenderer(tmp_path)
    project_id = uuid4()
    still, still_metadata = renderer.render_still(
        project_id=project_id,
        entity_id="character_primary",
        color="0x171717",
    )
    source = tmp_path / "source.mp4"
    subprocess.run(
        [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=0x261210:s=640x360:r=24:d=0.5",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            source.as_posix(),
        ],
        check=True,
    )

    master, metadata = renderer.conform_provider_master(
        project_id=project_id,
        source_video=source,
        target_duration_seconds=1.25,
    )
    media = probe(master)

    assert still.read_bytes().startswith(b"\x89PNG")
    assert still_metadata["bytes"] > 100
    assert renderer.resolve_asset(renderer.storage_key(still)) == still
    assert metadata["native_audio_preserved"] is False
    assert metadata["narration_mixed"] is False
    assert "codec_name=h264" in media
    assert "codec_name=aac" in media
    assert "width=1920" in media
    assert "height=1080" in media
    assert "r_frame_rate=24/1" in media
    assert "duration=1.25" in media


def test_renderer_mixes_narration_into_provider_master(tmp_path: Path) -> None:
    ffmpeg = shutil.which("ffmpeg") or "ffmpeg"
    renderer = LocalCinematicRenderer(tmp_path)
    source = tmp_path / "source-with-audio.mp4"
    narration = tmp_path / "narration.wav"
    subprocess.run(
        [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=640x360:r=24:d=1",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=220:sample_rate=48000:duration=1",
            "-shortest",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            source.as_posix(),
        ],
        check=True,
    )
    subprocess.run(
        [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=48000:duration=1",
            narration.as_posix(),
        ],
        check=True,
    )

    master, metadata = renderer.conform_provider_master(
        project_id=uuid4(),
        source_video=source,
        target_duration_seconds=1,
        narration_audio=narration,
    )

    assert metadata["native_audio_preserved"] is True
    assert metadata["narration_mixed"] is True
    assert "codec_name=aac" in probe(master)

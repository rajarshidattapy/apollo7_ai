from orpheus_video.config import _table_from_volume


def test_delta_table_names_are_derived_from_bound_volume() -> None:
    volume = "/Volumes/orpheus_ai/video_generation/video_assets"
    assert (
        _table_from_volume(volume, "video_jobs")
        == "orpheus_ai.video_generation.video_jobs"
    )
    assert _table_from_volume(".local-video-volume", "video_jobs") == ""

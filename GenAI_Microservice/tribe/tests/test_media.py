from __future__ import annotations

from tribe_service.media import window_offsets


def test_sixty_seconds_becomes_six_sequential_windows() -> None:
    assert window_offsets(60, 10) == [0, 10, 20, 30, 40, 50]


def test_final_window_overlaps_only_to_cover_short_remainder() -> None:
    assert window_offsets(58, 10) == [0, 10, 20, 30, 40, 48]


def test_short_video_uses_one_window() -> None:
    assert window_offsets(7.5, 10) == [0]

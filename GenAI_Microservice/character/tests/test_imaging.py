from __future__ import annotations

import io

import pytest
from PIL import Image

from orpheus_character.imaging import (
    InvalidImage,
    assemble_grid,
    sanitize_upload,
)


def image_bytes(
    *,
    size: tuple[int, int] = (80, 120),
    image_format: str = "PNG",
    mode: str = "RGB",
) -> bytes:
    image = Image.new(
        mode, size, (220, 10, 20, 80) if mode == "RGBA" else (220, 10, 20)
    )
    output = io.BytesIO()
    image.save(output, format=image_format)
    return output.getvalue()


def test_sanitize_upload_converts_and_strips_metadata() -> None:
    value = sanitize_upload(image_bytes(image_format="JPEG"))
    with Image.open(io.BytesIO(value)) as image:
        assert image.format == "PNG"
        assert image.mode == "RGB"
        assert image.size == (80, 120)
        assert not image.getexif()


def test_sanitize_upload_flattens_transparency() -> None:
    value = sanitize_upload(image_bytes(mode="RGBA"))
    with Image.open(io.BytesIO(value)) as image:
        assert image.mode == "RGB"


def test_sanitize_upload_applies_exif_rotation_and_resizes() -> None:
    original = Image.new("RGB", (80, 40), "navy")
    exif = Image.Exif()
    exif[274] = 6
    encoded = io.BytesIO()
    original.save(encoded, format="JPEG", exif=exif)

    value = sanitize_upload(encoded.getvalue(), max_edge=20)
    with Image.open(io.BytesIO(value)) as image:
        assert image.size == (10, 20)
        assert not image.getexif()


def test_sanitize_upload_rejects_invalid_and_oversized_files() -> None:
    with pytest.raises(InvalidImage):
        sanitize_upload(b"not an image")
    with pytest.raises(InvalidImage):
        sanitize_upload(image_bytes(), max_bytes=10)


def test_grid_is_exact_size_and_accepts_missing_angles() -> None:
    value = assemble_grid({"front": image_bytes(), "right": None})
    with Image.open(io.BytesIO(value)) as image:
        assert image.size == (2048, 1536)
        assert image.mode == "RGB"

from __future__ import annotations

import io
import warnings
from collections.abc import Mapping
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps, UnidentifiedImageError

ALLOWED_FORMATS = {"PNG", "JPEG", "WEBP"}
BACKGROUND = (235, 235, 235)
GRID_ORDER = (
    "front",
    "front_right",
    "right",
    "back_right",
    "back",
    "back_left",
    "left",
    "front_left",
)
GRID_LABELS = {
    "front": "Front",
    "front_right": "Front Right",
    "right": "Right",
    "back_right": "Back Right",
    "back": "Back",
    "back_left": "Back Left",
    "left": "Left",
    "front_left": "Front Left",
}


class InvalidImage(ValueError):
    pass


def sanitize_upload(
    raw: bytes,
    *,
    max_bytes: int = 20 * 1024 * 1024,
    max_edge: int = 4096,
) -> bytes:
    if not raw:
        raise InvalidImage("The uploaded image is empty")
    if len(raw) > max_bytes:
        raise InvalidImage(
            f"The uploaded image exceeds the {max_bytes // (1024 * 1024)} MB limit"
        )

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as opened:
                image_format = (opened.format or "").upper()
                if image_format not in ALLOWED_FORMATS:
                    raise InvalidImage("Only PNG, JPEG, and WebP images are supported")
                opened.load()
                image = ImageOps.exif_transpose(opened)
                if max(image.size) > max_edge:
                    image.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
                image = _flatten_to_rgb(image)
    except InvalidImage:
        raise
    except (
        UnidentifiedImageError,
        OSError,
        SyntaxError,
        Image.DecompressionBombWarning,
        Image.DecompressionBombError,
    ) as exc:
        raise InvalidImage("The uploaded file is not a valid supported image") from exc

    output = io.BytesIO()
    image.save(output, format="PNG", optimize=True)
    return output.getvalue()


def _flatten_to_rgb(image: Image.Image) -> Image.Image:
    if image.mode in {"RGBA", "LA"} or "transparency" in image.info:
        rgba = image.convert("RGBA")
        canvas = Image.new("RGBA", rgba.size, BACKGROUND + (255,))
        canvas.alpha_composite(rgba)
        return canvas.convert("RGB")
    return image.convert("RGB")


def normalize_generated_bytes(
    raw: bytes, size: tuple[int, int] = (1024, 1536)
) -> bytes:
    try:
        with Image.open(io.BytesIO(raw)) as opened:
            opened.load()
            image = _flatten_to_rgb(opened)
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise InvalidImage("OpenAI returned invalid image data") from exc

    fitted = ImageOps.contain(image, size, Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", size, BACKGROUND)
    offset = ((size[0] - fitted.width) // 2, (size[1] - fitted.height) // 2)
    canvas.paste(fitted, offset)
    output = io.BytesIO()
    canvas.save(output, format="PNG", optimize=True)
    return output.getvalue()


def _font(size: int) -> ImageFont.ImageFont:
    candidates = (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    )
    for candidate in candidates:
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size=size)
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def assemble_grid(
    images: Mapping[str, bytes | None],
    destination: Path | None = None,
) -> bytes:
    grid_size = (2048, 1536)
    tile_size = (512, 768)
    label_height = 52
    grid = Image.new("RGB", grid_size, (24, 24, 24))
    font = _font(25)

    for index, angle in enumerate(GRID_ORDER):
        x = (index % 4) * tile_size[0]
        y = (index // 4) * tile_size[1]
        tile = Image.new("RGB", tile_size, BACKGROUND)
        draw = ImageDraw.Draw(tile)
        raw = images.get(angle)
        if raw:
            with Image.open(io.BytesIO(raw)) as opened:
                character = _flatten_to_rgb(opened)
                character = ImageOps.contain(
                    character,
                    (tile_size[0], tile_size[1] - label_height),
                    Image.Resampling.LANCZOS,
                )
                offset = (
                    (tile_size[0] - character.width) // 2,
                    (tile_size[1] - label_height - character.height) // 2,
                )
                tile.paste(character, offset)
        else:
            placeholder = "View unavailable"
            bounds = draw.textbbox((0, 0), placeholder, font=font)
            draw.text(
                (
                    (tile_size[0] - (bounds[2] - bounds[0])) / 2,
                    (tile_size[1] - label_height) / 2,
                ),
                placeholder,
                fill=(105, 105, 105),
                font=font,
            )

        draw.rectangle(
            (0, tile_size[1] - label_height, tile_size[0], tile_size[1]),
            fill=(22, 22, 22),
        )
        label = GRID_LABELS[angle]
        label_bounds = draw.textbbox((0, 0), label, font=font)
        draw.text(
            (
                (tile_size[0] - (label_bounds[2] - label_bounds[0])) / 2,
                tile_size[1] - label_height + 10,
            ),
            label,
            fill=(255, 255, 255),
            font=font,
        )
        grid.paste(tile, (x, y))

    output = io.BytesIO()
    grid.save(output, format="PNG", optimize=True)
    value = output.getvalue()
    if destination is not None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(value)
    return value

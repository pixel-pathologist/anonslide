import math
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

from pictex import Canvas, Column, Row, SolidColor, Text
from PIL import Image, ImageFont

BACKGROUND = "#181825"
TEXT = "#cdd6f4"
TITLE = "#89b4fa"
BORDER = "#b4befe"

_DEFAULT_FONT_FILENAME = "JetBrainsMonoNLNerdFontPropo-Regular.ttf"
_COLOR_FIELDS = ("background_color", "text_color", "key_color", "border_color")


@contextmanager
def _font_file(font_path: str | Path | None) -> Iterator[Path]:
    """Yield a filesystem path, extracting a packaged font when necessary."""
    if font_path is not None:
        yield Path(font_path).expanduser()
        return

    font_resource = resources.files("anonslide.labels").joinpath(
        "fonts", _DEFAULT_FONT_FILENAME
    )
    with resources.as_file(font_resource) as packaged_font:
        yield packaged_font


def _validate_font(font_path: str | Path | None) -> None:
    if font_path is not None and not isinstance(font_path, str | Path):
        raise TypeError("font_path must be a string, Path, or None")

    try:
        with _font_file(font_path) as path:
            if not path.is_file():
                raise ValueError(f"font_path is not a readable file: {path}")
            with path.open("rb"):
                pass
            ImageFont.truetype(str(path), size=12)
    except ValueError:
        raise
    except OSError as exc:
        raise ValueError("font_path must point to a readable, valid font file") from exc


def _validate_color(name: str, color: str) -> None:
    if not isinstance(color, str):
        raise TypeError(f"{name} must be a string, got {type(color).__name__}")
    try:
        SolidColor.from_str(color)
    except ValueError as exc:
        raise ValueError(f"{name} is not a valid color: {color!r}") from exc


@dataclass(frozen=True, slots=True)
class LabelStyle:
    """Immutable visual configuration for information labels.

    A ``font_path`` of ``None`` uses the font packaged with Anonslide. Colors
    accept the same CSS named colors and hexadecimal values as PicTex.
    """

    font_path: str | Path | None = None
    font_size: int | float = 70
    background_color: str = BACKGROUND
    text_color: str = TEXT
    key_color: str = TITLE
    border_color: str = BORDER

    def __post_init__(self) -> None:
        if isinstance(self.font_size, bool) or not isinstance(
            self.font_size, int | float
        ):
            raise TypeError("font_size must be an int or float")
        if not math.isfinite(self.font_size) or self.font_size <= 0:
            raise ValueError("font_size must be a positive, finite number")

        _validate_font(self.font_path)
        for name in _COLOR_FIELDS:
            _validate_color(name, getattr(self, name))


def _validate_dimensions(width: int, height: int) -> None:
    for name, value in (("width", width), ("height", height)):
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{name} must be an integer, got {type(value).__name__}")
        if value <= 0:
            raise ValueError(f"{name} must be a positive integer")


def _fits_label(
    font_size: int,
    width: int,
    height: int,
    info: dict[str, str],
    font_path: Path,
) -> bool:
    """Check row widths and text heights using the actual selected font."""
    font = ImageFont.truetype(str(font_path), size=font_size)
    available_width = width * 0.8 * 0.95
    required_text_height = 0
    for key, value in info.items():
        key_text = f"{key}:"
        if font.getlength(key_text) + font.getlength(value) > available_width:
            return False
        key_box = font.getbbox(key_text)
        value_box = font.getbbox(value)
        row_height = max(key_box[3] - key_box[1], value_box[3] - value_box[1])
        required_text_height += row_height
    return required_text_height <= max(1, height - 100)


def _fit_font_size(
    width: int,
    height: int,
    info: dict[str, str],
    font_path: Path,
    maximum: float,
) -> int | float:
    """Return the largest readable size that fits, never silently clipping."""
    if not info:
        return maximum
    if maximum < 8:
        if _fits_label(max(1, round(maximum)), width, height, info, font_path):
            return maximum
    else:
        best: int | None = None
        low, high = 8, int(maximum)
        while low <= high:
            candidate = (low + high) // 2
            if _fits_label(candidate, width, height, info, font_path):
                best = candidate
                low = candidate + 1
            else:
                high = candidate - 1
        if best is not None:
            return best
    raise ValueError(
        "Label text cannot fit the requested dimensions, even at a font size of 8"
    )


def make_image_with_info(
    width: int,
    height: int,
    info: dict[str, str],
    *,
    style: LabelStyle | None = None,
) -> Image.Image:
    """Render ``info`` in insertion order, reducing font size to prevent clipping."""
    _validate_dimensions(width, height)
    if not isinstance(info, dict) or not all(
        isinstance(key, str) and isinstance(value, str) for key, value in info.items()
    ):
        raise TypeError("info must be a dictionary of string keys and values")
    if any(
        "\n" in item or "\r" in item
        for key, value in info.items()
        for item in (key, value)
    ):
        raise ValueError("Label keys and values must be single-line strings")
    if style is None:
        style = LabelStyle()
    elif not isinstance(style, LabelStyle):
        raise TypeError("style must be a LabelStyle or None")

    with _font_file(style.font_path) as font_path:
        font_size = _fit_font_size(
            width, height, info, font_path, maximum=style.font_size
        )
        info_rows = []
        for key, value in info.items():
            line = (
                Row(
                    Text(f"{key}:").font_size(font_size).color(style.key_color),
                    Text(f"{value}")
                    .font_size(font_size)
                    .color(style.text_color)
                    .align_self("start"),
                )
                .size(width=width * 0.8)
                .align_self("center")
                .justify_content("space-between")
            )
            info_rows.append(line)

        label = (
            Column(*info_rows)
            .background_color(style.background_color)
            .justify_content("space-evenly")
            .padding(40)
            .size(width=width, height=height)
            .border(10, style.border_color)
            .border_radius("2%")
            .overflow("hidden")
        )
        return Canvas().font_family(font_path).render(label).to_pillow()

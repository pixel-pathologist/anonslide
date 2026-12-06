"""Prepare uncompressed replacement strips for SVS associated images.

This module only validates TIFF pages and creates in-memory replacement data.
It never writes to a slide.  A writer can append :attr:`PreparedAssociatedImage.strips`,
repoint the TIFF strip entries, and later zero the preserved original extents.
"""

from dataclasses import dataclass
from operator import index
from typing import Any

import tifffile
from PIL import Image

from anonslide.exceptions import SlideProcessingError

_COMPRESSION_NONE = int(tifffile.COMPRESSION.NONE)
_PHOTOMETRIC_RGB = int(tifffile.PHOTOMETRIC.RGB)
_PHOTOMETRIC_YCBCR = int(tifffile.PHOTOMETRIC.YCBCR)
_PLANARCONFIG_CONTIG = int(tifffile.PLANARCONFIG.CONTIG)
_SAMPLEFORMAT_UINT = int(tifffile.SAMPLEFORMAT.UINT)
_SAMPLES_PER_PIXEL = 3
_BITS_PER_SAMPLE = 8


@dataclass(frozen=True, slots=True)
class PreparedAssociatedImage:
    """Validated uncompressed RGB strips and their TIFF rewriting metadata.

    ``original_dataoffsets`` and ``original_databytecounts`` describe the old
    encoded extents, not the replacement strips.  They are retained solely so
    a transactional writer can zero those extents after verifying the rewrite.

    ``predictor`` is ``1`` when the source page had a Predictor tag and ``None``
    when that tag was absent, allowing a writer to avoid adding a new tag.
    ``new_subfile_type`` likewise distinguishes an absent tag from a present
    tag whose value is zero.
    """

    width: int
    height: int
    rows_per_strip: int
    new_subfile_type: int | None
    original_dataoffsets: tuple[int, ...]
    original_databytecounts: tuple[int, ...]
    strips: tuple[bytes, ...]
    new_databytecounts: tuple[int, ...]
    compression: int = _COMPRESSION_NONE
    photometric: int = _PHOTOMETRIC_RGB
    predictor: int | None = None

    def __post_init__(self) -> None:
        """Check geometry, strip extents, and the uncompressed output plan."""
        for name in ("width", "height", "rows_per_strip"):
            _require_positive_integer(getattr(self, name), f"prepared {name}")

        if self.new_subfile_type is not None:
            _require_nonnegative_integer(
                self.new_subfile_type, "prepared new_subfile_type"
            )

        if self.compression != _COMPRESSION_NONE:
            raise SlideProcessingError(
                "Prepared associated images must use Compression=1"
            )
        if self.photometric != _PHOTOMETRIC_RGB:
            raise SlideProcessingError(
                "Prepared associated images must use PhotometricInterpretation=RGB"
            )
        if self.predictor not in (None, 1):
            raise SlideProcessingError(
                "Prepared associated-image Predictor must be 1 or absent"
            )

        expected_strip_count = (
            self.height + self.rows_per_strip - 1
        ) // self.rows_per_strip
        if len(self.strips) != expected_strip_count:
            raise SlideProcessingError(
                "Prepared associated-image strip count does not match its geometry: "
                f"expected {expected_strip_count}, got {len(self.strips)}"
            )
        if len(self.new_databytecounts) != expected_strip_count:
            raise SlideProcessingError(
                "Prepared associated-image bytecounts do not match its strip count"
            )
        if not (
            len(self.original_dataoffsets)
            == len(self.original_databytecounts)
            == expected_strip_count
        ):
            raise SlideProcessingError(
                "Original associated-image offsets and bytecounts must match the "
                f"expected strip count ({expected_strip_count})"
            )

        for offset in self.original_dataoffsets:
            _require_nonnegative_integer(offset, "original data offset")
        for bytecount in self.original_databytecounts:
            _require_positive_integer(bytecount, "original data bytecount")

        row_bytes = self.width * _SAMPLES_PER_PIXEL
        for strip_index, (strip, bytecount) in enumerate(
            zip(self.strips, self.new_databytecounts, strict=True)
        ):
            if not isinstance(strip, bytes):
                raise SlideProcessingError(
                    "Prepared associated-image strips must be bytes"
                )
            rows = min(
                self.rows_per_strip,
                self.height - strip_index * self.rows_per_strip,
            )
            expected_bytecount = rows * row_bytes
            if len(strip) != expected_bytecount:
                raise SlideProcessingError(
                    f"Prepared strip {strip_index} has {len(strip)} bytes; "
                    f"expected {expected_bytecount}"
                )
            if (
                not isinstance(bytecount, int)
                or isinstance(bytecount, bool)
                or bytecount != len(strip)
            ):
                raise SlideProcessingError(
                    f"Prepared strip {strip_index} bytecount does not match its data"
                )

    @property
    def output_tags(self) -> dict[str, int]:
        """Return changed TIFF tag values using tifffile's exact tag names.

        StripOffsets are assigned by the writer.  StripByteCounts come from
        ``new_databytecounts``; RowsPerStrip and NewSubfileType have dedicated
        fields because the latter may represent an absent tag.
        """
        tags = {
            "Compression": self.compression,
            "PhotometricInterpretation": self.photometric,
        }
        if self.predictor is not None:
            tags["Predictor"] = self.predictor
        return tags


def prepare_uncompressed_image(
    page: tifffile.TiffPage, image: Image.Image
) -> PreparedAssociatedImage:
    """Return raw uncompressed RGB strips for a label or macro replacement.

    The source page must be stripped, contiguous/single-plane, three-sample,
    unsigned 8-bit RGB or YCbCr.  Its encoded data is not decoded or modified.
    The replacement must have exactly the page dimensions; its pixels are
    converted to RGB if necessary and split using the original RowsPerStrip.

    The output plan is Compression=1 and PhotometricInterpretation=RGB.
    Predictor is reset
    to 1 only when the source page contains that tag.

    Raises:
        SlideProcessingError: If the page layout, replacement, or strip metadata
            is unsupported or inconsistent.
    """
    width, height = _page_dimensions(page)

    if page.is_tiled:
        raise SlideProcessingError(
            "Associated image must use a stripped TIFF layout; tiles are not supported"
        )
    if 273 not in page.tags or 279 not in page.tags:
        raise SlideProcessingError(
            "Associated image must contain StripOffsets and StripByteCounts"
        )

    photometric = int(page.photometric)
    if photometric not in {_PHOTOMETRIC_RGB, _PHOTOMETRIC_YCBCR}:
        raise SlideProcessingError(
            "Unsupported associated-image PhotometricInterpretation: "
            f"{photometric}; expected RGB or YCbCr"
        )

    planar_configuration = int(page.planarconfig)
    if planar_configuration != _PLANARCONFIG_CONTIG:
        raise SlideProcessingError(
            "Unsupported associated-image PlanarConfiguration: "
            f"{planar_configuration}; expected contiguous single-plane data"
        )

    samples_per_pixel = int(page.samplesperpixel)
    if samples_per_pixel != _SAMPLES_PER_PIXEL:
        raise SlideProcessingError(
            "Unsupported associated-image SamplesPerPixel: "
            f"{samples_per_pixel}; expected 3"
        )

    bits_per_sample = _sample_values(
        page.tags[258].value if 258 in page.tags else page.bitspersample,
        samples_per_pixel,
        "BitsPerSample",
    )
    if bits_per_sample != (_BITS_PER_SAMPLE,) * _SAMPLES_PER_PIXEL:
        raise SlideProcessingError(
            "Unsupported associated-image BitsPerSample: "
            f"{bits_per_sample}; expected 8 bits for each of 3 samples"
        )

    sample_format = _sample_values(
        page.tags[339].value if 339 in page.tags else _SAMPLEFORMAT_UINT,
        samples_per_pixel,
        "SampleFormat",
    )
    if sample_format != (_SAMPLEFORMAT_UINT,) * _SAMPLES_PER_PIXEL:
        raise SlideProcessingError(
            "Unsupported associated-image SampleFormat: "
            f"{sample_format}; expected unsigned integer samples"
        )

    if not isinstance(image, Image.Image):
        raise SlideProcessingError("Replacement must be a PIL Image")
    if image.size != (width, height):
        raise SlideProcessingError(
            "Replacement image dimensions do not match the associated-image page: "
            f"expected {(width, height)}, got {image.size}"
        )

    rows_per_strip = _require_positive_integer(
        page.rowsperstrip, "associated-image RowsPerStrip"
    )
    original_dataoffsets = _integer_tuple(page.dataoffsets, "StripOffsets")
    original_databytecounts = _integer_tuple(page.databytecounts, "StripByteCounts")
    new_subfile_type = int(page.tags[254].value) if 254 in page.tags else None
    predictor = 1 if 317 in page.tags else None

    try:
        rgb_image = image.convert("RGB")
        try:
            raw_rgb = rgb_image.tobytes()
        finally:
            rgb_image.close()
    except (Image.DecompressionBombError, OSError, SyntaxError, ValueError) as error:
        raise SlideProcessingError(
            "Could not convert the replacement associated image to RGB"
        ) from error

    row_bytes = width * _SAMPLES_PER_PIXEL
    strips = tuple(
        raw_rgb[first_row * row_bytes : last_row * row_bytes]
        for first_row in range(0, height, rows_per_strip)
        for last_row in (min(first_row + rows_per_strip, height),)
    )

    return PreparedAssociatedImage(
        width=width,
        height=height,
        rows_per_strip=rows_per_strip,
        new_subfile_type=new_subfile_type,
        original_dataoffsets=original_dataoffsets,
        original_databytecounts=original_databytecounts,
        strips=strips,
        new_databytecounts=tuple(len(strip) for strip in strips),
        predictor=predictor,
    )


def make_blank_macro(page: tifffile.TiffPage) -> PreparedAssociatedImage:
    """Prepare a white RGB macro replacement at the page's original dimensions."""
    width, height = _page_dimensions(page)
    blank = Image.new("RGB", (width, height), "white")
    try:
        return prepare_uncompressed_image(page, blank)
    finally:
        blank.close()


def _page_dimensions(page: tifffile.TiffPage) -> tuple[int, int]:
    """Return validated page geometry without reading its encoded pixels."""
    try:
        width = page.imagewidth
        height = page.imagelength
    except (AttributeError, TypeError, ValueError) as error:
        raise SlideProcessingError(
            "Associated-image page has no valid TIFF dimensions"
        ) from error
    return (
        _require_positive_integer(width, "associated-image ImageWidth"),
        _require_positive_integer(height, "associated-image ImageLength"),
    )


def _sample_values(value: Any, count: int, name: str) -> tuple[int, ...]:
    """Normalize scalar TIFF sample metadata to one value per sample."""
    values = _integer_tuple(value, name)
    if len(values) == 1 and count > 1:
        values *= count
    return values


def _integer_tuple(value: Any, name: str) -> tuple[int, ...]:
    """Convert a TIFF scalar or sequence to integers with a consistent error."""
    values = value if isinstance(value, (tuple, list)) else (value,)
    try:
        return tuple(_require_nonnegative_integer(item, name) for item in values)
    except SlideProcessingError as error:
        raise SlideProcessingError(
            f"Associated-image {name} metadata is invalid: {value!r}"
        ) from error


def _require_positive_integer(value: Any, name: str) -> int:
    """Return a positive integer or raise the public processing exception."""
    result = _require_nonnegative_integer(value, name)
    if result == 0:
        raise SlideProcessingError(f"{name} must be a positive integer")
    return result


def _require_nonnegative_integer(value: Any, name: str) -> int:
    """Return a nonnegative integer, excluding booleans and lossy conversions."""
    if isinstance(value, bool):
        raise SlideProcessingError(f"{name} must be a nonnegative integer")
    try:
        result = int(index(value))
    except (TypeError, ValueError, OverflowError) as error:
        raise SlideProcessingError(f"{name} must be a nonnegative integer") from error
    if result < 0:
        raise SlideProcessingError(f"{name} must be a nonnegative integer")
    return result


__all__ = [
    "PreparedAssociatedImage",
    "make_blank_macro",
    "prepare_uncompressed_image",
]

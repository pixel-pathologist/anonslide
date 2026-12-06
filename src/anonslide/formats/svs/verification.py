"""Post-write verification helpers for SVS pseudonymization."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING

import tifffile
from openslide import OpenSlide

from anonslide.exceptions import SlideProcessingError

if TYPE_CHECKING:
    from .tiff_writer import SvsWriteResult


def file_contains_any(
    path: Path, needles: Iterable[bytes], chunk_size: int = 1024 * 1024
) -> bool:
    """Search a file incrementally, including matches crossing chunk boundaries."""
    candidates = tuple(needle for needle in needles if needle)
    if not candidates:
        return False
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")

    overlap_size = max(map(len, candidates)) - 1
    overlap = b""
    with path.open("rb") as file:
        while chunk := file.read(chunk_size):
            data = overlap + chunk
            if any(needle in data for needle in candidates):
                return True
            overlap = data[-overlap_size:] if overlap_size else b""
    return False


def verify_svs_write(path: Path, result: SvsWriteResult) -> None:
    """Verify metadata, tags, dimensions, and replacement associated images."""
    with tifffile.TiffFile(path) as tif:
        for index, expected in result.sanitized_descriptions.items():
            if tif.pages[index].tags["ImageDescription"].value != expected:
                raise SlideProcessingError("Could not verify SVS metadata replacement")
        for page_index, prepared in (
            (result.structure.label_page_index, result.label),
            (result.structure.macro_page_index, result.macro),
        ):
            page = tif.pages[page_index]
            for name, expected in prepared.output_tags.items():
                if page.tags[name].value != expected:
                    raise SlideProcessingError(
                        "Could not verify SVS associated-image output tags"
                    )
            counts = page.tags["StripByteCounts"].value
            counts = (counts,) if isinstance(counts, int) else tuple(counts)
            offsets = page.tags["StripOffsets"].value
            offsets = (offsets,) if isinstance(offsets, int) else tuple(offsets)
            if counts != prepared.new_databytecounts:
                raise SlideProcessingError(
                    "SVS replacement strip sizes are inconsistent"
                )
            if offsets != result.new_dataoffsets[page_index]:
                raise SlideProcessingError(
                    "SVS replacement strip offsets are inconsistent"
                )

    try:
        with OpenSlide(path) as slide:
            if slide.dimensions != result.original_dimensions:
                raise SlideProcessingError("SVS diagnostic dimensions changed")
            if slide.level_count != result.original_level_count:
                raise SlideProcessingError("SVS pyramid level count changed")
            for key, expected in (
                ("openslide.mpp-x", result.original_mpp_x),
                ("openslide.mpp-y", result.original_mpp_y),
            ):
                if slide.properties.get(key) != expected:
                    raise SlideProcessingError("SVS calibration metadata changed")

            label = slide.associated_images["label"].convert("RGB")
            if label.tobytes() != b"".join(result.label.strips):
                raise SlideProcessingError("SVS replacement label pixels do not match")
            macro = slide.associated_images["macro"].convert("RGB")
            if any(channel != (255, 255) for channel in macro.getextrema()):
                raise SlideProcessingError("SVS macro was not blanked successfully")
    except (OSError, ValueError, KeyError) as error:
        raise SlideProcessingError("Could not reopen the processed SVS file") from error


def assert_original_identifiers_absent(
    path: Path, original_filename: str, original_user: str, new_slide_name: str
) -> None:
    """Fail if replaced identifying plaintext remains anywhere in the SVS."""
    needles = []
    if original_filename != new_slide_name:
        needles.append(original_filename.encode("ascii"))
    if original_user:
        needles.append(original_user.encode("ascii"))
    if file_contains_any(path, needles):
        raise SlideProcessingError(
            "Original identifying plaintext remains in the processed SVS file"
        )

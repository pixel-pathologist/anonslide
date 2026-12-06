"""Structural inspection for supported classic Aperio SVS files."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import tifffile

from anonslide.exceptions import SlideProcessingError

from .metadata import aperio_field


class SvsStructureError(SlideProcessingError):
    """Raised when an SVS layout cannot be mutated safely."""


@dataclass(frozen=True, slots=True)
class SvsStructure:
    """Locations and identifiers needed to prepare an SVS mutation."""

    file_size: int
    label_page_index: int
    macro_page_index: int
    descriptions: dict[int, str]
    original_filename: str
    original_user: str


def _check_extent(offset: int, bytecount: int, file_size: int, context: str) -> None:
    if offset < 0 or bytecount <= 0 or offset > file_size - bytecount:
        raise SvsStructureError(f"Invalid or truncated SVS {context}")


def _check_page_extents(page: tifffile.TiffPage, file_size: int) -> None:
    for tag in page.tags.values():
        _check_extent(tag.offset, 12, file_size, "IFD entry")
        _check_extent(tag.valueoffset, tag.valuebytecount, file_size, "tag value")

    offsets = tuple(page.dataoffsets)
    counts = tuple(page.databytecounts)
    if len(offsets) != len(counts):
        raise SvsStructureError("SVS strip/tile offset and bytecount lengths differ")
    for offset, count in zip(offsets, counts, strict=True):
        _check_extent(offset, count, file_size, "image data extent")


def _overlaps(first: tuple[int, int], second: tuple[int, int]) -> bool:
    first_start, first_count = first
    second_start, second_count = second
    return (
        first_start < second_start + second_count
        and second_start < first_start + first_count
    )


def inspect_svs(path: Path) -> SvsStructure:
    """Validate the supported SVS layout and return its identifying locations."""
    file_size = path.stat().st_size
    try:
        with tifffile.TiffFile(path) as tif:
            if tif.is_bigtiff or not tif.is_svs:
                raise SvsStructureError("Only classic Aperio SVS files are supported")
            if len(tif.pages) < 6:
                raise SvsStructureError("SVS has too few IFDs for its required images")
            for page in tif.pages:
                _check_page_extents(page, file_size)

            labels = [page.index for page in tif.pages if int(page.subfiletype) == 1]
            macros = [page.index for page in tif.pages if int(page.subfiletype) == 9]
            if len(labels) != 1 or len(macros) != 1:
                raise SvsStructureError(
                    "SVS must contain exactly one label and one macro IFD"
                )
            label_index, macro_index = labels[0], macros[0]
            if label_index < 3 or macro_index != label_index + 1:
                raise SvsStructureError("Unsupported SVS associated-image ordering")
            if macro_index != len(tif.pages) - 1:
                raise SvsStructureError("Unsupported images follow the SVS macro IFD")
            if any(int(page.subfiletype) != 0 for page in tif.pages[1:label_index]):
                raise SvsStructureError(
                    "Unsupported associated image before the SVS label IFD"
                )

            descriptions: dict[int, str] = {}
            for index in (0, 1):
                description = tif.pages[index].tags.get("ImageDescription")
                if description is None or not isinstance(description.value, str):
                    raise SvsStructureError(
                        "SVS base and thumbnail IFDs require ASCII descriptions"
                    )
                descriptions[index] = description.value

            for page in tif.pages[2:]:
                description = page.tags.get("ImageDescription")
                if description is not None and any(
                    marker in description.value for marker in ("Filename =", "User =")
                ):
                    raise SvsStructureError(
                        "Additional identifying SVS descriptions are not supported"
                    )

            diagnostic_extents = [
                (offset, count)
                for page in tif.pages[:label_index]
                for offset, count in zip(
                    page.dataoffsets, page.databytecounts, strict=True
                )
            ]
            associated_extents = [
                (offset, count)
                for page in (tif.pages[label_index], tif.pages[macro_index])
                for offset, count in zip(
                    page.dataoffsets, page.databytecounts, strict=True
                )
            ]
            if any(
                _overlaps(diagnostic, associated)
                for diagnostic in diagnostic_extents
                for associated in associated_extents
            ):
                raise SvsStructureError(
                    "SVS diagnostic and associated-image payloads overlap"
                )

            return SvsStructure(
                file_size=file_size,
                label_page_index=label_index,
                macro_page_index=macro_index,
                descriptions=descriptions,
                original_filename=aperio_field(descriptions[0], "Filename"),
                original_user=aperio_field(descriptions[0], "User"),
            )
    except (tifffile.TiffFileError, OSError, ValueError) as error:
        if isinstance(error, SvsStructureError):
            raise
        raise SvsStructureError("Could not parse a supported SVS file") from error

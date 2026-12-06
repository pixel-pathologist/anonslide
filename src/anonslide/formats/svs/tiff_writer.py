"""Transactional append-and-repoint writer for classic Aperio SVS files."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import tifffile
from openslide import OpenSlide

from anonslide.exceptions import SlideProcessingError
from anonslide.labels import LabelStyle, make_image_with_info
from anonslide.naming import validate_new_slide_name

from .associated_images import (
    PreparedAssociatedImage,
    make_blank_macro,
    prepare_uncompressed_image,
)
from .metadata import sanitize_aperio_description
from .structure import SvsStructure, inspect_svs
from .transaction import SvsMutationTransaction

_CLASSIC_IFD_ENTRY_SIZE = 12
_CLASSIC_INLINE_VALUE_OFFSET = 8
_MAX_CLASSIC_TIFF_OFFSET = 0xFFFFFFFF


@dataclass(frozen=True, slots=True)
class SvsWriteResult:
    """Original and replacement extents needed for verification and erasure."""

    structure: SvsStructure
    new_slide_name: str
    sanitized_descriptions: dict[int, str]
    label: PreparedAssociatedImage
    macro: PreparedAssociatedImage
    new_dataoffsets: dict[int, tuple[int, ...]]
    original_dimensions: tuple[int, int]
    original_level_count: int
    original_mpp_x: str | None
    original_mpp_y: str | None


def _backup_tag(tag: tifffile.TiffTag, transaction: SvsMutationTransaction) -> None:
    """Capture every original byte that TiffTag.overwrite may change."""
    transaction.backup_range(tag.offset, _CLASSIC_IFD_ENTRY_SIZE)
    if tag.valueoffset != tag.offset + _CLASSIC_INLINE_VALUE_OFFSET:
        transaction.backup_range(tag.valueoffset, tag.valuebytecount)


def _append_image(
    page_index: int,
    prepared: PreparedAssociatedImage,
    transaction: SvsMutationTransaction,
) -> tuple[int, tuple[int, ...]]:
    """Append one complete RGB image and return its page and strip offsets."""
    end = transaction.append(b"")
    if end % 2:
        transaction.append(b"\x00")
    start = transaction.append(b"".join(prepared.strips))
    offsets: list[int] = []
    cursor = start
    for bytecount in prepared.new_databytecounts:
        offsets.append(cursor)
        cursor += bytecount
    return page_index, tuple(offsets)


def _check_append_limit(
    structure: SvsStructure,
    descriptions: dict[int, str],
    label: PreparedAssociatedImage,
    macro: PreparedAssociatedImage,
    path: Path,
) -> None:
    """Reject writes that could exceed classic TIFF's 32-bit offsets."""
    raw_size = sum(len(strip) for image in (label, macro) for strip in image.strips)
    with tifffile.TiffFile(path) as tif:
        metadata_growth = 0
        for index, description in descriptions.items():
            old_count = tif.pages[index].tags["ImageDescription"].count
            new_count = len(description.encode("ascii")) + 1
            metadata_growth += max(0, new_count - old_count)
    # Include word alignment and newly appended tag payloads conservatively.
    estimated_size = structure.file_size + raw_size + metadata_growth + 16
    if estimated_size > _MAX_CLASSIC_TIFF_OFFSET:
        raise SlideProcessingError(
            "SVS pseudonymization would exceed the classic TIFF 4 GiB offset limit"
        )


def write_svs_pseudonym(
    path: Path,
    new_slide_name: str,
    label_info: dict[str, str],
    label_style: LabelStyle,
    transaction: SvsMutationTransaction,
) -> SvsWriteResult:
    """Prepare, back up, append, and repoint an SVS pseudonymization."""
    validate_new_slide_name(new_slide_name)
    structure = inspect_svs(path)
    with OpenSlide(path) as slide:
        dimensions = slide.dimensions
        level_count = slide.level_count
        mpp_x = slide.properties.get("openslide.mpp-x")
        mpp_y = slide.properties.get("openslide.mpp-y")

    with tifffile.TiffFile(path) as tif:
        descriptions = {
            index: sanitize_aperio_description(description, new_slide_name)
            for index, description in structure.descriptions.items()
        }
        label_page = tif.pages[structure.label_page_index]
        label_image = make_image_with_info(
            width=label_page.imagewidth,
            height=label_page.imagelength,
            info=label_info,
            style=label_style,
        )
        try:
            label = prepare_uncompressed_image(label_page, label_image)
        finally:
            label_image.close()
        macro = make_blank_macro(tif.pages[structure.macro_page_index])
        _check_append_limit(structure, descriptions, label, macro, path)

        for index in (0, 1):
            _backup_tag(tif.pages[index].tags["ImageDescription"], transaction)
        for page_index, prepared in (
            (structure.label_page_index, label),
            (structure.macro_page_index, macro),
        ):
            page = tif.pages[page_index]
            for name in (*prepared.output_tags, "StripByteCounts", "StripOffsets"):
                _backup_tag(page.tags[name], transaction)
            for offset, bytecount in zip(
                prepared.original_dataoffsets,
                prepared.original_databytecounts,
                strict=True,
            ):
                transaction.backup_range(offset, bytecount)

    new_dataoffsets = dict(
        _append_image(page_index, prepared, transaction)
        for page_index, prepared in (
            (structure.label_page_index, label),
            (structure.macro_page_index, macro),
        )
    )

    with tifffile.TiffFile(path, mode="r+") as tif:
        for index, description in descriptions.items():
            tif.pages[index].tags["ImageDescription"].overwrite(description)
        for page_index, prepared in (
            (structure.label_page_index, label),
            (structure.macro_page_index, macro),
        ):
            page = tif.pages[page_index]
            for name, value in prepared.output_tags.items():
                page.tags[name].overwrite(value)
            page.tags["StripByteCounts"].overwrite(prepared.new_databytecounts)
            page.tags["StripOffsets"].overwrite(new_dataoffsets[page_index])
        tif.filehandle.flush()
        os.fsync(tif.filehandle.fileno())

    return SvsWriteResult(
        structure=structure,
        new_slide_name=new_slide_name,
        sanitized_descriptions=descriptions,
        label=label,
        macro=macro,
        new_dataoffsets=new_dataoffsets,
        original_dimensions=dimensions,
        original_level_count=level_count,
        original_mpp_x=mpp_x,
        original_mpp_y=mpp_y,
    )


def erase_original_associated_images(
    result: SvsWriteResult, transaction: SvsMutationTransaction
) -> None:
    """Zero original compressed label and macro extents after verification."""
    for prepared in (result.label, result.macro):
        for offset, bytecount in zip(
            prepared.original_dataoffsets,
            prepared.original_databytecounts,
            strict=True,
        ):
            transaction.zero_range(offset, bytecount)

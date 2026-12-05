"""
This is a targeted MIRAX (.mrxs) parser.

A MIRAX slide is not one file but a folder of them:

    slide.mrxs            a small stub file (the "front door")
    slide/                the slide directory
        Slidedat.ini      plain-text "table of contents"
        Index.dat         a binary "map" pointing into the data files
        Data0000.dat      the pyramid tiles, the label, the macro image,
        Data0001.dat      the thumbnail, etc., all stored as raw blobs
        ...

Think of Slidedat.ini as the cover page of a filing cabinet and Index.dat
as the card index inside it.  Each card (a "nonhier record") says:
"the label image lives in drawer Data0024.dat, starting at byte 296,
and is 173630 bytes long".

This module reads only what it needs to resolve those cards, so locating
the label takes a few milliseconds instead of walking the whole map.

The parser is read-only.  Writing over the corresponding file should done elsewhere, which
uses the byte addresses recorded in AssociatedImage.
"""

import struct
from configparser import Error as ConfigError
from configparser import RawConfigParser
from pathlib import Path
from typing import Self

from anonslide.exceptions import SlideProcessingError

from .mirax_slide_model import (
    MiraxAssociatedImage,
    MiraxBarcodeRegion,
    MiraxCompositeImage,
    MiraxSlideModel,
)

# These are default level names inside the "Scan data layer" of Slidedat.ini that hold associated images
# Each associated image is mapped to its image-format key
_ASSOCIATED_LEVELS: dict[str, str] = {
    "label": "ScanDataLayer_SlideBarcode",
    "macro": "ScanDataLayer_SlideThumbnail",
    "thumbnail": "ScanDataLayer_SlidePreview",
    "composite": "ScanDataLayer_WholeSlide",
}

_FORMAT_KEYS: dict[str, str] = {
    "label": "BARCODE_IMAGE_TYPE",
    "macro": "THUMBNAIL_IMAGE_TYPE",
    "thumbnail": "PREVIEW_IMAGE_TYPE",
    "composite": "WHOLE_SLIDE_IMAGE_TYPE",
}

_COMPOSITE_BARCODE_KEYS = {
    "left": "WHOLE_SLIDE_BARCODE_POSITION_LEFT",
    "top": "WHOLE_SLIDE_BARCODE_POSITION_TOP",
    "right": "WHOLE_SLIDE_BARCODE_POSITION_RIGHT",
    "bottom": "WHOLE_SLIDE_BARCODE_POSITION_BOTTOM",
}

# MIRAX files will have a 'magic constant' written by the scanner when the record is empty.
# This is "10.0" encoded as ASCII reversed.
# Essentially means that this associated image does not exist on this slide

_EMPTY_RECORD_MAGIC = 0x302E3130
_INT32 = struct.Struct("<i")


# Exception class
class MiraxParseError(SlideProcessingError):
    """
    An exception that is raised when the MIRAX slide cannot be parsed
    """


class MiraxSlideParser:
    """
    Read-only parser targeting the associated images in a mirax slide
    Use it as a context manager to safely close the Index.dat file once done:

        with MiraxSlideParser(mirax_slide) as slide:
            info = slide.get_associated_image("label")
            blob = slide.read_image_bytes("label")

    """

    def __init__(self, slide: MiraxSlideModel) -> None:
        self._mrxs_path = slide.file_path
        self._slide_dir = slide.sub_dir_path

        self._dat = self._parse_slidedat(slide.slidedat_ini_path)
        self._datafiles = self._parse_datafile_list()
        self._level_offsets, self._formats, self._level_sections = (
            self._parse_associated_levels()
        )

        self._index_path = self._resolve_slide_file(
            self._get("HIERARCHICAL", "INDEXFILE")
        )

        # Open the Index.dat file - close when close is called on the instance
        # The handle intentionally lives for this context manager's lifetime.
        self._index = open(self._index_path, "rb")  # noqa: SIM115

        # Index.dat starts with a version string and a copy of the slide id
        # After these two is a table of record pointers
        slide_id = self._get("GENERAL", "SLIDE_ID")
        index_version = self._index.read(5)
        self._index.read(len(slide_id))
        self.index_version: str = index_version.decode("ascii", "replace")
        hier_root = self._index.tell()
        self._nonhier_root = hier_root + 4

    # -- public API ---------------------------------------------------------
    @property
    def index_path(self) -> Path:
        """Return the full path of the Index.dat file"""
        return self._index_path

    def close(self) -> None:
        """Close the Index.dat handle. Safe to call more than once"""
        if self._index is not None and not self._index.closed:
            self._index.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()

    def get_associated_image(self, kind: str) -> MiraxAssociatedImage | None:
        """
        Parse and resolve the requested associated image as an AssociatedImage
        If not, return None if the associated image does not exist

        kind must be "label", "macro", "thumbnail" or "composite".

        Composite records are returned as MiraxCompositeImage instances, which
        also contain the declared barcode rectangle and image dimensions.
        """
        if kind not in _ASSOCIATED_LEVELS:
            raise ValueError(
                f"The requested associated image type must be one of {sorted(_ASSOCIATED_LEVELS)}, "
                f"got {kind!r}"
            )

        if kind not in self._level_offsets:
            return None

        return self._read_nonhier_record(kind, self._level_offsets[kind])

    def read_image_bytes(self, kind: str) -> bytes:
        """Return the raw image bytes of the image e.g in JPEG"""
        image_info: MiraxAssociatedImage | None = self.get_associated_image(kind)
        if image_info == None:
            raise MiraxParseError(f"This slide does not have {kind!r} associated image")

        with open(image_info.dat_path, "rb") as dat_file:
            dat_file.seek(image_info.offset)
            blob = dat_file.read(image_info.length)

        if len(blob) != image_info.length:
            raise MiraxParseError(
                f"Expected {image_info.length} bytes in {image_info.dat_path.name} "
                f"at offset {image_info.offset}, but got {len(blob)} "
                ": the image/datafile may be corrupted or tampered with"
            )
        return blob

    # -- parsing helpers ----------------------------------------------------

    @staticmethod
    def _parse_slidedat(slidedat_path: Path) -> RawConfigParser:
        dat = RawConfigParser()
        try:
            # use utf-8-sig to strip the byte order mark written by the scanner
            with open(slidedat_path, encoding="utf-8-sig") as ini_file:
                dat.read_file(ini_file)
        except (OSError, ConfigError) as err:
            raise MiraxParseError(
                f"Could not read the ini file {slidedat_path}: {err}"
            ) from err
        return dat

    def _get(self, section: str, option: str) -> str:
        """
        From the Slidedat.ini file, use the RawConfigParser to get
        section -> [SECTION] and option -> OPTION = ...
        """
        try:
            return self._dat.get(section, option)
        except ConfigError as err:
            raise MiraxParseError(
                f"Slidedat.ini is missing [{section}] {option}"
            ) from err

    def _resolve_slide_file(self, filename: str) -> Path:
        """Resolve a declared file, rejecting paths outside the slide directory."""
        try:
            root = self._slide_dir.resolve(strict=True)
            candidate = (root / filename).resolve(strict=True)
            candidate.relative_to(root)
        except (OSError, ValueError) as error:
            raise MiraxParseError(
                f"MIRAX data file is missing or outside the slide directory: {filename!r}"
            ) from error
        if not candidate.is_file():
            raise MiraxParseError(f"MIRAX data path is not a file: {filename!r}")
        return candidate

    def _parse_datafile_list(self) -> list[Path]:
        """
        From the DATAFILE section, get the list of all corresponding datafiles
        Each data file is numbered starting from 0
        Return a list of file paths
        """
        file_count = self._dat.getint("DATAFILE", "FILE_COUNT")
        return [
            self._resolve_slide_file(self._get("DATAFILE", f"FILE_{i}"))
            for i in range(file_count)
        ]

    def _parse_associated_levels(
        self,
    ) -> tuple[dict[str, int], dict[str, str], dict[str, str]]:
        """Find the record index and metadata section of each associated image.

        Every level of every NONHIER layer gets one record in Index.dat,
        numbered 0, 1, 2, ... in the order they appear in Slidedat.ini.
        We walk that order and note the levels we care about.  We also pick
        up each level's declared image format.
        """

        level_offsets: dict[str, int] = {}
        formats: dict[str, str] = {}
        sections: dict[str, str] = {}

        layer_count = self._dat.getint("HIERARCHICAL", "NONHIER_COUNT")
        record_index = 0
        for layer_id in range(layer_count):
            level_count = self._dat.getint("HIERARCHICAL", f"NONHIER_{layer_id}_COUNT")
            for level_id in range(level_count):
                level_name = self._get(
                    "HIERARCHICAL", f"NONHIER_{layer_id}_VAL_{level_id}"
                )
                for image_type, image_string in _ASSOCIATED_LEVELS.items():
                    if level_name != image_string:
                        continue
                    level_section = self._get(
                        "HIERARCHICAL", f"NONHIER_{layer_id}_VAL_{level_id}_SECTION"
                    )
                    level_offsets[image_type] = record_index
                    sections[image_type] = level_section
                    formats[image_type] = self._get(
                        level_section, _FORMAT_KEYS[image_type]
                    )
                record_index += 1
        return level_offsets, formats, sections

    def _read_int32(self) -> int:
        """
        Read one little endian signed 32-bit integer from Index.dat
        """
        buf = self._index.read(4)
        if len(buf) != 4:
            raise MiraxParseError(f"Unexpected end of {self._index_path.name}")
        return _INT32.unpack(buf)[0]

    def _read_nonhier_record(
        self, kind: str, record: int
    ) -> MiraxAssociatedImage | None:
        """Follow the Index.dat pointers for one record.

        The chain looks like:

            nonhier_root -> table of record pointers
                           -> "list head" for this record
                           -> data page holding the actual values

        The values we want sit 16 bytes into the data page, in the order
        position, size, fileno.  We remember the exact byte addresses of
        the position and size fields so the patcher can rewrite them.

        The index file starts with a five-character ASCII version string, followed by the SLIDE_ID from the slidedat file. The rest of the file consists of 32-bit little-endian integers (unaligned), which can be data values or pointers to byte offsets within the index file.
        The first two integers point to offset tables for the hierarchical and nonhierarchical roots, respectively. These tables contain one record for each VAL in the HIERARCHICAL slidedat section.
        For example, the record for NONHIER_1_VAL_2 would be stored at nonhier_root + 4 * (NONHIER_0_COUNT + 2).
        Each record is a pointer to a linked list of data pages. The first two values in a data page are the number of data items in the page and a pointer to the next page. The first page always has 0 data items, and the last page has a 0 next pointer.
        """

        self._index.seek(self._nonhier_root)
        table_base = self._read_int32()

        self._index.seek(table_base + record * 4)
        list_head = self._read_int32()

        self._index.seek(list_head)
        pagesize = self._read_int32()
        if pagesize == _EMPTY_RECORD_MAGIC:
            # This slide does not have this image in it
            return None
        if pagesize != 0:
            raise MiraxParseError(
                f"Unexpected record layout for {kind!r}(pagesize = {pagesize:#x})"
            )
        page = self._read_int32()

        self._index.seek(page)
        prologue = [self._read_int32() for _ in range(4)]
        if prologue[0] != 1:
            raise MiraxParseError(
                f"Unexpected record prologue for {kind!r}: {prologue}"
            )
        position = self._read_int32()  # at page + 16
        size = self._read_int32()  # at page + 20
        fileno = self._read_int32()  # at page + 24
        if position < 0 or size < 0:
            raise MiraxParseError(
                f"Record for {kind!r} has a negative position or size"
            )
        if fileno < 0 or fileno >= len(self._datafiles):
            raise MiraxParseError(
                f"Record for {kind!r} points at data file #{fileno}, but only {len(self._datafiles)} files are declared"
            )

        info = MiraxAssociatedImage(
            kind=kind,
            dat_path=self._datafiles[fileno],
            offset=position,
            length=size,
            image_format=self._formats.get(kind, "UNKNOWN"),
            index_pos_addr=page + 16,
            index_size_addr=page + 20,
        )
        if kind == "composite":
            return self._add_composite_metadata(info)
        return info

    def _add_composite_metadata(
        self, info: MiraxAssociatedImage
    ) -> MiraxCompositeImage:
        """Read the declared dimensions and inclusive barcode rectangle."""
        section = self._level_sections[info.kind]
        try:
            declared_width = self._dat.getint(section, "WHOLE_SLIDE_IMAGE_WIDTH")
            declared_height = self._dat.getint(section, "WHOLE_SLIDE_IMAGE_HEIGHT")
            region = MiraxBarcodeRegion(
                **{
                    edge: self._dat.getint(section, key)
                    for edge, key in _COMPOSITE_BARCODE_KEYS.items()
                }
            )
            return MiraxCompositeImage(
                **info.model_dump(),
                declared_width=declared_width,
                declared_height=declared_height,
                barcode_region=region,
            )
        except (ConfigError, ValueError) as err:
            raise MiraxParseError(
                "Invalid or incomplete ScanDataLayer_WholeSlide metadata "
                f"in [{section}]"
            ) from err

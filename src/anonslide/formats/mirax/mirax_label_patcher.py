"""Replace the label (or other associated image) of a MIRAX slide.

Two strategies are provided. Use them within the manager's transaction or on
an independent slide copy:

patch_inplace
    Overwrites the original blob where it sits, padding the leftover
    space with zero bytes. The new image must not be longer than the original
    blob. JPEG and PNG decoders normally ignore trailing zero padding.

patch_append_repoint
    Writes the new blob at the very end of the data file, then rewrites
    the "position" and "size" fields of the record inside Index.dat so
    every reader (OpenSlide, QuPath, the scanner software) now looks at
    the new location. Position and size must fit MIRAX's signed 32-bit record
    fields. The old logical file region is zeroed by default. This is not a
    guarantee of secure physical erasure from storage devices or backups.

After either call, open a *fresh* MiraxSlide if you want to re-read the
metadata: the old object's Index.dat view is outdated.
"""

import os
import struct
from io import BytesIO
from typing import BinaryIO

from PIL import Image

from .mirax_parser import MiraxSlideParser
from .mirax_slide_model import MiraxAssociatedImage

_INT32 = struct.Struct("<i")
_MAX_INT32 = 0x7FFFFFFF


class MiraxLabelPatcher:
    """Writes a new image blob into a slide's data files.

    The MiraxSlideParser passed in is only used to *locate* the record; the
    patcher opens the data files itself with explicit write handles and
    closes them again, so the slide object stays a read-only tool.

    kind defaults to "label"; "macro", "thumbnail" and "composite" also work.
    """

    def __init__(self, slide: MiraxSlideParser, kind: str = "label") -> None:
        self._slide = slide
        self._kind = kind

    def validate_replacement(
        self, image_bytes: bytes, *, allow_append: bool = True
    ) -> bool:
        """Validate a candidate without writing; return whether append is needed."""
        info = self._resolve()
        self._validate(image_bytes, info)
        self._validate_record_range(info)
        if len(image_bytes) <= info.length:
            return False
        if not allow_append:
            raise ValueError(
                "The new image is larger than the existing image; append is required"
            )
        self._validate_index_range(info)
        append_offset = info.dat_path.stat().st_size
        self._check_record_values(append_offset, len(image_bytes))
        return True

    # Main strategy (1) - Overwrite in place -------------------------------

    def patch_inplace(self, image_bytes: bytes) -> None:
        """
        Overwrite the existing image blob with the provided image blob.
        The provided blob must be <= the length of the existing blob
        """
        info = self._resolve()
        self._validate(image_bytes, info)
        self._validate_record_range(info)

        if len(image_bytes) > info.length:
            raise ValueError(
                "The new image is larger than the existing image. Use the patch_append_repoint method instead"
            )

        padded_image = image_bytes + b"\x00" * (info.length - len(image_bytes))
        with open(info.dat_path, "r+b") as dat_file:
            self._write_at(dat_file, info.offset, padded_image)
        # No need to update the index.dat as the file size and blob location is the same

    def patch_append_repoint(
        self, image_bytes: bytes, wipe_original: bool = True
    ) -> None:
        """Append the blob at the end of the data file and repoint.

        Position and size must fit the signed 32-bit record fields. With
        wipe_original=True, the old logical file region is zeroed afterwards.
        """
        info = self._resolve()
        self._validate(image_bytes, info)
        self._validate_record_range(info)
        self._validate_index_range(info)

        # Check every destination value before the first mutation.  In
        # particular, a valid position and size can still overflow together.
        append_offset = info.dat_path.stat().st_size
        self._check_record_values(append_offset, len(image_bytes))

        with open(info.dat_path, "r+b") as dat_file:
            self._write_at(dat_file, append_offset, image_bytes)

        self._repoint_record(info, append_offset, len(image_bytes))

        if wipe_original:
            with open(info.dat_path, "r+b") as dat_file:
                self._write_at(dat_file, info.offset, b"\x00" * info.length)

    # -- helper functions ------------------------------------------------------

    def _resolve(self) -> MiraxAssociatedImage:
        info = self._slide.get_associated_image(self._kind)
        if info is None:
            raise ValueError(
                f"This slide has no {self._kind!r} associated image to patch"
            )

        return info

    def _repoint_record(
        self, info: MiraxAssociatedImage, position: int, size: int
    ) -> None:
        """Rewrite position/size of the record inside Index.dat.

        Index.dat is opened with its own 'r+b' handle here; MiraxSlide's
        read handle may serve cached bytes afterwards, which is why a
        fresh MiraxSlide should be used to verify the result.
        """
        self._check_record_values(position, size)
        self._validate_index_range(info)

        with open(self._slide.index_path, "r+b") as index_file:
            self._write_at(index_file, info.index_pos_addr, _INT32.pack(position))
            self._write_at(index_file, info.index_size_addr, _INT32.pack(size))

    @staticmethod
    def _validate(image_bytes: bytes, info: MiraxAssociatedImage) -> None:
        """Fully decode the candidate and check its declared image format."""
        image_format = info.image_format.upper()
        if image_format not in {"JPEG", "PNG"}:
            raise ValueError(
                f"This slide's associated image: {info.kind!r} "
                f"is stored as an unsupported image format: {info.image_format!r}"
            )

        try:
            with Image.open(BytesIO(image_bytes)) as image:
                actual_format = image.format
                image.verify()
            # verify() checks container integrity where supported.  A fresh
            # decode is also required to detect truncated pixel data.
            with Image.open(BytesIO(image_bytes)) as image:
                image.load()
        except (Image.DecompressionBombError, OSError, SyntaxError, ValueError) as err:
            raise ValueError(
                f"The new {image_format} associated image is not complete and decodable"
            ) from err

        if actual_format != image_format:
            raise ValueError(
                f"The new associated image is {actual_format}, not the declared "
                f"{image_format} format"
            )

    @staticmethod
    def _check_record_values(position: int, size: int) -> None:
        """Validate signed 32-bit record fields and their combined end offset."""
        if position < 0 or size <= 0:
            raise ValueError("Record position must be non-negative and size positive")
        if (
            position > _MAX_INT32
            or size > _MAX_INT32
            or position + size > _MAX_INT32 + 1
        ):
            raise ValueError(
                "Position/size exceeded the 32-bit record limit, including its end offset"
            )

    @staticmethod
    def _validate_record_range(info: MiraxAssociatedImage) -> None:
        """Ensure the old record is wholly inside its data file before writing."""
        file_size = info.dat_path.stat().st_size
        if (
            info.offset < 0
            or info.length <= 0
            or info.offset > file_size
            or info.length > file_size - info.offset
        ):
            raise ValueError(
                f"The existing {info.kind!r} record extends outside its data file"
            )

    def _validate_index_range(self, info: MiraxAssociatedImage) -> None:
        """Ensure both Index.dat fields exist before appending a new blob."""
        index_size = self._slide.index_path.stat().st_size
        for address in (info.index_pos_addr, info.index_size_addr):
            if address < 0 or address + _INT32.size > index_size:
                raise ValueError(
                    f"The existing {info.kind!r} record has an invalid Index.dat address"
                )

    @classmethod
    def _write_at(cls, open_file: BinaryIO, offset: int, data: bytes) -> None:
        """Seek, write all bytes, and durable-flush, rejecting short writes."""
        open_file.seek(offset)
        written = open_file.write(data)
        if written != len(data):
            raise OSError(f"Short write: expected {len(data)} bytes, wrote {written}")
        cls._flush(open_file)

    @staticmethod
    def _flush(open_file: BinaryIO) -> None:
        """
        Push the bytes physically to disk before the handler closes
        """
        open_file.flush()
        os.fsync(open_file.fileno())

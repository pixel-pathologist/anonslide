"""Replace the label (or other associated image) of a MIRAX slide.

Two strategies are provided, both safe to run on a slide copy:

patch_inplace
    Overwrites the original blob where it sits, padding the leftover
    space with zero bytes.  JPEG viewers stop reading at the EOI marker
    (0xFFD9), so the padding is invisible to every decoder.  The old
    label is physically destroyed, which is what you want for
    de-identification.  Limitation: the new image must not be longer
    than the original blob.

patch_append_repoint
    Writes the new blob at the very end of the data file, then rewrites
    the "position" and "size" fields of the record inside Index.dat so
    every reader (OpenSlide, QuPath, the scanner software) now looks at
    the new location.  There is no size limit.  Because the original
    label bytes would otherwise remain on disk (recoverable -- bad for
    anonymisation), the old region is zeroed by default
    (wipe_original=True).

After either call, open a *fresh* MiraxSlide if you want to re-read the
metadata: the old object's Index.dat view is outdated.
"""

import os
import struct

from .mirax_parser import MiraxSlideParser
from .mirax_slide_model import MiraxAssociatedImage

_JPEG_MAGIC = b"\xff\xd8"
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
_INT32 = struct.Struct("<i")


class MiraxLabelPatcher:
    """Writes a new image blob into a slide's data files.

    The MiraxSlideParser passed in is only used to *locate* the record; the
    patcher opens the data files itself with explicit write handles and
    closes them again, so the slide object stays a read-only tool.

    kind defaults to "label" but macro" or "thumbnail" also work.
    """

    def __init__(self, slide: MiraxSlideParser, kind: str = "label") -> None:
        self._slide = slide
        self._kind = kind

    # Main strategy (1) - Overwrite in place -------------------------------

    def patch_inplace(self, image_bytes: bytes) -> None:
        """
        Overwrite the existing image blob with the provided image blob.
        The provided blob must be <= the length of the existing blob
        """
        info = self._resolve()
        self._validate(image_bytes, info)

        if len(image_bytes) > info.length:
            raise ValueError(
                "The new image is larger than the existing image. Use the patch_append_repoint method instead"
            )

        padded_image = image_bytes + b"\x00" * (info.length - len(image_bytes))
        with open(info.dat_path, "r+b") as dat_file:
            dat_file.seek(info.offset)
            dat_file.write(padded_image)
            self._flush(dat_file)
        # No need to update the index.dat as the file size and blob location is the same

    def patch_append_repoint(
        self, image_bytes: bytes, wipe_original: bool = True
    ) -> None:
        """Append the blob at the end of the data file and repoint.

        Works for any size.  With wipe_original=True the old blob's
        bytes are zeroed afterwards, so no trace of the original image
        remains on disk.
        """
        info = self._resolve()
        self._validate(image_bytes, info)

        # Find the end of the file and append the image bytes to it
        append_offset = info.dat_path.stat().st_size
        with open(info.dat_path, "r+b") as dat_file:
            dat_file.seek(0, os.SEEK_END)
            dat_file.write(image_bytes)
            self._flush(dat_file)

        self._repoint_record(info, append_offset, len(image_bytes))

        if wipe_original:
            with open(info.dat_path, "r+b") as dat_file:
                dat_file.seek(info.offset)
                dat_file.write(b"\x00" * info.length)
                self._flush(dat_file)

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
        if position > 0x7FFFFFFF or size > 0x7FFFFFFF:
            # greater than 32 bit size limit
            raise ValueError("Position/size exceeded the 32-bit record limit")

        with open(self._slide.index_path, "r+b") as index_file:
            index_file.seek(info.index_pos_addr)
            index_file.write(_INT32.pack(position))
            index_file.seek(info.index_size_addr)
            index_file.write(_INT32.pack(size))
            self._flush(index_file)

    @staticmethod
    def _validate(image_bytes: bytes, info: MiraxAssociatedImage) -> None:
        """
        Check that the blob starts with the correct magic bytes of its format
        """
        image_format = info.image_format.upper()
        if image_format == "JPEG":
            ok = image_bytes.startswith(_JPEG_MAGIC)
        elif image_format == "PNG":
            ok = image_bytes.startswith(_PNG_MAGIC)
        else:
            raise ValueError(
                f"This slide's associated image: {info.kind!r} "
                f"is stored as an unsupported image format: {info.image_format!r}"
            )

        if not ok:
            raise ValueError(
                "The bytes for the stored associated image do not appear to be "
                f"valid for the {image_format} format and "
                f"start with the byte sequence: {image_bytes[:4].hex()}"
            )

    @staticmethod
    def _flush(open_file) -> None:
        """
        Push the bytes physically to disk before the handler closes
        """
        open_file.flush()
        os.fsync(open_file.fileno())

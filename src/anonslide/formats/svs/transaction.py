"""Sparse, rollback-capable mutations for one classic TIFF/SVS file."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from types import TracebackType
from typing import BinaryIO, Self

from anonslide.exceptions import SlideProcessingError

_ZERO_CHUNK_SIZE = 1024 * 1024


class SvsMutationTransaction:
    """Mutate an SVS while retaining only the original bytes needed for rollback.

    Call :meth:`backup_range` before the first mutation of each original range.
    This includes ranges changed indirectly by ``tifffile.TiffTag.overwrite``.
    Appends do not need backups: exceptional exits always truncate the file to
    :attr:`original_size`, including when another writer appended the bytes.
    """

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)
        self._file: BinaryIO | None = None
        self._original_size: int | None = None
        self._backups: list[tuple[int, bytes]] = []
        self._recovery_dir: Path | None = None

    def __enter__(self) -> Self:
        if self._file is not None:
            raise RuntimeError("The SVS transaction is already active")

        self._backups = []
        self._recovery_dir = None
        self._original_size = None
        try:
            file = self._path.open("r+b", buffering=0)
        except OSError as error:
            raise SlideProcessingError(
                f"Could not open SVS for mutation: {self._path}"
            ) from error

        try:
            self._original_size = os.fstat(file.fileno()).st_size
        except Exception:
            file.close()
            raise
        self._file = file
        return self

    @property
    def original_size(self) -> int:
        """The file size captured when the transaction was entered."""
        if self._original_size is None:
            raise RuntimeError("Original size requires an entered transaction")
        return self._original_size

    def backup_range(self, offset: int, bytecount: int) -> None:
        """Back up original bytes, ignoring duplicate and already-backed-up parts.

        Ranges must lie within the file as it was at transaction entry. Keeping
        only uncovered subranges prevents a later, overlapping backup from
        capturing bytes that have already been modified.
        """
        file = self._active_file()
        self._validate_range(offset, bytecount, self.original_size, "Backup")
        if bytecount == 0:
            return

        missing = self._uncovered_ranges(offset, bytecount)
        for missing_offset, missing_bytecount in missing:
            file.seek(missing_offset)
            original = self._read_exact(file, missing_bytecount)
            if len(original) != missing_bytecount:
                raise SlideProcessingError(
                    "Could not back up an original SVS range; the file was truncated"
                )
            self._backups.append((missing_offset, original))

        self._backups.sort(key=lambda backup: backup[0])

    def append(self, data: bytes | bytearray | memoryview) -> int:
        """Append data at the current end of the file and return its offset."""
        file = self._active_file()
        payload = self._as_bytes(data)
        offset = file.seek(0, os.SEEK_END)
        self._write_all(file, payload)
        self._flush(file)
        return offset

    def write_at(self, offset: int, data: bytes | bytearray | memoryview) -> None:
        """Overwrite an existing current-file range without extending the file."""
        file = self._active_file()
        payload = self._as_bytes(data)
        self._validate_range(offset, len(payload), self._current_size(), "Write")
        file.seek(offset)
        self._write_all(file, payload)
        self._flush(file)

    def zero_range(self, offset: int, bytecount: int) -> None:
        """Zero an existing current-file range using bounded memory.

        This changes the logical file bytes; it is not a guarantee of secure
        physical erasure from storage devices, filesystems, or backups.
        """
        file = self._active_file()
        self._validate_range(offset, bytecount, self._current_size(), "Zero")
        file.seek(offset)
        zeroes = bytes(min(bytecount, _ZERO_CHUNK_SIZE))
        remaining = bytecount
        while remaining:
            chunk_size = min(remaining, _ZERO_CHUNK_SIZE)
            self._write_all(file, zeroes[:chunk_size])
            remaining -= chunk_size
        self._flush(file)

    def __exit__(
        self,
        exception_type: type[BaseException] | None,
        exception: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool:
        if exception_type is None:
            try:
                self._close()
            except OSError as error:
                raise SlideProcessingError(
                    f"Could not close mutated SVS: {self._path}"
                ) from error
            return False

        restore_error: Exception | None = None
        try:
            self._restore()
        # Every restoration failure must still close the file and write a journal.
        except Exception as error:  # noqa: BLE001
            restore_error = error

        try:
            self._close()
        except OSError as error:
            if restore_error is None:
                restore_error = error

        if restore_error is not None:
            try:
                recovery_dir = self._write_recovery_journal()
            except Exception as journal_error:
                location = self._recovery_dir or self._path.parent
                raise SlideProcessingError(
                    "Slide processing failed and automatic restoration was "
                    "incomplete; a complete recovery journal could not be "
                    f"written at {location}"
                ) from journal_error
            raise SlideProcessingError(
                "Slide processing failed and automatic restoration was incomplete; "
                f"the recovery journal was retained at {recovery_dir}"
            ) from restore_error

        return False

    def _active_file(self) -> BinaryIO:
        if self._file is None:
            raise RuntimeError("SVS mutations require an active transaction")
        return self._file

    def _current_size(self) -> int:
        return os.fstat(self._active_file().fileno()).st_size

    @staticmethod
    def _validate_range(
        offset: int, bytecount: int, file_size: int, operation: str
    ) -> None:
        if offset < 0 or bytecount < 0:
            raise ValueError(f"{operation} offset and byte count must be nonnegative")
        if offset > file_size or bytecount > file_size - offset:
            raise ValueError(
                f"{operation} range [{offset}, {offset + bytecount}) exceeds "
                f"the allowed file size {file_size}"
            )

    def _uncovered_ranges(self, offset: int, bytecount: int) -> list[tuple[int, int]]:
        uncovered = [(offset, bytecount)]
        for backup_offset, backup_data in self._backups:
            backup_end = backup_offset + len(backup_data)
            remaining: list[tuple[int, int]] = []
            for start, count in uncovered:
                end = start + count
                if backup_end <= start or backup_offset >= end:
                    remaining.append((start, count))
                    continue
                if start < backup_offset:
                    remaining.append((start, backup_offset - start))
                if end > backup_end:
                    remaining.append((backup_end, end - backup_end))
            uncovered = remaining
            if not uncovered:
                break
        return uncovered

    @staticmethod
    def _as_bytes(data: bytes | bytearray | memoryview) -> bytes:
        if isinstance(data, bytes):
            return data
        return memoryview(data).tobytes()

    @staticmethod
    def _read_exact(file: BinaryIO, bytecount: int) -> bytes:
        chunks: list[bytes] = []
        remaining = bytecount
        while remaining:
            chunk = file.read(min(remaining, _ZERO_CHUNK_SIZE))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)

    @staticmethod
    def _write_all(file: BinaryIO, data: bytes) -> None:
        view = memoryview(data)
        written_total = 0
        while written_total < len(view):
            written = file.write(view[written_total:])
            if written is None or written <= 0:
                raise OSError(
                    f"Short write: expected {len(view)} bytes, wrote {written_total}"
                )
            written_total += written

    @staticmethod
    def _flush(file: BinaryIO) -> None:
        file.flush()
        os.fsync(file.fileno())

    def _restore(self) -> None:
        """Make a best effort to restore every range before reporting failure."""
        file = self._active_file()
        errors: list[Exception] = []

        for offset, original in reversed(self._backups):
            try:
                file.seek(offset)
                self._write_all(file, original)
            except Exception as error:  # noqa: BLE001
                errors.append(error)

        try:
            file.truncate(self.original_size)
        except Exception as error:  # noqa: BLE001
            errors.append(error)

        try:
            self._flush(file)
        except Exception as error:  # noqa: BLE001
            errors.append(error)

        if errors:
            raise OSError("Could not completely restore the original SVS") from errors[
                0
            ]

    def _close(self) -> None:
        file = self._file
        self._file = None
        if file is not None:
            file.close()

    def _write_recovery_journal(self) -> Path:
        if self._recovery_dir is None:
            self._recovery_dir = Path(
                tempfile.mkdtemp(
                    prefix=".anonslide-svs-recovery-", dir=self._path.parent
                )
            )

        ranges: list[dict[str, int | str]] = []
        for index, (offset, original) in enumerate(self._backups):
            backup_name = f"range-{index:04d}.bin"
            self._write_recovery_file(self._recovery_dir / backup_name, original)
            ranges.append(
                {
                    "offset": offset,
                    "bytecount": len(original),
                    "file": backup_name,
                }
            )

        journal = {
            "format": "anonslide-svs-sparse-backup",
            "version": 1,
            "slide": self._path.name,
            "original_size": self.original_size,
            "ranges": ranges,
        }
        journal_bytes = (json.dumps(journal, indent=2, sort_keys=True) + "\n").encode()
        self._write_recovery_file(self._recovery_dir / "journal.json", journal_bytes)
        return self._recovery_dir

    @classmethod
    def _write_recovery_file(cls, path: Path, data: bytes) -> None:
        with path.open("wb") as file:
            cls._write_all(file, data)
            cls._flush(file)

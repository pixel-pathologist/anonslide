"""Temporary file backups for the multi-file MIRAX mutation workflow."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from types import TracebackType
from typing import Self

from anonslide.exceptions import SlideProcessingError


class MiraxMutationTransaction:
    """Restore registered files if an operation exits with an exception."""

    def __init__(self, parent_dir: Path) -> None:
        self._parent_dir = parent_dir
        self._temporary_directory: tempfile.TemporaryDirectory[str] | None = None
        self._backup_dir: Path | None = None
        self._backups: list[tuple[Path, Path]] = []
        self._registered: set[Path] = set()

    def __enter__(self) -> Self:
        self._temporary_directory = tempfile.TemporaryDirectory(
            prefix=".anonslide-backup-", dir=self._parent_dir
        )
        self._backup_dir = Path(self._temporary_directory.name)
        return self

    def backup_file(self, path: Path) -> None:
        """Register a file before its first mutation, at most once."""
        path = Path(path)
        if path in self._registered:
            return
        if not path.is_file():
            raise SlideProcessingError(f"Cannot back up missing file: {path}")
        if self._backup_dir is None:
            raise RuntimeError("Backups require an active transaction")

        backup_path = self._backup_dir / f"{len(self._backups):04d}.bak"
        shutil.copy2(path, backup_path)
        self._backups.append((path, backup_path))
        self._registered.add(path)

    def __exit__(
        self,
        exception_type: type[BaseException] | None,
        exception: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool:
        if exception_type is None:
            self._cleanup()
            return False

        try:
            self._restore()
        except Exception as restore_error:
            raise SlideProcessingError(
                "Slide processing failed and automatic restoration was incomplete; "
                f"recovery files were retained at {self._backup_dir}"
            ) from restore_error
        self._cleanup()
        return False

    def _restore(self) -> None:
        for original_path, backup_path in reversed(self._backups):
            shutil.copy2(backup_path, original_path)

    def _cleanup(self) -> None:
        if self._temporary_directory is not None:
            self._temporary_directory.cleanup()

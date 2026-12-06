"""Registry and factory for format-specific slide managers."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from openslide import OpenSlide

from anonslide.exceptions import UnsupportedSlideFormatError
from anonslide.formats.mirax.manager import MiraxSlideManager
from anonslide.formats.svs.manager import SvsSlideManager

from .slide_manager import SlideManager


class SlideManagerFactory:
    """Create managers from an instance-local, injectable registry."""

    def __init__(self, managers: Iterable[type[SlideManager]] | None = None) -> None:
        self.implementations: dict[str, type[SlideManager]] = {}
        selected_managers = (
            (MiraxSlideManager, SvsSlideManager) if managers is None else managers
        )
        for manager in selected_managers:
            self.register(manager)

    def register(self, manager: type[SlideManager]) -> None:
        """Register a concrete manager and its normalized format aliases."""
        if not isinstance(manager, type) or not issubclass(manager, SlideManager):
            raise TypeError("A registered manager must implement SlideManager")
        if not getattr(manager, "slide_format", ""):
            raise ValueError("A registered manager must define slide_format")

        names = (manager.slide_format, *manager.aliases)
        for name in names:
            self.implementations[self._normalize_format(name)] = manager

    def create_manager(
        self, path: str | Path, format: str | None = None
    ) -> SlideManager:
        """Create a manager using an explicit format or automatic detection."""
        slide_path = Path(path)
        slide_format = format or self._detect_format(slide_path)
        normalized = self._normalize_format(slide_format)
        try:
            manager_class = self.implementations[normalized]
        except KeyError as error:
            supported = ", ".join(sorted(self.implementations))
            raise UnsupportedSlideFormatError(
                f"Slide format {slide_format!r} is not supported; available: {supported}"
            ) from error
        return manager_class(slide_path)

    @staticmethod
    def _normalize_format(slide_format: str) -> str:
        return slide_format.strip().lower().lstrip(".")

    def _detect_format(self, path: Path) -> str:
        if path.suffix:
            suffix = self._normalize_format(path.suffix)
            if suffix in self.implementations:
                return suffix
        try:
            detected = OpenSlide.detect_format(path)
        except OSError:
            detected = None
        if detected:
            return detected
        if path.suffix:
            return path.suffix
        raise UnsupportedSlideFormatError(f"Could not detect slide format: {path}")

"""Format manager contract used by the high-level API."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from anonslide.labels import LabelStyle
    from anonslide.models import SlideModel


class SlideManager(ABC):
    """A format-specific implementation of slide pseudonymization."""

    slide_format: str
    aliases: tuple[str, ...] = ()

    @abstractmethod
    def __init__(self, path: Path) -> None:
        """Load and validate a slide at ``path``."""

    @abstractmethod
    def anonymize(
        self,
        new_slide_name: str,
        label_info: dict[str, str],
        *,
        label_style: LabelStyle | None = None,
    ) -> SlideModel:
        """Pseudonymize the loaded slide and return its updated model."""

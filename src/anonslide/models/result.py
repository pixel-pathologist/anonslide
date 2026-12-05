"""Results returned by high-level operations."""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class AnonymizationResult:
    """The non-sensitive outcome of a completed pseudonymization."""

    slide_path: Path
    format: str
    warnings: tuple[str, ...] = ()

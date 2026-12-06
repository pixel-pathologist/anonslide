"""Shared pseudonym and destination validation."""

from __future__ import annotations

import os
import re
from pathlib import Path

from anonslide.exceptions import SlideValidationError

_NEW_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _-]{0,127}$")


def validate_new_slide_name(new_name: str) -> str:
    """Validate a portable filename stem without silently changing it."""
    if not isinstance(new_name, str):
        raise SlideValidationError("The new slide name must be a string")
    if not new_name or new_name != new_name.strip():
        raise SlideValidationError(
            "The new slide name cannot be empty or padded with whitespace"
        )
    if not _NEW_NAME_RE.fullmatch(new_name):
        raise SlideValidationError(
            "Use 1-128 ASCII letters, numbers, spaces, underscores, or hyphens; "
            "the first character must be a letter or number"
        )
    if new_name.lower().endswith((".mrxs", ".xml", ".svs")):
        raise SlideValidationError("Pass the new slide name without a file extension")
    return new_name


def path_exists(path: Path) -> bool:
    """Include broken symlinks in collision checks."""
    return os.path.lexists(path)

"""Pseudonymize whole-slide images without rescanning."""

from anonslide.api import anonymize_slide
from anonslide.exceptions import (
    AnonslideError,
    SlideCollisionError,
    SlideProcessingError,
    SlideValidationError,
    UnsupportedSlideFormatError,
)
from anonslide.labels import LabelStyle
from anonslide.models import AnonymizationResult

__all__ = [
    "AnonslideError",
    "AnonymizationResult",
    "LabelStyle",
    "SlideCollisionError",
    "SlideProcessingError",
    "SlideValidationError",
    "UnsupportedSlideFormatError",
    "anonymize_slide",
]

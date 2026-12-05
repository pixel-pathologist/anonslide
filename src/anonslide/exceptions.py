"""Public exceptions raised by anonslide."""


class AnonslideError(Exception):
    """Base class for anonslide errors."""


class UnsupportedSlideFormatError(AnonslideError, ValueError):
    """Raised when no manager supports the supplied slide."""


class SlideValidationError(AnonslideError, ValueError):
    """Raised when a slide or requested pseudonym is invalid."""


class SlideCollisionError(AnonslideError, FileExistsError):
    """Raised when anonymization would overwrite an existing path."""


class SlideProcessingError(AnonslideError, RuntimeError):
    """Raised when a slide cannot be processed safely."""

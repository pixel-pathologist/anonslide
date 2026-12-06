"""Validate and minimally edit classic Aperio ``ImageDescription`` metadata."""

from __future__ import annotations

import re

from anonslide.exceptions import SlideProcessingError

_APPROVED_KEYS = frozenset(
    {
        "AppMag",
        "StripeWidth",
        "ScanScope ID",
        "Filename",
        "Date",
        "Time",
        "Time Zone",
        "User",
        "Parmset",
        "MPP",
        "Left",
        "Top",
        "LineCameraSkew",
        "LineAreaXOffset",
        "LineAreaYOffset",
        "Focus Offset",
        "ImageID",
        "OriginalWidth",
        "Originalheight",
        "Filtered",
        "ICC Profile",
        "Exposure Scale",
        "Exposure Time",
        "Gamma",
        "Rack",
        "Slide",
    }
)
_REQUIRED_KEYS = ("Filename", "User")
_VALUE_LAYOUT_RE = re.compile(r"([ \t]*)(.*?)([ \t]*)")


class SvsMetadataError(SlideProcessingError):
    """Raised when Aperio metadata cannot be sanitized safely."""


def _parse_description(description: str) -> tuple[list[str], dict[str, int]]:
    """Return pipe-delimited segments and their approved field indexes."""
    segments = description.split("|")
    fields: dict[str, int] = {}

    for index, segment in enumerate(segments[1:], start=1):
        if not segment.strip(" \t"):
            raise SvsMetadataError("Aperio metadata contains an empty field")
        if "\r" in segment or "\n" in segment:
            raise SvsMetadataError("Aperio metadata fields must be single-line")
        if segment.count("=") != 1:
            raise SvsMetadataError(
                "Aperio metadata fields must contain exactly one equals sign"
            )

        raw_key, _, _ = segment.partition("=")
        key = raw_key.strip(" \t")
        if not key:
            raise SvsMetadataError("Aperio metadata contains a field without a key")
        if key not in _APPROVED_KEYS:
            raise SvsMetadataError("Aperio metadata contains an unsupported field")
        if key in fields:
            raise SvsMetadataError(f"Aperio metadata field is duplicated: {key}")
        fields[key] = index

    for key in _REQUIRED_KEYS:
        if key not in fields:
            raise SvsMetadataError(f"Aperio metadata field is missing: {key}")

    filename_value = segments[fields["Filename"]].partition("=")[2]
    if not filename_value.strip(" \t"):
        raise SvsMetadataError("Aperio Filename field cannot be empty")

    return segments, fields


def _replace_value(segment: str, replacement: str) -> str:
    """Replace a value while retaining its key, separator, and surrounding space."""
    raw_key, _, raw_value = segment.partition("=")
    layout = _VALUE_LAYOUT_RE.fullmatch(raw_value)
    if layout is None:  # pragma: no cover - the expression matches every string
        raise SvsMetadataError("Could not preserve Aperio field formatting")
    leading_space, _, trailing_space = layout.groups()
    return f"{raw_key}={leading_space}{replacement}{trailing_space}"


def _validate_new_slide_name(new_slide_name: str) -> None:
    if not new_slide_name.strip():
        raise SvsMetadataError("The new slide name cannot be empty")
    if any(
        ord(character) < 32 or ord(character) == 127 for character in new_slide_name
    ):
        raise SvsMetadataError("The new slide name cannot contain control characters")
    if "|" in new_slide_name or "=" in new_slide_name:
        raise SvsMetadataError("The new slide name cannot contain Aperio delimiters")


def sanitize_aperio_description(description: str, new_slide_name: str) -> str:
    """Return Aperio metadata with a pseudonymous ``Filename`` and empty ``User``.

    ``new_slide_name`` is used exactly as supplied and no file extension is added.
    The header, geometry, field order, and all non-target field values are retained.
    Unsupported, duplicate, missing, or malformed fields are rejected before an
    edited description is returned.
    """
    if not isinstance(description, str):
        raise TypeError("description must be a string")
    if not isinstance(new_slide_name, str):
        raise TypeError("new_slide_name must be a string")
    _validate_new_slide_name(new_slide_name)

    segments, fields = _parse_description(description)
    segments[fields["Filename"]] = _replace_value(
        segments[fields["Filename"]], new_slide_name
    )
    segments[fields["User"]] = _replace_value(segments[fields["User"]], "")
    return "|".join(segments)


def aperio_field(description: str, key: str) -> str:
    """Return one approved field's value after validating the whole description."""
    if not isinstance(description, str):
        raise TypeError("description must be a string")
    if not isinstance(key, str):
        raise TypeError("key must be a string")
    if key not in _APPROVED_KEYS:
        raise SvsMetadataError("Cannot read an unsupported Aperio metadata field")

    segments, fields = _parse_description(description)
    if key not in fields:
        raise SvsMetadataError(f"Aperio metadata field is missing: {key}")
    return segments[fields[key]].partition("=")[2].strip(" \t")


__all__ = ["SvsMetadataError", "aperio_field", "sanitize_aperio_description"]

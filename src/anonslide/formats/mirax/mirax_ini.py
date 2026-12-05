"""Read and update the MIRAX ``SLIDE_NAME`` without rewriting the INI file."""

from __future__ import annotations

import codecs
import configparser
import os
import re
import stat
import tempfile
from pathlib import Path

from anonslide.exceptions import SlideProcessingError, SlideValidationError

_SECTION_RE = re.compile(r"^[ \t]*\[([^]]+)\][ \t]*(?:\r\n|\n|\r)?$")
_SLIDE_NAME_RE = re.compile(
    r"^([ \t]*SLIDE_NAME[ \t]*[=:][ \t]*)[^\r\n]*(\r\n|\n|\r)?$",
    re.IGNORECASE,
)


def _read_ini(path: Path) -> tuple[str, bool]:
    raw = path.read_bytes()
    has_bom = raw.startswith(codecs.BOM_UTF8)
    try:
        return raw.decode("utf-8-sig"), has_bom
    except UnicodeDecodeError as error:
        raise SlideProcessingError(
            f"Could not decode MIRAX INI file: {path}"
        ) from error


def _parse_ini(text: str, path: Path) -> configparser.RawConfigParser:
    parser = configparser.RawConfigParser()
    parser.optionxform = str
    try:
        parser.read_string(text)
    except configparser.Error as error:
        raise SlideProcessingError(f"Could not parse MIRAX INI file: {path}") from error
    return parser


def get_current_slide_name(path: Path) -> str:
    """Return ``GENERAL.SLIDE_NAME`` without interpolating percent signs."""
    text, _ = _read_ini(path)
    parser = _parse_ini(text, path)
    try:
        return parser["GENERAL"]["SLIDE_NAME"]
    except KeyError as error:
        raise SlideProcessingError(
            f"MIRAX INI has no GENERAL.SLIDE_NAME: {path}"
        ) from error


def sanitise(name: str) -> str:
    """Return the scanner-compatible representation used for ``SLIDE_NAME``."""
    return name.strip().replace(" ", "_").upper()


def update_slide_name(path: Path, new_name: str) -> None:
    """Atomically replace only the ``SLIDE_NAME`` line, preserving other bytes."""
    new_value = sanitise(new_name)
    if not new_value:
        raise SlideValidationError("The new slide name cannot be empty")

    text, has_bom = _read_ini(path)
    _parse_ini(text, path)

    replaced = False
    section = ""
    output_lines: list[str] = []
    for line in text.splitlines(keepends=True):
        section_match = _SECTION_RE.match(line)
        if section_match:
            section = section_match.group(1)

        name_match = _SLIDE_NAME_RE.match(line)
        if section.upper() == "GENERAL" and name_match and not replaced:
            line = f"{name_match.group(1)}{new_value}{name_match.group(2) or ''}"
            replaced = True
        output_lines.append(line)

    if not replaced:
        raise SlideProcessingError(f"MIRAX INI has no GENERAL.SLIDE_NAME: {path}")

    output = "".join(output_lines).encode("utf-8")
    if has_bom:
        output = codecs.BOM_UTF8 + output

    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            temporary_file.write(output)
            temporary_file.flush()
            os.fsync(temporary_file.fileno())
        os.chmod(temporary_path, stat.S_IMODE(path.stat().st_mode))
        os.replace(temporary_path, path)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()

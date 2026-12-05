from __future__ import annotations

import codecs
from pathlib import Path

import pytest

from anonslide.exceptions import SlideProcessingError
from anonslide.formats.mirax.mirax_ini import (
    get_current_slide_name,
    sanitise,
    update_slide_name,
)


def test_update_slide_name_preserves_bom_crlf_comments_and_other_fields(
    tmp_path: Path,
) -> None:
    path = tmp_path / "Slidedat.ini"
    original = (
        codecs.BOM_UTF8
        + b"[GENERAL]\r\n"
        + b"SLIDE_NAME = Old Name\r\n"
        + b"SLIDE_ID = 12345\r\n"
        + b"BARCODE_VALUE = H&E\r\n"
        + b"COMMENT = retain 100% exactly\r\n"
        + b"\r\n[OTHER]\r\n"
        + b"SLIDE_NAME = do not change\r\n"
    )
    path.write_bytes(original)

    update_slide_name(path, "Study 004-A1")

    expected = original.replace(
        b"SLIDE_NAME = Old Name", b"SLIDE_NAME = STUDY_004-A1", 1
    )
    assert path.read_bytes() == expected
    assert get_current_slide_name(path) == "STUDY_004-A1"


def test_update_slide_name_preserves_absence_of_bom_and_final_newline(
    tmp_path: Path,
) -> None:
    path = tmp_path / "Slidedat.ini"
    path.write_bytes(b"[GENERAL]\nSLIDE_NAME=old")

    update_slide_name(path, "new name")

    assert path.read_bytes() == b"[GENERAL]\nSLIDE_NAME=NEW_NAME"


def test_percent_in_existing_value_does_not_trigger_interpolation(
    tmp_path: Path,
) -> None:
    path = tmp_path / "Slidedat.ini"
    path.write_text("[GENERAL]\nSLIDE_NAME=100%_sample\n", encoding="utf-8")

    assert get_current_slide_name(path) == "100%_sample"


def test_missing_slide_name_fails_without_rewriting(tmp_path: Path) -> None:
    path = tmp_path / "Slidedat.ini"
    original = b"[GENERAL]\nSLIDE_ID=123\n"
    path.write_bytes(original)

    with pytest.raises(SlideProcessingError):
        update_slide_name(path, "new")

    assert path.read_bytes() == original


@pytest.mark.parametrize(
    ("value", "expected"),
    [("Study 004", "STUDY_004"), ("  Case A  ", "CASE_A"), ("A-1", "A-1")],
)
def test_sanitise(value: str, expected: str) -> None:
    assert sanitise(value) == expected

from __future__ import annotations

from pathlib import Path

import pytest

from anonslide.exceptions import SlideProcessingError
from anonslide.formats.svs.verification import (
    assert_original_identifiers_absent,
    file_contains_any,
)


def test_streaming_search_finds_match_across_chunk_boundary(tmp_path: Path) -> None:
    path = tmp_path / "slide.svs"
    path.write_bytes(b"1234" + b"ident" + b"ifier" + b"tail")

    assert file_contains_any(path, [b"identifier"], chunk_size=5)


def test_streaming_search_handles_absent_and_empty_needles(tmp_path: Path) -> None:
    path = tmp_path / "slide.svs"
    path.write_bytes(b"diagnostic pixels")

    assert not file_contains_any(path, [b"", b"missing"], chunk_size=3)
    assert not file_contains_any(path, [])


def test_identifier_verification_allows_same_filename_but_not_old_user(
    tmp_path: Path,
) -> None:
    path = tmp_path / "slide.svs"
    path.write_bytes(b"new name and old-user")

    with pytest.raises(SlideProcessingError):
        assert_original_identifiers_absent(path, "new name", "old-user", "new name")


def test_identifier_verification_passes_after_replacement(tmp_path: Path) -> None:
    path = tmp_path / "slide.svs"
    path.write_bytes(b"new name and empty User field")

    assert_original_identifiers_absent(path, "old name", "old-user", "new name")

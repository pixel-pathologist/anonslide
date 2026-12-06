from __future__ import annotations

from pathlib import Path

import pytest
import tifffile

from anonslide.formats.svs.structure import (
    SvsStructureError,
    _check_extent,
    _overlaps,
    inspect_svs,
)


@pytest.mark.parametrize(
    ("offset", "count", "valid"),
    [(0, 1, True), (9, 1, True), (10, 0, False), (-1, 1, False), (9, 2, False)],
)
def test_extent_validation(offset: int, count: int, valid: bool) -> None:
    if valid:
        _check_extent(offset, count, 10, "test range")
    else:
        with pytest.raises(SvsStructureError):
            _check_extent(offset, count, 10, "test range")


def test_overlap_detection() -> None:
    assert _overlaps((0, 4), (3, 2))
    assert _overlaps((3, 2), (0, 4))
    assert not _overlaps((0, 3), (3, 2))


def test_plain_tiff_is_not_accepted_as_svs(tmp_path: Path) -> None:
    path = tmp_path / "plain.tif"
    with tifffile.TiffWriter(path) as writer:
        writer.write(data=[[0, 1], [2, 3]], metadata=None)

    with pytest.raises(SvsStructureError, match="classic Aperio SVS"):
        inspect_svs(path)


def test_non_tiff_is_rejected_cleanly(tmp_path: Path) -> None:
    path = tmp_path / "not-a-slide.svs"
    path.write_text("not a TIFF")

    with pytest.raises(SvsStructureError):
        inspect_svs(path)

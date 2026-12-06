from __future__ import annotations

from pathlib import Path

import pytest
from openslide import OpenSlide

from anonslide.exceptions import SlideCollisionError, SlideValidationError
from anonslide.formats.svs.manager import SvsSlideManager
from anonslide.managers import SlideManagerFactory


def test_svs_manager_requires_svs_suffix(tmp_path: Path) -> None:
    path = tmp_path / "slide.tif"
    path.write_bytes(b"placeholder")

    with pytest.raises(SlideValidationError, match=".svs filename"):
        SvsSlideManager(path)


def test_factory_constructs_svs_manager(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "slide.svs"
    path.write_bytes(b"placeholder")
    monkeypatch.setattr(OpenSlide, "detect_format", lambda _path: "aperio")

    manager = SlideManagerFactory().create_manager(path)

    assert isinstance(manager, SvsSlideManager)
    assert manager.slide_format == "svs"


def test_destination_collision_fails_before_tiff_inspection_or_mutation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "slide.svs"
    original = b"placeholder"
    path.write_bytes(original)
    (tmp_path / "STUDY_004.svs").write_bytes(b"existing")
    monkeypatch.setattr(OpenSlide, "detect_format", lambda _path: "aperio")
    manager = SvsSlideManager(path)

    with pytest.raises(SlideCollisionError):
        manager.anonymize("STUDY_004", {"Case": "STUDY_004"})

    assert path.read_bytes() == original

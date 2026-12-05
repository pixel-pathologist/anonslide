from __future__ import annotations

from pathlib import Path

import pytest
from openslide import OpenSlide
from pydantic import ValidationError

from anonslide.models.slide_model import SlideModel


def test_load_slide_model_from_wsi_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "slide.mrxs"
    path.write_bytes(b"test stub")
    monkeypatch.setattr(OpenSlide, "detect_format", lambda _path: "mirax")

    model = SlideModel(file_path=path, vendor="MIRAX")

    assert model.file_path == path
    assert model.vendor == "MIRAX"
    assert model.format == "mirax"
    assert model.suffix == ".mrxs"
    assert model.slide_name == "slide"
    assert model.parent_dir_path == tmp_path


def test_load_non_wsi_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "notes.txt"
    path.write_text("not a slide")
    monkeypatch.setattr(OpenSlide, "detect_format", lambda _path: None)

    with pytest.raises(
        ValidationError, match="not a slide format detected by OpenSlide"
    ):
        SlideModel(file_path=path, vendor="MIRAX")


def test_load_nonexistent_file(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="Path does not point to a file"):
        SlideModel(file_path=tmp_path / "missing.mrxs", vendor="MIRAX")

from __future__ import annotations

from pathlib import Path

import pytest
from openslide import OpenSlide

from anonslide.exceptions import SlideCollisionError, SlideValidationError
from anonslide.formats.mirax.mirax_renamer import (
    already_exists_files,
    preflight_rename,
    rename_mrxs_files,
    validate_new_slide_name,
)
from anonslide.formats.mirax.mirax_slide_model import MiraxSlideModel


def make_slide(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> MiraxSlideModel:
    monkeypatch.setattr(OpenSlide, "detect_format", lambda _path: "mirax")
    slide_path = tmp_path / "Old Slide.mrxs"
    slide_path.write_bytes(b"mrxs stub")
    data_dir = tmp_path / "Old Slide"
    data_dir.mkdir()
    (data_dir / "Index.dat").write_bytes(b"index")
    (data_dir / "Slidedat.ini").write_text(
        "[GENERAL]\nSLIDE_NAME=OLD_SLIDE\n", encoding="utf-8"
    )
    (tmp_path / "Old Slide.xml").write_text("<slidename>Old Slide</slidename>")
    return MiraxSlideModel(file_path=slide_path, vendor="MIRAX")


def test_rename_core_components_without_renaming_xml(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    slide = make_slide(tmp_path, monkeypatch)

    renamed = rename_mrxs_files(slide, "Study_004")

    assert renamed.file_path == tmp_path / "Study_004.mrxs"
    assert renamed.sub_dir_path == tmp_path / "Study_004"
    assert not (tmp_path / "Old Slide.mrxs").exists()
    assert not (tmp_path / "Old Slide").exists()
    assert (tmp_path / "Old Slide.xml").exists()
    assert not (tmp_path / "Study_004.xml").exists()


@pytest.mark.parametrize("component", ["mrxs", "directory", "xml"])
def test_every_destination_collision_is_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, component: str
) -> None:
    slide = make_slide(tmp_path, monkeypatch)
    if component == "mrxs":
        (tmp_path / "Study_004.mrxs").write_bytes(b"existing")
    elif component == "directory":
        (tmp_path / "Study_004").mkdir()
    else:
        (tmp_path / "Study_004.xml").write_text("existing")

    with pytest.raises(SlideCollisionError):
        preflight_rename(slide, "Study_004")

    assert (tmp_path / "Old Slide.mrxs").exists()
    assert (tmp_path / "Old Slide").exists()


def test_partial_collision_helper_uses_any_not_all(tmp_path: Path) -> None:
    (tmp_path / "Study_004.mrxs").write_bytes(b"existing")

    assert already_exists_files(tmp_path, "Study_004", xml_exists=True)


def test_failed_final_validation_rolls_back_renames(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    slide = make_slide(tmp_path, monkeypatch)
    monkeypatch.setattr(OpenSlide, "detect_format", lambda _path: None)

    with pytest.raises(ValueError):
        rename_mrxs_files(slide, "Study_004")

    assert (tmp_path / "Old Slide.mrxs").exists()
    assert (tmp_path / "Old Slide").is_dir()
    assert not (tmp_path / "Study_004.mrxs").exists()
    assert not (tmp_path / "Study_004").exists()


def test_same_name_is_a_valid_noop_rename(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    slide = make_slide(tmp_path, monkeypatch)

    renamed = rename_mrxs_files(slide, "Old Slide")

    assert renamed.file_path == slide.file_path
    assert renamed.sub_dir_path == slide.sub_dir_path


@pytest.mark.parametrize(
    "name",
    ["", " padded", "padded ", "../escape", "folder/name", "name.mrxs", "bad\nname"],
)
def test_invalid_new_names_are_rejected(name: str) -> None:
    with pytest.raises(SlideValidationError):
        validate_new_slide_name(name)


def test_long_new_name_is_rejected() -> None:
    with pytest.raises(SlideValidationError):
        validate_new_slide_name("a" * 129)

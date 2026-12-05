from __future__ import annotations

import hashlib
import os
import shutil
from configparser import RawConfigParser
from pathlib import Path

import pytest
from openslide import OpenSlide

from anonslide import anonymize_slide
from anonslide.formats.mirax import MiraxSlideModel, MiraxSlideParser
from anonslide.formats.mirax.mirax_ini import get_current_slide_name

_SLIDE_PATH = os.environ.get("ANONSLIDE_TEST_MRXS")
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not _SLIDE_PATH, reason="set ANONSLIDE_TEST_MRXS to run MIRAX integration tests"
    ),
]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _retained_metadata(path: Path) -> tuple[str, str | None]:
    config = RawConfigParser()
    config.optionxform = str
    with path.open(encoding="utf-8-sig") as file:
        config.read_file(file)
    barcode = next(
        (
            config[section]["BARCODE_VALUE"]
            for section in config.sections()
            if "BARCODE_VALUE" in config[section]
        ),
        None,
    )
    return config["GENERAL"]["SLIDE_ID"], barcode


def test_complete_mirax_pseudonymization_on_a_temporary_copy(
    tmp_path: Path,
) -> None:
    source = Path(_SLIDE_PATH).resolve()
    source_model = MiraxSlideModel(file_path=source, vendor="MIRAX")
    watched = {
        source,
        source_model.slidedat_ini_path,
        source_model.index_dat_path,
    }
    original_blobs = {}
    with MiraxSlideParser(source_model) as parser:
        for kind in ("label", "composite"):
            info = parser.get_associated_image(kind)
            if info is not None:
                watched.add(info.dat_path)
                original_blobs[kind] = parser.read_image_bytes(kind)
    original_hashes = {path: _sha256(path) for path in watched}
    retained_before = _retained_metadata(source_model.slidedat_ini_path)
    with OpenSlide(source) as slide:
        original_dimensions = slide.dimensions

    copied_slide = tmp_path / source.name
    shutil.copy2(source, copied_slide)
    shutil.copytree(source.with_suffix(""), copied_slide.with_suffix(""))
    if source.with_suffix(".xml").exists():
        shutil.copy2(source.with_suffix(".xml"), copied_slide.with_suffix(".xml"))

    result = anonymize_slide(
        copied_slide,
        "STUDY_004_A1",
        {"Case": "STUDY_004", "Block": "A1", "Stain": "H&E"},
    )

    assert result.slide_path == tmp_path / "STUDY_004_A1.mrxs"
    assert result.slide_path.is_file()
    assert result.slide_path.with_suffix("").is_dir()
    assert not copied_slide.with_suffix(".xml").exists()
    assert not result.slide_path.with_suffix(".xml").exists()
    assert (
        get_current_slide_name(result.slide_path.with_suffix("") / "Slidedat.ini")
        == "STUDY_004_A1"
    )

    model = MiraxSlideModel(file_path=result.slide_path, vendor="MIRAX")
    assert _retained_metadata(model.slidedat_ini_path) == retained_before
    with OpenSlide(result.slide_path) as slide:
        assert slide.dimensions == original_dimensions
        _ = slide.associated_images
    with MiraxSlideParser(model) as parser:
        for kind, original in original_blobs.items():
            assert parser.read_image_bytes(kind) != original
        if "composite" not in original_blobs:
            assert parser.get_associated_image("composite") is None
            assert result.warnings

    assert all(_sha256(path) == digest for path, digest in original_hashes.items())

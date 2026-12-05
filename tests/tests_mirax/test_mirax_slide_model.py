from __future__ import annotations

import os
from pathlib import Path

import pytest

from anonslide.formats.mirax.mirax_slide_model import MiraxSlideModel

_SLIDE_PATH = os.environ.get("ANONSLIDE_TEST_MRXS")
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not _SLIDE_PATH, reason="set ANONSLIDE_TEST_MRXS to run MIRAX integration tests"
    ),
]


def test_mirax_model_resolves_bundle_paths() -> None:
    path = Path(_SLIDE_PATH)

    model = MiraxSlideModel(file_path=path, vendor="MIRAX")

    assert model.file_path == path
    assert model.format == "mirax"
    assert model.suffix == ".mrxs"
    assert model.slide_name == path.stem
    assert model.parent_dir_path == path.parent
    assert model.sub_dir_path == path.parent / path.stem
    assert model.index_dat_path == model.sub_dir_path / "Index.dat"
    assert model.slidedat_ini_path == model.sub_dir_path / "Slidedat.ini"
    assert model.xml_exists == path.with_suffix(".xml").exists()

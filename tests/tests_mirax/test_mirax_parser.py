from __future__ import annotations

import os
from pathlib import Path

import pytest

from anonslide.formats.mirax import MiraxSlideModel, MiraxSlideParser

_SLIDE_PATH = os.environ.get("ANONSLIDE_TEST_MRXS")
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not _SLIDE_PATH, reason="set ANONSLIDE_TEST_MRXS to run MIRAX integration tests"
    ),
]


def test_declared_associated_images_can_be_read() -> None:
    model = MiraxSlideModel(file_path=Path(_SLIDE_PATH), vendor="MIRAX")

    with MiraxSlideParser(model) as slide:
        for kind in ("label", "macro", "thumbnail"):
            image = slide.get_associated_image(kind)
            if image is None:
                continue
            assert image.dat_path.is_file()
            assert image.offset >= 0
            assert image.length > 0
            blob = slide.read_image_bytes(kind)
            assert len(blob) == image.length
            if image.image_format.upper() == "JPEG":
                assert blob.startswith(b"\xff\xd8")
            elif image.image_format.upper() == "PNG":
                assert blob.startswith(b"\x89PNG\r\n\x1a\n")


def test_get_associated_image_rejects_unknown_kind() -> None:
    model = MiraxSlideModel(file_path=Path(_SLIDE_PATH), vendor="MIRAX")

    with (
        MiraxSlideParser(model) as slide,
        pytest.raises(ValueError, match="requested associated image type"),
    ):
        slide.get_associated_image("image")

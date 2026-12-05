from pathlib import Path

import pytest
from anonslide.formats.mirax import MiraxAssociatedImage, MiraxSlideModel
from anonslide.formats.mirax.mirax_parser import MiraxSlideParser

slide_path = "/home/nikhil/Projects/anonslide/WSI/1/T164-10 A1.mrxs"
non_slide_path = "/home/nikhil/Projects/anonslide/WSI/1/T164-10 A1.xml"


def setup() -> MiraxSlideModel:
    mirax_slide = MiraxSlideModel(file_path=Path(slide_path), vendor="Mirax")
    return mirax_slide


def test_get_associated_image_label():
    mirax_slide = setup()
    with MiraxSlideParser(mirax_slide) as slide:
        label: MiraxAssociatedImage | None = slide.get_associated_image("label")

    assert label.model_dump() == {
        "kind": "label",
        "dat_path": Path(
            "/home/nikhil/Projects/anonslide/WSI/1/T164-10 A1/Data0024.dat"
        ),
        "offset": 296,
        "length": 168572,
        "image_format": "JPEG",
        "index_pos_addr": 1342133,
        "index_size_addr": 1342137,
    }


def test_get_associated_image_macro():
    mirax_slide = setup()
    with MiraxSlideParser(mirax_slide) as slide:
        macro: MiraxAssociatedImage | None = slide.get_associated_image("macro")

    assert macro.model_dump() == {
        "kind": "macro",
        "dat_path": Path(
            "/home/nikhil/Projects/anonslide/WSI/1/T164-10 A1/Data0023.dat"
        ),
        "offset": 296,
        "length": 504140,
        "image_format": "JPEG",
        "index_pos_addr": 1342097,
        "index_size_addr": 1342101,
    }


def test_get_associated_image_thumbnail():
    mirax_slide = setup()
    with MiraxSlideParser(mirax_slide) as slide:
        thumbnail: MiraxAssociatedImage | None = slide.get_associated_image("thumbnail")

    assert thumbnail.model_dump() == {
        "kind": "thumbnail",
        "dat_path": Path(
            "/home/nikhil/Projects/anonslide/WSI/1/T164-10 A1/Data0025.dat"
        ),
        "offset": 296,
        "length": 62681,
        "image_format": "JPEG",
        "index_pos_addr": 1342169,
        "index_size_addr": 1342173,
    }


def test_get_associated_image_incorrect_kind():
    mirax_slide = setup()
    with MiraxSlideParser(mirax_slide) as slide:
        with pytest.raises(ValueError) as not_assoc_image_err:
            not_assoc_image = slide.get_associated_image("image")
        assert "requested associated image type must be one of" in str(
            not_assoc_image_err.value
        )

from pathlib import Path, PosixPath

import pytest
from anonslide.models.slide_model import SlideModel

slide_path = "/home/nikhil/Projects/anonslide/WSI/1/T164-10 A1.mrxs"

non_slide_path = "/home/nikhil/Projects/anonslide/WSI/1/T164-10 A1.xml"


def test_load_slide_model_from_wsi_file():
    """
    Test if the model loads and validates this as a WSI (pass OpenSlide check)
    """
    model = SlideModel(file_path=Path(slide_path), vendor="MIRAX")

    assert model.model_dump() == {
        "file_path": PosixPath(slide_path),
        "vendor": "MIRAX",
        "format": "mirax",
        "suffix": ".mrxs",
        "slide_name": "T164-10 A1",
        "parent_dir_path": Path(slide_path).parent,
    }


def test_load_non_wsi_file():
    """Expect test to fail as this is not a WSI image"""
    with pytest.raises(ValueError) as valerr:
        model = SlideModel(file_path=Path(non_slide_path), vendor="MIRAX")
    assert "not a slide format detected by OpenSlide" in str(valerr.value)


def test_load_non_existent_file():
    """
    Expect test to fail as this is not an actual file
    """

    with pytest.raises(ValueError) as valerr:
        path = Path(non_slide_path).parent / "abc.mrxs"
        model = SlideModel(file_path=path, vendor="MIRAX")
    assert "Path does not point to a file" in str(valerr.value)

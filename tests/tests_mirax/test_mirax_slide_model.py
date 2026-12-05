from pathlib import Path, PosixPath

from anonslide.formats.mirax.mirax_slide_model import MiraxSlideModel

slide_path = "/home/nikhil/Projects/anonslide/WSI/1/T164-10 A1.mrxs"

non_slide_path = "/home/nikhil/Projects/anonslide/WSI/1/T164-10 A1.xml"


def test_load_slide_model_from_mrxs_file():
    """
    Test if the model loads and validates this as a mirax file (pass OpenSlide check)
    """
    model = MiraxSlideModel(file_path=Path(slide_path), vendor="MIRAX")

    assert model.model_dump() == {
        "file_path": PosixPath("/home/nikhil/Projects/anonslide/WSI/1/T164-10 A1.mrxs"),
        "vendor": "MIRAX",
        "format": "mirax",
        "suffix": ".mrxs",
        "slide_name": "T164-10 A1",
        "parent_dir_path": PosixPath("/home/nikhil/Projects/anonslide/WSI/1"),
        "sub_dir_path": PosixPath("/home/nikhil/Projects/anonslide/WSI/1/T164-10 A1"),
        "index_dat_path": PosixPath(
            "/home/nikhil/Projects/anonslide/WSI/1/T164-10 A1/Index.dat"
        ),
        "slidedat_ini_path": PosixPath(
            "/home/nikhil/Projects/anonslide/WSI/1/T164-10 A1/Slidedat.ini"
        ),
        "xml_exists": True,
        "xml_file_path": PosixPath(
            "/home/nikhil/Projects/anonslide/WSI/1/T164-10 A1.xml"
        ),
    }

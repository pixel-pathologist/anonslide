from dataclasses import FrozenInstanceError, replace
from pathlib import Path

import numpy as np
import pytest
import tifffile
from PIL import Image

from anonslide.exceptions import SlideProcessingError
from anonslide.formats.svs.associated_images import (
    PreparedAssociatedImage,
    make_blank_macro,
    prepare_uncompressed_image,
)


def _pattern_image(size: tuple[int, int]) -> Image.Image:
    width, height = size
    image = Image.new("RGB", size)
    image.putdata(
        [
            (
                (pixel * 3) % 256,
                (pixel * 5 + 1) % 256,
                (pixel * 7 + 2) % 256,
            )
            for pixel in range(width * height)
        ]
    )
    return image


def _write_lzw_label(path: Path) -> None:
    Image.new("RGB", (4, 7), (10, 20, 30)).save(
        path,
        format="TIFF",
        compression="tiff_lzw",
        tiffinfo={
            254: 2,  # NewSubfileType
            278: 3,  # RowsPerStrip
            317: 2,  # horizontal Predictor
        },
    )


def _write_jpeg_macro(path: Path) -> None:
    Image.new("YCbCr", (8, 16), (120, 130, 140)).save(
        path,
        format="TIFF",
        compression="jpeg",
        tiffinfo={254: 2, 278: 8},
    )


def _write_array_page(path: Path, data: np.ndarray, **options: object) -> None:
    tifffile.imwrite(path, data, metadata=None, **options)


def test_lzw_predictor_label_becomes_raw_rgb_strips_and_preserves_extents(
    tmp_path: Path,
) -> None:
    slide_path = tmp_path / "label.svs"
    _write_lzw_label(slide_path)
    original_file = slide_path.read_bytes()
    replacement = _pattern_image((4, 7))

    with tifffile.TiffFile(slide_path) as tiff:
        page = tiff.pages[0]
        assert page.compression == tifffile.COMPRESSION.LZW
        assert page.photometric == tifffile.PHOTOMETRIC.RGB
        assert page.predictor == 2
        original_offsets = page.dataoffsets
        original_bytecounts = page.databytecounts

        prepared = prepare_uncompressed_image(page, replacement)

    assert isinstance(prepared, PreparedAssociatedImage)
    assert (prepared.width, prepared.height) == (4, 7)
    assert prepared.rows_per_strip == 3
    assert prepared.new_subfile_type == 2
    assert prepared.original_dataoffsets == original_offsets
    assert prepared.original_databytecounts == original_bytecounts
    assert prepared.new_databytecounts == (36, 36, 12)
    assert tuple(map(len, prepared.strips)) == prepared.new_databytecounts
    assert b"".join(prepared.strips) == replacement.tobytes()
    assert prepared.compression == 1
    assert prepared.photometric == int(tifffile.PHOTOMETRIC.RGB)
    assert prepared.predictor == 1
    assert prepared.output_tags == {
        "Compression": 1,
        "PhotometricInterpretation": int(tifffile.PHOTOMETRIC.RGB),
        "Predictor": 1,
    }
    assert slide_path.read_bytes() == original_file


def test_predictor_is_omitted_when_source_tag_is_absent(tmp_path: Path) -> None:
    slide_path = tmp_path / "uncompressed.svs"
    _write_array_page(
        slide_path,
        np.zeros((7, 4, 3), dtype=np.uint8),
        photometric="rgb",
        rowsperstrip=7,
    )

    with tifffile.TiffFile(slide_path) as tiff:
        page = tiff.pages[0]
        assert 254 not in page.tags
        assert 317 not in page.tags
        prepared = prepare_uncompressed_image(page, Image.new("RGB", (4, 7)))

    assert prepared.new_subfile_type is None
    assert prepared.predictor is None
    assert prepared.new_databytecounts == (84,)
    assert prepared.output_tags == {
        "Compression": 1,
        "PhotometricInterpretation": int(tifffile.PHOTOMETRIC.RGB),
    }


def test_non_rgb_pil_replacement_is_converted_to_raw_rgb(tmp_path: Path) -> None:
    slide_path = tmp_path / "label.svs"
    _write_lzw_label(slide_path)
    replacement = Image.new("RGBA", (4, 7), (12, 34, 56, 78))

    with tifffile.TiffFile(slide_path) as tiff:
        prepared = prepare_uncompressed_image(tiff.pages[0], replacement)

    assert b"".join(prepared.strips) == bytes((12, 34, 56)) * 28
    assert replacement.mode == "RGBA"
    assert replacement.size == (4, 7)


def test_blank_macro_accepts_jpeg_ycbcr_and_returns_white_rgb(
    tmp_path: Path,
) -> None:
    slide_path = tmp_path / "macro.svs"
    _write_jpeg_macro(slide_path)
    original_file = slide_path.read_bytes()

    with tifffile.TiffFile(slide_path) as tiff:
        page = tiff.pages[0]
        assert page.compression == tifffile.COMPRESSION.JPEG
        assert page.photometric == tifffile.PHOTOMETRIC.YCBCR
        original_offsets = page.dataoffsets
        original_bytecounts = page.databytecounts

        prepared = make_blank_macro(page)

    assert (prepared.width, prepared.height) == (8, 16)
    assert prepared.rows_per_strip == 8
    assert prepared.new_subfile_type == 2
    assert prepared.original_dataoffsets == original_offsets
    assert prepared.original_databytecounts == original_bytecounts
    assert prepared.new_databytecounts == (192, 192)
    assert prepared.strips == (b"\xff" * 192, b"\xff" * 192)
    assert prepared.compression == 1
    assert prepared.photometric == int(tifffile.PHOTOMETRIC.RGB)
    assert prepared.predictor is None
    assert "Predictor" not in prepared.output_tags
    assert slide_path.read_bytes() == original_file


def test_rejects_mismatched_replacement_dimensions(tmp_path: Path) -> None:
    slide_path = tmp_path / "label.svs"
    _write_lzw_label(slide_path)

    with (
        tifffile.TiffFile(slide_path) as tiff,
        pytest.raises(SlideProcessingError, match="dimensions do not match"),
    ):
        prepare_uncompressed_image(tiff.pages[0], Image.new("RGB", (4, 8)))


def test_rejects_tiled_layout(tmp_path: Path) -> None:
    slide_path = tmp_path / "tiled.svs"
    _write_array_page(
        slide_path,
        np.zeros((16, 16, 3), dtype=np.uint8),
        photometric="rgb",
        tile=(16, 16),
    )

    with (
        tifffile.TiffFile(slide_path) as tiff,
        pytest.raises(SlideProcessingError, match="stripped TIFF layout"),
    ):
        prepare_uncompressed_image(tiff.pages[0], Image.new("RGB", (16, 16)))


@pytest.mark.parametrize(
    ("name", "data", "options", "message"),
    [
        (
            "separate-planes",
            np.zeros((3, 7, 4), dtype=np.uint8),
            {"photometric": "rgb", "planarconfig": "separate"},
            "PlanarConfiguration",
        ),
        (
            "four-samples",
            np.zeros((7, 4, 4), dtype=np.uint8),
            {"photometric": "rgb"},
            "SamplesPerPixel",
        ),
        (
            "sixteen-bit",
            np.zeros((7, 4, 3), dtype=np.uint16),
            {"photometric": "rgb"},
            "BitsPerSample",
        ),
        (
            "signed-samples",
            np.zeros((7, 4, 3), dtype=np.int8),
            {"photometric": "rgb"},
            "SampleFormat",
        ),
        (
            "grayscale",
            np.zeros((7, 4), dtype=np.uint8),
            {"photometric": "minisblack"},
            "PhotometricInterpretation",
        ),
    ],
)
def test_rejects_unsupported_page_sample_layouts(
    tmp_path: Path,
    name: str,
    data: np.ndarray,
    options: dict[str, object],
    message: str,
) -> None:
    slide_path = tmp_path / f"{name}.svs"
    _write_array_page(slide_path, data, rowsperstrip=7, **options)

    with (
        tifffile.TiffFile(slide_path) as tiff,
        pytest.raises(SlideProcessingError, match=message),
    ):
        prepare_uncompressed_image(tiff.pages[0], Image.new("RGB", (4, 7)))


def test_rejects_inconsistent_original_strip_metadata(tmp_path: Path) -> None:
    slide_path = tmp_path / "label.svs"
    _write_lzw_label(slide_path)

    with tifffile.TiffFile(slide_path) as tiff:
        page = tiff.pages[0]
        page.dataoffsets = page.dataoffsets[:-1]
        with pytest.raises(SlideProcessingError, match="expected strip count"):
            prepare_uncompressed_image(page, Image.new("RGB", (4, 7)))


def test_prepared_dataclass_validates_changes_and_is_frozen(
    tmp_path: Path,
) -> None:
    slide_path = tmp_path / "label.svs"
    _write_lzw_label(slide_path)
    with tifffile.TiffFile(slide_path) as tiff:
        prepared = prepare_uncompressed_image(tiff.pages[0], Image.new("RGB", (4, 7)))

    with pytest.raises(SlideProcessingError, match="bytecount does not match"):
        replace(prepared, new_databytecounts=(36, 36, 11))
    with pytest.raises(SlideProcessingError, match="expected 12"):
        replace(prepared, strips=(prepared.strips[0], prepared.strips[1], b""))
    with pytest.raises(SlideProcessingError, match="Compression=1"):
        replace(prepared, compression=5)
    with pytest.raises(FrozenInstanceError):
        prepared.width = 5

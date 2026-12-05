import struct
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image, ImageStat

from anonslide.formats.mirax.mirax_composite import (
    MiraxCompositeError,
    create_sanitized_composite,
    replace_barcode_region,
)
from anonslide.formats.mirax.mirax_parser import MiraxParseError, MiraxSlideParser
from anonslide.formats.mirax.mirax_slide_model import (
    MiraxBarcodeRegion,
    MiraxCompositeImage,
    MiraxSlideModel,
)


def _encode(image: Image.Image, image_format: str = "PNG", **options) -> bytes:
    output = BytesIO()
    image.save(output, format=image_format, **options)
    return output.getvalue()


def _decode(image_bytes: bytes) -> Image.Image:
    with Image.open(BytesIO(image_bytes)) as image:
        image.load()
        return image.copy()


def _pattern_image(size: tuple[int, int], offset: int = 0) -> Image.Image:
    image = Image.new("RGB", size)
    for y in range(size[1]):
        for x in range(size[0]):
            value = (x + y * size[0] + offset) * 7
            image.putpixel((x, y), (value % 256, (value * 3) % 256, (value * 5) % 256))
    return image


def test_png_replaces_only_inclusive_region_and_rotates_label():
    source = _pattern_image((9, 11))
    replacement = _pattern_image((4, 4), offset=50)
    replacement_before = replacement.tobytes()
    region = MiraxBarcodeRegion(left=2, top=3, right=5, bottom=6)

    result = replace_barcode_region(
        _encode(source), region, replacement, image_format="PNG"
    )

    actual = _decode(result)
    expected = source.copy()
    expected.paste(replacement.rotate(180), (region.left, region.top))
    assert actual.format is None  # _decode returns an independent pixel image.
    assert actual.size == source.size
    assert actual.mode == source.mode
    assert actual.tobytes() == expected.tobytes()
    assert replacement.tobytes() == replacement_before
    with Image.open(BytesIO(result)) as encoded:
        assert encoded.format == "PNG"


def test_jpeg_output_preserves_format_dimensions_and_redacts_barcode():
    source = Image.new("RGB", (32, 40), "white")
    for y in range(5, 17):
        for x in range(4, 16):
            if (x + y) % 2:
                source.putpixel((x, y), (0, 0, 0))
    region = MiraxBarcodeRegion(left=4, top=5, right=15, bottom=16)
    replacement = Image.new("RGB", (12, 12), (20, 220, 40))

    result = replace_barcode_region(
        _encode(source, "JPEG", quality=95),
        region,
        replacement,
        image_format="JPEG",
        expected_size=source.size,
    )

    with Image.open(BytesIO(result)) as encoded:
        assert encoded.format == "JPEG"
        assert encoded.size == source.size
    actual = _decode(result)
    # Inspect the interior to avoid normal JPEG DCT blending at the new edge.
    interior = actual.crop((7, 8, 13, 14))
    red, green, blue = ImageStat.Stat(interior).mean
    assert green > 170
    assert red < 90
    assert blue < 110
    assert actual.getpixel((0, 0))[0] > 200


def test_region_uses_inclusive_right_and_bottom_edges():
    region = MiraxBarcodeRegion(left=10, top=20, right=20, bottom=30)

    assert (region.width, region.height) == (11, 11)
    assert region.as_pil_box() == (10, 20, 21, 31)


@pytest.mark.parametrize(
    ("region", "replacement_size", "expected_size", "message"),
    [
        (
            MiraxBarcodeRegion(left=0, top=0, right=6, bottom=5),
            (4, 4),
            None,
            "extends beyond",
        ),
        (
            MiraxBarcodeRegion(left=1, top=1, right=3, bottom=3),
            (2, 3),
            None,
            "must exactly match",
        ),
        (
            MiraxBarcodeRegion(left=1, top=1, right=3, bottom=3),
            (3, 3),
            (99, 99),
            "dimensions do not match",
        ),
    ],
)
def test_replace_rejects_inconsistent_geometry(
    region, replacement_size, expected_size, message
):
    source = _encode(Image.new("RGB", (6, 6), "white"))
    replacement = Image.new("RGB", replacement_size, "blue")

    with pytest.raises(MiraxCompositeError, match=message):
        replace_barcode_region(
            source,
            region,
            replacement,
            expected_size=expected_size,
        )


def test_replace_rejects_format_mismatch_and_incomplete_image():
    region = MiraxBarcodeRegion(left=0, top=0, right=1, bottom=1)
    replacement = Image.new("RGB", (2, 2), "blue")
    png = _encode(Image.new("RGB", (2, 2), "white"))

    with pytest.raises(MiraxCompositeError, match="does not match Slidedat"):
        replace_barcode_region(png, region, replacement, image_format="JPEG")
    with pytest.raises(MiraxCompositeError, match="complete, decodable"):
        replace_barcode_region(png[:20], region, replacement)


def _write_synthetic_slide(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[MiraxSlideModel, bytes, MiraxBarcodeRegion]:
    monkeypatch.setattr(
        "anonslide.models.slide_model.OpenSlide.detect_format", lambda _path: "mirax"
    )
    slide_path = tmp_path / "synthetic.mrxs"
    slide_path.write_bytes(b"synthetic slide stub")
    slide_dir = tmp_path / "synthetic"
    slide_dir.mkdir()

    source = _pattern_image((6, 8))
    image_bytes = _encode(source)
    data_offset = 5
    (slide_dir / "Data0000.dat").write_bytes(b"12345" + image_bytes + b"trailing-data")

    region = MiraxBarcodeRegion(left=1, top=1, right=4, bottom=4)
    (slide_dir / "Slidedat.ini").write_text(
        """[GENERAL]
SLIDE_ID = TEST

[HIERARCHICAL]
INDEXFILE = Index.dat
NONHIER_COUNT = 1
NONHIER_0_COUNT = 1
NONHIER_0_VAL_0 = ScanDataLayer_WholeSlide
NONHIER_0_VAL_0_SECTION = COMPOSITE_SECTION

[DATAFILE]
FILE_COUNT = 1
FILE_0 = Data0000.dat

[COMPOSITE_SECTION]
WHOLE_SLIDE_IMAGE_TYPE = PNG
WHOLE_SLIDE_IMAGE_WIDTH = 6
WHOLE_SLIDE_IMAGE_HEIGHT = 8
WHOLE_SLIDE_BARCODE_POSITION_LEFT = 1
WHOLE_SLIDE_BARCODE_POSITION_TOP = 1
WHOLE_SLIDE_BARCODE_POSITION_RIGHT = 4
WHOLE_SLIDE_BARCODE_POSITION_BOTTOM = 4
""",
        encoding="utf-8",
    )

    # Minimal nonhier record: header -> pointer table -> list head -> data page.
    index = bytearray(160)
    index[:9] = b"02.00TEST"
    table_base = 32
    list_head = 64
    page = 128
    struct.pack_into("<i", index, 13, table_base)
    struct.pack_into("<i", index, table_base, list_head)
    struct.pack_into("<ii", index, list_head, 0, page)
    struct.pack_into(
        "<iiiiiii", index, page, 1, 0, 0, 0, data_offset, len(image_bytes), 0
    )
    (slide_dir / "Index.dat").write_bytes(index)

    model = MiraxSlideModel(file_path=slide_path, vendor="MIRAX")
    return model, image_bytes, region


def test_parser_reads_composite_record_and_declared_barcode_metadata(
    tmp_path, monkeypatch
):
    model, image_bytes, expected_region = _write_synthetic_slide(tmp_path, monkeypatch)

    with MiraxSlideParser(model) as parser:
        info = parser.get_associated_image("composite")
        assert isinstance(info, MiraxCompositeImage)
        assert info.kind == "composite"
        assert info.image_format == "PNG"
        assert (info.declared_width, info.declared_height) == (6, 8)
        assert info.barcode_region == expected_region
        assert info.dat_path == model.sub_dir_path / "Data0000.dat"
        assert (info.index_pos_addr, info.index_size_addr) == (144, 148)
        assert parser.read_image_bytes("composite") == image_bytes
        assert parser.get_associated_image("label") is None


def test_parser_rejects_incomplete_composite_metadata(tmp_path, monkeypatch):
    model, _, _ = _write_synthetic_slide(tmp_path, monkeypatch)
    ini_path = model.slidedat_ini_path
    ini_text = ini_path.read_text(encoding="utf-8")
    ini_path.write_text(
        ini_text.replace("WHOLE_SLIDE_BARCODE_POSITION_RIGHT = 4\n", ""),
        encoding="utf-8",
    )

    with (
        MiraxSlideParser(model) as parser,
        pytest.raises(MiraxParseError, match="incomplete.*WholeSlide"),
    ):
        parser.get_associated_image("composite")


def test_manager_friendly_api_returns_bytes_without_mutating_slide(
    tmp_path, monkeypatch
):
    model, original_bytes, region = _write_synthetic_slide(tmp_path, monkeypatch)
    data_path = model.sub_dir_path / "Data0000.dat"
    data_before = data_path.read_bytes()
    replacement = _pattern_image((4, 4), offset=20)

    with MiraxSlideParser(model) as parser:
        result = create_sanitized_composite(parser, replacement)

    assert isinstance(result, bytes)
    assert result != original_bytes
    assert data_path.read_bytes() == data_before
    actual = _decode(result)
    assert (
        actual.crop(region.as_pil_box()).tobytes() == replacement.rotate(180).tobytes()
    )


def test_manager_friendly_api_rejects_missing_composite():
    class EmptyParser:
        def get_associated_image(self, kind):
            assert kind == "composite"

    with pytest.raises(MiraxCompositeError, match="no 'composite'"):
        create_sanitized_composite(EmptyParser(), Image.new("RGB", (1, 1)))


def test_parser_rejects_datafile_outside_slide_directory(tmp_path, monkeypatch):
    model, image_bytes, _ = _write_synthetic_slide(tmp_path, monkeypatch)
    outside = tmp_path / "outside.dat"
    outside.write_bytes(image_bytes)
    ini_path = model.slidedat_ini_path
    ini_path.write_text(
        ini_path.read_text().replace("FILE_0 = Data0000.dat", "FILE_0 = ../outside.dat")
    )

    with pytest.raises(MiraxParseError, match="outside the slide directory"):
        MiraxSlideParser(model)


def test_parser_raises_for_malformed_record_prologue(tmp_path, monkeypatch):
    model, _, _ = _write_synthetic_slide(tmp_path, monkeypatch)
    index_path = model.index_dat_path
    index = bytearray(index_path.read_bytes())
    struct.pack_into("<i", index, 128, 2)
    index_path.write_bytes(index)

    with (
        MiraxSlideParser(model) as parser,
        pytest.raises(MiraxParseError, match="Unexpected record prologue"),
    ):
        parser.get_associated_image("composite")

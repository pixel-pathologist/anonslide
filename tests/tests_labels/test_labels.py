from dataclasses import FrozenInstanceError
from importlib import resources

import pytest

from anonslide.labels import LabelStyle, make_image_with_info
from anonslide.labels.labels import _fit_font_size, _fits_label

INFO = {
    "Number": "UK_1",
    "Block": "TA",
    "Stain": "CD3",
    "Other": "A long value that must not change the requested image dimensions",
    "Other2": "ThisIsAnUninterruptedValueThatMustBeClippedRatherThanResizingTheImage",
}
WIDTH, HEIGHT = 1258, 1024
FONT_RESOURCE = "fonts/JetBrainsMonoNLNerdFontPropo-Regular.ttf"


def packaged_font():
    return resources.files("anonslide.labels").joinpath(FONT_RESOURCE)


def test_make_label_with_info_is_backward_compatible():
    image = make_image_with_info(width=WIDTH, height=HEIGHT, info=INFO)

    assert image.size == (WIDTH, HEIGHT)


def test_label_style_defaults_and_immutability():
    style = LabelStyle()

    assert style.font_path is None
    assert style.font_size == 70
    assert style.background_color == "#181825"
    assert style.text_color == "#cdd6f4"
    assert style.key_color == "#89b4fa"
    assert style.border_color == "#b4befe"
    with pytest.raises(FrozenInstanceError):
        style.font_size = 12


def test_custom_style_font_and_colors(tmp_path):
    custom_font = tmp_path / "custom-font.ttf"
    custom_font.write_bytes(packaged_font().read_bytes())
    style = LabelStyle(
        font_path=custom_font,
        font_size=48,
        background_color="#102030",
        text_color="#d0e0f0",
        key_color="#ff8040",
        border_color="#04080c",
    )

    image = make_image_with_info(600, 220, {"Key": "Value"}, style=style)

    assert image.size == (600, 220)
    rendered_colors = set(image.convert("RGBA").get_flattened_data())
    assert {
        (16, 32, 48, 255),
        (208, 224, 240, 255),
        (255, 128, 64, 255),
        (4, 8, 12, 255),
    } <= rendered_colors


def test_font_path_accepts_a_string():
    with resources.as_file(packaged_font()) as font_path:
        style = LabelStyle(font_path=str(font_path), font_size=24)
        image = make_image_with_info(400, 140, {"Case": "A1"}, style=style)

    assert image.size == (400, 140)


def test_default_font_loads_from_package_resources_outside_project_cwd(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)

    image = make_image_with_info(640, 160, {"Case": "TEST"})

    assert image.size == (640, 160)
    assert packaged_font().is_file()


@pytest.mark.parametrize(
    ("width", "height"),
    [(0, 100), (100, 0), (-1, 100), (100, -1)],
)
def test_dimensions_must_be_positive(width, height):
    with pytest.raises(ValueError, match="must be a positive integer"):
        make_image_with_info(width, height, {})


@pytest.mark.parametrize(
    ("width", "height"),
    [(1.5, 100), (100, 1.5), ("100", 100), (100, None), (True, 100)],
)
def test_dimensions_must_be_integers(width, height):
    with pytest.raises(TypeError, match="must be an integer"):
        make_image_with_info(width, height, {})


@pytest.mark.parametrize("font_size", [0, -1, float("nan"), float("inf")])
def test_font_size_must_be_positive_and_finite(font_size):
    with pytest.raises(ValueError, match="font_size"):
        LabelStyle(font_size=font_size)


@pytest.mark.parametrize("font_size", ["70", None, True])
def test_font_size_must_be_numeric(font_size):
    with pytest.raises(TypeError, match="font_size"):
        LabelStyle(font_size=font_size)


def test_font_path_type_is_validated():
    with pytest.raises(TypeError, match="font_path"):
        LabelStyle(font_path=123)


@pytest.mark.parametrize("missing_name", ["missing.ttf", ""])
def test_font_path_must_be_a_readable_file(tmp_path, missing_name):
    with pytest.raises(ValueError, match="font_path"):
        LabelStyle(font_path=tmp_path / missing_name)


def test_font_path_must_contain_a_valid_font(tmp_path):
    invalid_font = tmp_path / "invalid.ttf"
    invalid_font.write_text("not a font")

    with pytest.raises(ValueError, match="font_path"):
        LabelStyle(font_path=invalid_font)


@pytest.mark.parametrize(
    "field", ["background_color", "text_color", "key_color", "border_color"]
)
def test_color_values_are_validated(field):
    with pytest.raises(ValueError, match=field):
        LabelStyle(**{field: "not-a-color"})


@pytest.mark.parametrize(
    "field", ["background_color", "text_color", "key_color", "border_color"]
)
def test_color_types_are_validated(field):
    with pytest.raises(TypeError, match=field):
        LabelStyle(**{field: None})


def test_style_must_be_a_label_style():
    with pytest.raises(TypeError, match="style"):
        make_image_with_info(100, 100, {}, style={})


def test_small_cmu_label_automatically_shrinks_text_to_fit():
    info = {"Case": "STUDY_CMU", "Block": "2", "Stain": "H&E"}
    with resources.as_file(packaged_font()) as font_path:
        fitted = _fit_font_size(615, 462, info, font_path, maximum=70)

        assert fitted < 70
        assert _fits_label(fitted, 615, 462, info, font_path)
        image = make_image_with_info(615, 462, info)

    assert image.size == (615, 462)


def test_text_that_cannot_fit_raises_instead_of_clipping():
    with pytest.raises(ValueError, match="cannot fit"):
        make_image_with_info(50, 50, {"Case": "MUCH_TOO_LONG"})


def test_label_content_must_be_single_line():
    with pytest.raises(ValueError, match="single-line"):
        make_image_with_info(600, 200, {"Case": "one\ntwo"})

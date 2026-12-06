from __future__ import annotations

import pytest

from anonslide.exceptions import SlideProcessingError
from anonslide.formats.svs.metadata import (
    SvsMetadataError,
    aperio_field,
    sanitize_aperio_description,
)

_HEADER = (
    "Aperio Image Library v10.0.51\r\n"
    "46000x30000 [0,100 45900x29900] (256x256) JPEG/RGB Q=70"
)
_BASE_FIELDS = (
    ("AppMag", "20"),
    ("Filename", "CMU-2"),
    ("Date", "04/09/12"),
    ("User", "original-user-id"),
    ("ImageID", "1004486"),
)
_ALL_APPROVED_FIELDS = (
    ("AppMag", "20"),
    ("StripeWidth", "2040"),
    ("ScanScope ID", "SS1302"),
    ("Filename", "CMU-2"),
    ("Date", "04/09/12"),
    ("Time", "10:15:15"),
    ("Time Zone", "GMT-05:00"),
    ("User", "original-user-id"),
    ("Parmset", "USM Filter"),
    ("MPP", "0.4990"),
    ("Left", "25.691458"),
    ("Top", "23.222973"),
    ("LineCameraSkew", "-0.000424"),
    ("LineAreaXOffset", "0.019265"),
    ("LineAreaYOffset", "0.006587"),
    ("Focus Offset", "0.000000"),
    ("ImageID", "1004486"),
    ("OriginalWidth", "46000"),
    ("Originalheight", "30000"),
    ("Filtered", "5"),
    ("ICC Profile", "ScanScope v1"),
    ("Exposure Scale", "0.000001"),
    ("Exposure Time", "100"),
    ("Gamma", "1.0"),
    ("Rack", "12"),
    ("Slide", "4"),
)


def _description(
    fields: tuple[tuple[str, str], ...] = _BASE_FIELDS,
) -> str:
    return _HEADER + "|" + "|".join(f"{key} = {value}" for key, value in fields)


def _replace_field(
    fields: tuple[tuple[str, str], ...], key: str, value: str
) -> tuple[tuple[str, str], ...]:
    return tuple(
        (field_key, value if field_key == key else field_value)
        for field_key, field_value in fields
    )


@pytest.mark.parametrize(
    "new_name",
    [
        "A",
        "STUDY_004_A1_WITH_A_MUCH_LONGER_PSEUDONYM_THAN_THE_ORIGINAL",
    ],
)
def test_sanitize_replaces_filename_and_clears_user_for_different_lengths(
    new_name: str,
) -> None:
    result = sanitize_aperio_description(_description(), new_name)

    expected_fields = _replace_field(_BASE_FIELDS, "Filename", new_name)
    expected_fields = _replace_field(expected_fields, "User", "")
    assert result == _description(expected_fields)
    assert aperio_field(result, "Filename") == new_name
    assert aperio_field(result, "User") == ""


def test_sanitize_preserves_every_approved_field_and_their_order() -> None:
    result = sanitize_aperio_description(
        _description(_ALL_APPROVED_FIELDS), "STUDY_004_A1"
    )

    expected_fields = _replace_field(_ALL_APPROVED_FIELDS, "Filename", "STUDY_004_A1")
    expected_fields = _replace_field(expected_fields, "User", "")
    assert result == _description(expected_fields)
    assert [key for key, _ in _ALL_APPROVED_FIELDS] == [
        segment.partition("=")[0].strip() for segment in result.split("|")[1:]
    ]
    for key, original_value in _ALL_APPROVED_FIELDS:
        if key == "Filename":
            assert aperio_field(result, key) == "STUDY_004_A1"
        elif key == "User":
            assert aperio_field(result, key) == ""
        else:
            assert aperio_field(result, key) == original_value


def test_sanitize_preserves_header_geometry_line_endings_and_field_formatting() -> None:
    description = (
        "Aperio Image Library v10.0.51\n"
        "46000x30000 [0,100 45900x29900] (256x256) JPEG/RGB Q=70"
        "|\tAppMag\t=\t20\t"
        "|Filename=CMU-2"
        "|Date = 04/09/12"
        "|User\t=  original-user-id  "
        "|ImageID = 1004486"
    )

    result = sanitize_aperio_description(description, "A_LONGER_NAME")

    assert result == (
        "Aperio Image Library v10.0.51\n"
        "46000x30000 [0,100 45900x29900] (256x256) JPEG/RGB Q=70"
        "|\tAppMag\t=\t20\t"
        "|Filename=A_LONGER_NAME"
        "|Date = 04/09/12"
        "|User\t=    "
        "|ImageID = 1004486"
    )
    assert result.split("|", maxsplit=1)[0] == description.split("|", maxsplit=1)[0]


def test_sanitize_does_not_append_svs_extension() -> None:
    result = sanitize_aperio_description(_description(), "STUDY_004_A1")

    assert aperio_field(result, "Filename") == "STUDY_004_A1"
    assert not aperio_field(result, "Filename").lower().endswith(".svs")
    assert "STUDY_004_A1.svs" not in result


def test_sanitize_accepts_an_already_empty_user_value() -> None:
    fields = _replace_field(_BASE_FIELDS, "User", "")

    result = sanitize_aperio_description(_description(fields), "NEW_NAME")

    assert result == _description(_replace_field(fields, "Filename", "NEW_NAME"))


@pytest.mark.parametrize("unknown_key", ["Creator", "OriginalHeight", "PatientName"])
def test_unknown_fields_are_rejected(unknown_key: str) -> None:
    fields = (*_BASE_FIELDS, (unknown_key, "must not be retained"))

    with pytest.raises(SvsMetadataError, match="unsupported field"):
        sanitize_aperio_description(_description(fields), "NEW_NAME")


@pytest.mark.parametrize("duplicate_key", ["AppMag", "Filename", "User"])
def test_duplicate_fields_are_rejected(duplicate_key: str) -> None:
    fields = (*_BASE_FIELDS, (duplicate_key, "duplicate-value"))

    with pytest.raises(SvsMetadataError, match=f"duplicated: {duplicate_key}"):
        sanitize_aperio_description(_description(fields), "NEW_NAME")


@pytest.mark.parametrize("missing_key", ["Filename", "User"])
def test_exactly_one_filename_and_user_are_required(missing_key: str) -> None:
    fields = tuple(field for field in _BASE_FIELDS if field[0] != missing_key)

    with pytest.raises(SvsMetadataError, match=f"missing: {missing_key}"):
        sanitize_aperio_description(_description(fields), "NEW_NAME")


@pytest.mark.parametrize(
    "malformed_segment",
    [
        "AppMag 20",
        "= 20",
        " ",
        "AppMag = 20 = unexpected",
        "AppMag = 20\nunexpected",
    ],
)
def test_malformed_segments_are_rejected(malformed_segment: str) -> None:
    description = (
        f"{_HEADER}|{malformed_segment}|Filename = CMU-2|User = original-user-id"
    )

    with pytest.raises(SvsMetadataError):
        sanitize_aperio_description(description, "NEW_NAME")


def test_trailing_field_delimiter_is_rejected() -> None:
    with pytest.raises(SvsMetadataError, match="empty field"):
        sanitize_aperio_description(f"{_description()}|", "NEW_NAME")


def test_empty_original_filename_is_rejected() -> None:
    fields = _replace_field(_BASE_FIELDS, "Filename", "   ")

    with pytest.raises(SvsMetadataError, match="Filename field cannot be empty"):
        sanitize_aperio_description(_description(fields), "NEW_NAME")


@pytest.mark.parametrize("description", [None, 42, b"Aperio|Filename=x|User=y"])
def test_description_must_be_a_string(description: object) -> None:
    with pytest.raises(TypeError, match="description must be a string"):
        sanitize_aperio_description(description, "NEW_NAME")  # type: ignore[arg-type]


@pytest.mark.parametrize("new_name", [None, 42, b"NEW_NAME"])
def test_new_slide_name_must_be_a_string(new_name: object) -> None:
    with pytest.raises(TypeError, match="new_slide_name must be a string"):
        sanitize_aperio_description(_description(), new_name)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "new_name",
    ["", " \t ", "name|User = injected", "name=value", "two\nlines", "null\x00name"],
)
def test_new_slide_name_cannot_invalidate_metadata(new_name: str) -> None:
    with pytest.raises(SvsMetadataError):
        sanitize_aperio_description(_description(), new_name)


def test_metadata_error_is_a_slide_processing_error_and_does_not_leak_values() -> None:
    fields = (*_BASE_FIELDS, ("PatientName", "identifying-value"))

    with pytest.raises(SlideProcessingError) as caught:
        sanitize_aperio_description(_description(fields), "NEW_NAME")

    assert isinstance(caught.value, SvsMetadataError)
    assert "identifying-value" not in str(caught.value)
    assert "original-user-id" not in str(caught.value)


def test_aperio_field_reads_values_without_modifying_description() -> None:
    description = _description()

    assert aperio_field(description, "Filename") == "CMU-2"
    assert aperio_field(description, "AppMag") == "20"
    assert description == _description()


def test_aperio_field_rejects_unknown_or_absent_optional_keys() -> None:
    with pytest.raises(SvsMetadataError, match="unsupported"):
        aperio_field(_description(), "PatientName")
    with pytest.raises(SvsMetadataError, match="missing: MPP"):
        aperio_field(_description(), "MPP")


def test_aperio_field_validates_argument_types() -> None:
    with pytest.raises(TypeError, match="description must be a string"):
        aperio_field(None, "Filename")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="key must be a string"):
        aperio_field(_description(), None)  # type: ignore[arg-type]

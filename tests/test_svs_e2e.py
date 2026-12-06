from __future__ import annotations

import hashlib
import os
import shutil
from pathlib import Path

import pytest
import tifffile
from openslide import OpenSlide

from anonslide import anonymize_slide
from anonslide.exceptions import SlideProcessingError
from anonslide.formats.svs.metadata import aperio_field
from anonslide.formats.svs.verification import assert_original_identifiers_absent

_SLIDE_PATH = os.environ.get("ANONSLIDE_TEST_SVS")
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not _SLIDE_PATH, reason="set ANONSLIDE_TEST_SVS to run SVS integration tests"
    ),
]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _diagnostic_hashes(path: Path) -> dict[int, str]:
    results = {}
    with tifffile.TiffFile(path) as tif:
        label_index = next(
            page.index for page in tif.pages if int(page.subfiletype) == 1
        )
        for page in tif.pages[:label_index]:
            digest = hashlib.sha256()
            with path.open("rb") as file:
                for offset, count in zip(
                    page.dataoffsets, page.databytecounts, strict=True
                ):
                    file.seek(offset)
                    remaining = count
                    while remaining:
                        chunk = file.read(min(remaining, 1024 * 1024))
                        if not chunk:
                            raise RuntimeError("Short SVS diagnostic read")
                        digest.update(chunk)
                        remaining -= len(chunk)
            results[page.index] = digest.hexdigest()
    return results


def test_complete_svs_pseudonymization_on_a_temporary_copy(
    tmp_path: Path,
) -> None:
    source = Path(_SLIDE_PATH).resolve()
    copied = tmp_path / source.name
    shutil.copy2(source, copied)
    source_hash = _sha256(source)
    before_hashes = _diagnostic_hashes(copied)

    with tifffile.TiffFile(copied) as tif:
        original_filename = aperio_field(tif.pages[0].description, "Filename")
        original_user = aperio_field(tif.pages[0].description, "User")
        retained_before = {
            key: aperio_field(tif.pages[0].description, key)
            for key in ("ImageID", "Date", "Time", "ScanScope ID", "MPP", "AppMag")
        }
    with OpenSlide(copied) as slide:
        original_dimensions = slide.dimensions
        original_level_count = slide.level_count
        original_thumbnail = (
            slide.associated_images["thumbnail"].convert("RGB").tobytes()
        )

    result = anonymize_slide(
        copied,
        "STUDY_SVS_2",
        {"Case": "STUDY_SVS", "Block": "2", "Stain": "H&E"},
    )

    assert result.format == "svs"
    assert result.slide_path == tmp_path / "STUDY_SVS_2.svs"
    assert result.slide_path.is_file()
    assert _sha256(source) == source_hash
    assert _diagnostic_hashes(result.slide_path) == before_hashes

    with tifffile.TiffFile(result.slide_path) as tif:
        for index in (0, 1):
            description = tif.pages[index].description
            assert aperio_field(description, "Filename") == "STUDY_SVS_2"
            assert aperio_field(description, "User") == ""
        for key, expected in retained_before.items():
            assert aperio_field(tif.pages[0].description, key) == expected

    with OpenSlide(result.slide_path) as slide:
        assert slide.dimensions == original_dimensions
        assert slide.level_count == original_level_count
        assert (
            slide.associated_images["thumbnail"].convert("RGB").tobytes()
            == original_thumbnail
        )
        macro = slide.associated_images["macro"].convert("RGB")
        assert all(channel == (255, 255) for channel in macro.getextrema())

    assert_original_identifiers_absent(
        result.slide_path, original_filename, original_user, "STUDY_SVS_2"
    )


def test_svs_failure_restores_entire_original_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = Path(_SLIDE_PATH).resolve()
    copied = tmp_path / source.name
    shutil.copy2(source, copied)
    original_hash = _sha256(copied)

    def fail_after_erasure(*_args) -> None:
        raise SlideProcessingError("Forced post-erasure verification failure")

    monkeypatch.setattr(
        "anonslide.formats.svs.manager.assert_original_identifiers_absent",
        fail_after_erasure,
    )

    with pytest.raises(SlideProcessingError, match="Forced post-erasure"):
        anonymize_slide(copied, "STUDY_SVS_2", {"Case": "STUDY_SVS"})

    assert copied.is_file()
    assert _sha256(copied) == original_hash
    assert not (tmp_path / "STUDY_SVS_2.svs").exists()

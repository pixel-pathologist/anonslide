from __future__ import annotations

import json
import struct
from pathlib import Path

import pytest
import tifffile

from anonslide.exceptions import SlideProcessingError
from anonslide.formats.svs.transaction import SvsMutationTransaction


def _recovery_directories(path: Path) -> list[Path]:
    return list(path.parent.glob(".anonslide-svs-recovery-*"))


def test_successful_writes_and_appends_are_retained(tmp_path: Path) -> None:
    path = tmp_path / "slide.svs"
    path.write_bytes(b"0123456789")

    with SvsMutationTransaction(path) as transaction:
        assert transaction.original_size == 10
        transaction.backup_range(2, 3)
        transaction.write_at(2, b"abc")
        assert transaction.append(b"tail") == 10
        transaction.write_at(10, bytearray(b"TAIL"))
        assert transaction.append(memoryview(b"!")) == 14

    assert path.read_bytes() == b"01abc56789TAIL!"
    assert not _recovery_directories(path)


def test_exception_restores_original_bytes_and_truncates_all_appends(
    tmp_path: Path,
) -> None:
    path = tmp_path / "slide.svs"
    original = bytes(range(64))
    path.write_bytes(original)

    with (
        pytest.raises(RuntimeError, match="stop"),
        SvsMutationTransaction(path) as transaction,
    ):
        transaction.backup_range(0, 8)
        transaction.backup_range(20, 10)
        transaction.write_at(0, b"changed!")
        transaction.zero_range(20, 10)
        transaction.append(b"transaction append")
        # Simulate an independent TIFF writer appending without tx.append().
        with path.open("ab") as external_writer:
            external_writer.write(b"external append")
        raise RuntimeError("stop")

    assert path.read_bytes() == original
    assert path.stat().st_size == len(original)
    assert not _recovery_directories(path)


def test_zero_range_changes_only_the_requested_bytes(tmp_path: Path) -> None:
    path = tmp_path / "slide.svs"
    path.write_bytes(b"0123456789")

    with SvsMutationTransaction(path) as transaction:
        transaction.backup_range(3, 4)
        transaction.zero_range(3, 4)

    assert path.read_bytes() == b"012\x00\x00\x00\x00789"


def test_overlapping_and_duplicate_backups_keep_the_oldest_bytes(
    tmp_path: Path,
) -> None:
    path = tmp_path / "slide.svs"
    original = b"0123456789"
    path.write_bytes(original)

    with (
        pytest.raises(RuntimeError),
        SvsMutationTransaction(path) as transaction,
    ):
        transaction.backup_range(2, 4)
        transaction.backup_range(2, 4)
        transaction.write_at(2, b"ABCD")

        # Neither this duplicate nor the overlapping parts below may capture
        # the modified ABCD bytes instead of the original 2345 bytes.
        transaction.backup_range(2, 4)
        transaction.backup_range(0, 8)
        transaction.backup_range(4, 3)
        transaction.write_at(0, b"abcdefgh")
        raise RuntimeError

    assert path.read_bytes() == original


@pytest.mark.parametrize(
    ("method", "arguments"),
    [
        ("backup_range", (-1, 1)),
        ("backup_range", (0, -1)),
        ("backup_range", (8, 1)),
        ("backup_range", (9, 0)),
        ("write_at", (-1, b"x")),
        ("write_at", (8, b"x")),
        ("write_at", (9, b"")),
        ("zero_range", (-1, 1)),
        ("zero_range", (0, -1)),
        ("zero_range", (8, 1)),
        ("zero_range", (9, 0)),
    ],
)
def test_invalid_ranges_do_not_modify_the_file(
    tmp_path: Path, method: str, arguments: tuple[int, int | bytes]
) -> None:
    path = tmp_path / "slide.svs"
    original = b"01234567"
    path.write_bytes(original)

    with pytest.raises(ValueError), SvsMutationTransaction(path) as transaction:
        getattr(transaction, method)(*arguments)

    assert path.read_bytes() == original
    assert not _recovery_directories(path)


def test_backup_validation_still_uses_original_size_after_append(
    tmp_path: Path,
) -> None:
    path = tmp_path / "slide.svs"
    path.write_bytes(b"original")

    with pytest.raises(ValueError), SvsMutationTransaction(path) as transaction:
        transaction.append(b"new bytes")
        transaction.backup_range(transaction.original_size, 1)

    assert path.read_bytes() == b"original"


def test_failure_before_any_mutation_leaves_file_unchanged(tmp_path: Path) -> None:
    path = tmp_path / "slide.svs"
    original = b"original TIFF bytes"
    path.write_bytes(original)

    with (
        pytest.raises(RuntimeError, match="before mutation"),
        SvsMutationTransaction(path) as transaction,
    ):
        assert transaction.original_size == len(original)
        raise RuntimeError("before mutation")

    assert path.read_bytes() == original
    assert not _recovery_directories(path)


def test_restore_failure_retains_a_readable_sparse_recovery_journal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "slide.svs"
    original = b"0123456789"
    path.write_bytes(original)

    with (
        pytest.raises(SlideProcessingError, match="recovery journal") as caught,
        SvsMutationTransaction(path) as transaction,
    ):
        transaction.backup_range(2, 4)
        transaction.write_at(2, b"FAIL")

        def fail_restore() -> None:
            raise OSError("simulated restore failure")

        monkeypatch.setattr(transaction, "_restore", fail_restore)
        raise RuntimeError("stop")

    recovery_dirs = _recovery_directories(path)
    assert len(recovery_dirs) == 1
    assert str(recovery_dirs[0]) in str(caught.value)
    journal = json.loads((recovery_dirs[0] / "journal.json").read_text())
    assert journal["original_size"] == len(original)
    assert journal["ranges"] == [
        {"offset": 2, "bytecount": 4, "file": "range-0000.bin"}
    ]
    assert (recovery_dirs[0] / "range-0000.bin").read_bytes() == original[2:6]


def test_rollback_includes_tifffile_tag_overwrite_appends(tmp_path: Path) -> None:
    path = tmp_path / "slide.svs"
    original_description = "original identifying description"
    with tifffile.TiffWriter(path) as writer:
        writer.write(
            data=[[0, 1], [2, 3]],
            photometric="minisblack",
            description=original_description,
            metadata=None,
        )
    original = path.read_bytes()

    with tifffile.TiffFile(path, mode="r+") as tif:
        tag = tif.pages[0].tags[270]
        old_value_size = tag.count * struct.calcsize(
            tifffile.TIFF.DATA_FORMATS[tag.dtype]
        )
        assert old_value_size > 4  # The classic TIFF value is stored out of line.

        with (
            pytest.raises(RuntimeError, match="stop"),
            SvsMutationTransaction(path) as transaction,
        ):
            # TiffTag.overwrite changes the IFD entry and old value in place,
            # then appends a larger replacement value.
            transaction.backup_range(tag.offset, 12)
            transaction.backup_range(tag.valueoffset, old_value_size)
            tag.overwrite(original_description + " with a longer replacement")
            tif.filehandle.flush()
            assert path.stat().st_size > transaction.original_size
            raise RuntimeError("stop")

    assert path.read_bytes() == original
    with tifffile.TiffFile(path) as tif:
        assert tif.pages[0].description == original_description

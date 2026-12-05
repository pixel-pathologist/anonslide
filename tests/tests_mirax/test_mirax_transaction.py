from __future__ import annotations

from pathlib import Path

import pytest

from anonslide.formats.mirax.transaction import MiraxMutationTransaction


def test_transaction_restores_modified_and_deleted_files(tmp_path: Path) -> None:
    modified = tmp_path / "data.dat"
    deleted = tmp_path / "slide.xml"
    modified.write_bytes(b"original bytes")
    deleted.write_text("original metadata")

    with (
        pytest.raises(RuntimeError, match="stop"),
        MiraxMutationTransaction(tmp_path) as transaction,
    ):
        transaction.backup_file(modified)
        transaction.backup_file(deleted)
        modified.write_bytes(b"changed and longer bytes")
        deleted.unlink()
        raise RuntimeError("stop")

    assert modified.read_bytes() == b"original bytes"
    assert deleted.read_text() == "original metadata"
    assert not list(tmp_path.glob(".anonslide-backup-*"))


def test_transaction_restores_original_length_after_append(tmp_path: Path) -> None:
    path = tmp_path / "data.dat"
    path.write_bytes(b"original")

    with (
        pytest.raises(RuntimeError),
        MiraxMutationTransaction(tmp_path) as transaction,
        path.open("ab") as file,
    ):
        transaction.backup_file(path)
        file.write(b" appended")
        raise RuntimeError

    assert path.read_bytes() == b"original"


def test_successful_transaction_keeps_changes_and_removes_backup(
    tmp_path: Path,
) -> None:
    path = tmp_path / "data.dat"
    path.write_bytes(b"original")

    with MiraxMutationTransaction(tmp_path) as transaction:
        transaction.backup_file(path)
        path.write_bytes(b"changed")

    assert path.read_bytes() == b"changed"
    assert not list(tmp_path.glob(".anonslide-backup-*"))


def test_duplicate_backups_are_registered_once(tmp_path: Path) -> None:
    path = tmp_path / "data.dat"
    path.write_bytes(b"original")

    with pytest.raises(RuntimeError), MiraxMutationTransaction(tmp_path) as transaction:
        transaction.backup_file(path)
        transaction.backup_file(path)
        path.write_bytes(b"first change")
        path.write_bytes(b"second change")
        raise RuntimeError

    assert path.read_bytes() == b"original"

from __future__ import annotations

from pathlib import Path

import pytest

from anonslide import cli
from anonslide.exceptions import SlideValidationError
from anonslide.models import AnonymizationResult


def test_cli_passes_ordered_labels_and_prints_only_new_path(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    captured = {}

    def fake_anonymize(**kwargs):
        captured.update(kwargs)
        return AnonymizationResult(slide_path=Path("Study_004.mrxs"), format="mrxs")

    monkeypatch.setattr(cli, "anonymize_slide", fake_anonymize)

    exit_code = cli.main(
        [
            "old.mrxs",
            "--new-name",
            "Study_004",
            "--label",
            "Case=Study_004",
            "--label",
            "Stain=H&E",
        ]
    )

    assert exit_code == 0
    assert captured == {
        "slide_path": "old.mrxs",
        "new_slide_name": "Study_004",
        "label_info": {"Case": "Study_004", "Stain": "H&E"},
    }
    assert capsys.readouterr().out == "Study_004.mrxs\n"


def test_cli_allows_an_empty_replacement_label(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        cli,
        "anonymize_slide",
        lambda **_kwargs: AnonymizationResult(Path("new.mrxs"), "mrxs"),
    )

    assert cli.main(["old.mrxs", "--new-name", "new"]) == 0


@pytest.mark.parametrize("label", ["missing-separator", "=value", "key="])
def test_cli_rejects_invalid_labels(
    label: str, capsys: pytest.CaptureFixture[str]
) -> None:
    exit_code = cli.main(["old.mrxs", "--new-name", "new", "--label", label])

    assert exit_code == 1
    assert "expected non-empty KEY=VALUE" in capsys.readouterr().err


def test_cli_returns_nonzero_for_processing_errors(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail(**_kwargs):
        raise SlideValidationError("invalid pseudonym")

    monkeypatch.setattr(cli, "anonymize_slide", fail)

    assert cli.main(["old.mrxs", "--new-name", "bad"]) == 1
    assert "invalid pseudonym" in capsys.readouterr().err


def test_cli_writes_result_warnings_to_stderr(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(
        cli,
        "anonymize_slide",
        lambda **_kwargs: AnonymizationResult(
            Path("new.mrxs"), "mrxs", warnings=("No composite was present",)
        ),
    )

    assert cli.main(["old.mrxs", "--new-name", "new"]) == 0
    captured = capsys.readouterr()
    assert captured.out == "new.mrxs\n"
    assert "No composite was present" in captured.err


def test_duplicate_label_keys_are_rejected(capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = cli.main(
        [
            "old.mrxs",
            "--new-name",
            "new",
            "--label",
            "Case=one",
            "--label",
            "Case=two",
        ]
    )

    assert exit_code == 1
    assert "Duplicate label key" in capsys.readouterr().err

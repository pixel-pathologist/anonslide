from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from anonslide import api
from anonslide.labels import LabelStyle


class FakeManager:
    slide_format = "mrxs"

    def __init__(self, path: Path) -> None:
        self.path = path
        self.kwargs = None

    def anonymize(self, **kwargs):
        self.kwargs = kwargs
        return SimpleNamespace(file_path=self.path.with_stem(kwargs["new_slide_name"]))


class FakeFactory:
    def __init__(self, format: str = "mrxs") -> None:
        self.format = format
        self.manager = None

    def create_manager(self, path: Path) -> FakeManager:
        self.manager = FakeManager(path)
        self.manager.slide_format = self.format
        return self.manager


def test_high_level_api_returns_result_and_passes_style(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    factory = FakeFactory()
    monkeypatch.setattr(api, "SlideManagerFactory", lambda: factory)
    style = LabelStyle(background_color="#ffffff")

    result = api.anonymize_slide(
        "old.mrxs",
        "Study_004",
        {"Case": "Study_004"},
        label_style=style,
    )

    assert result.slide_path == Path("Study_004.mrxs")
    assert result.format == "mrxs"
    assert factory.manager.kwargs == {
        "new_slide_name": "Study_004",
        "label_info": {"Case": "Study_004"},
        "label_style": style,
    }


def test_high_level_api_reports_svs_without_api_changes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    factory = FakeFactory(format="svs")
    monkeypatch.setattr(api, "SlideManagerFactory", lambda: factory)

    result = api.anonymize_slide("old.svs", "Study_004", {"Case": "Study_004"})

    assert result.slide_path == Path("Study_004.svs")
    assert result.format == "svs"


@pytest.mark.parametrize("label_info", [None, [], {"Case": 4}, {4: "Case"}])
def test_high_level_api_validates_label_dictionary(label_info) -> None:
    with pytest.raises(TypeError):
        api.anonymize_slide("slide.mrxs", "Study_004", label_info)

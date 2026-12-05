from __future__ import annotations

from pathlib import Path

import pytest

from anonslide.exceptions import UnsupportedSlideFormatError
from anonslide.managers import SlideManager, SlideManagerFactory


class DummyManager(SlideManager):
    slide_format = "dummy"
    aliases = ("example",)

    def __init__(self, path: Path) -> None:
        self.path = path

    def anonymize(self, *args, **kwargs):
        raise NotImplementedError


def test_factory_creates_injected_manager_from_suffix(tmp_path: Path) -> None:
    path = tmp_path / "slide.dummy"
    path.touch()
    factory = SlideManagerFactory([DummyManager])

    manager = factory.create_manager(path)

    assert isinstance(manager, DummyManager)
    assert manager.path == path


def test_factory_supports_aliases_and_format_normalization(tmp_path: Path) -> None:
    factory = SlideManagerFactory([DummyManager])

    manager = factory.create_manager(tmp_path / "slide.bin", format=".EXAMPLE")

    assert isinstance(manager, DummyManager)


def test_unsupported_format_has_clear_error(tmp_path: Path) -> None:
    factory = SlideManagerFactory([DummyManager])

    with pytest.raises(UnsupportedSlideFormatError, match="not supported"):
        factory.create_manager(tmp_path / "slide.unknown")


def test_registries_are_not_shared_between_factories() -> None:
    first = SlideManagerFactory([DummyManager])
    second = SlideManagerFactory([])

    assert "dummy" in first.implementations
    assert "dummy" not in second.implementations


def test_default_factory_registers_mirax_aliases() -> None:
    factory = SlideManagerFactory()

    assert factory.implementations["mrxs"] is factory.implementations["mirax"]

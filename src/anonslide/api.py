"""High-level programmer API."""

from __future__ import annotations

from pathlib import Path

from anonslide.labels import LabelStyle
from anonslide.managers import SlideManagerFactory
from anonslide.models import AnonymizationResult


def anonymize_slide(
    slide_path: str | Path,
    new_slide_name: str,
    label_info: dict[str, str],
    *,
    label_style: LabelStyle | None = None,
) -> AnonymizationResult:
    """Pseudonymize a supported slide in place.

    This operation is destructive. Keep an independent backup of the original
    slide before calling it. MIRAX XML sidecars are removed, while ``SLIDE_ID``
    and ``BARCODE_VALUE`` are retained according to the MIRAX policy.
    """
    if not isinstance(label_info, dict) or not all(
        isinstance(key, str) and isinstance(value, str)
        for key, value in label_info.items()
    ):
        raise TypeError("label_info must be a dictionary of string keys and values")
    if label_style is not None and not isinstance(label_style, LabelStyle):
        raise TypeError("label_style must be a LabelStyle or None")

    factory = SlideManagerFactory()
    manager = factory.create_manager(Path(slide_path))
    model = manager.anonymize(
        new_slide_name=new_slide_name,
        label_info=label_info,
        label_style=label_style,
    )
    return AnonymizationResult(
        slide_path=model.file_path,
        format=manager.slide_format,
        warnings=tuple(getattr(manager, "warnings", ())),
    )

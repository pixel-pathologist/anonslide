"""Validate and rename the core components of a MIRAX slide bundle."""

from __future__ import annotations

from pathlib import Path

from anonslide.exceptions import SlideCollisionError, SlideProcessingError
from anonslide.naming import path_exists as _path_exists
from anonslide.naming import validate_new_slide_name

from .mirax_slide_model import MiraxSlideModel


def destination_paths(slide: MiraxSlideModel, new_name: str) -> tuple[Path, Path, Path]:
    """Return destination directory, MRXS, and XML paths for a new stem."""
    parent = slide.parent_dir_path
    return parent / new_name, parent / f"{new_name}.mrxs", parent / f"{new_name}.xml"


def preflight_rename(slide: MiraxSlideModel, new_name: str) -> None:
    """Check sources and every destination before any slide bytes are changed."""
    validate_new_slide_name(new_name)
    new_subdir, new_mrxs, new_xml = destination_paths(slide, new_name)

    for source in (slide.file_path, slide.sub_dir_path):
        if not source.exists():
            raise SlideProcessingError(f"MIRAX slide component is missing: {source}")

    source_xml = slide.file_path.with_suffix(".xml")
    candidates = (
        (slide.sub_dir_path, new_subdir),
        (slide.file_path, new_mrxs),
        (source_xml, new_xml),
    )
    collisions = [
        destination
        for source, destination in candidates
        if source != destination and _path_exists(destination)
    ]
    if collisions:
        joined = ", ".join(str(path) for path in collisions)
        raise SlideCollisionError(
            f"Refusing to overwrite existing slide component(s): {joined}"
        )


def already_exists_files(
    parent_dir_path: Path, name_to_check: str, xml_exists: bool = True
) -> bool:
    """Return whether *any* destination component already exists."""
    subdir_path = parent_dir_path / name_to_check
    paths = [subdir_path, subdir_path.with_suffix(".mrxs")]
    if xml_exists:
        paths.append(subdir_path.with_suffix(".xml"))
    return any(_path_exists(path) for path in paths)


def rename_mrxs_files(slide: MiraxSlideModel, new_name: str) -> MiraxSlideModel:
    """Rename the data directory and MRXS stub, rolling back on failure.

    XML is intentionally not renamed. The high-level MIRAX workflow removes it
    because it can retain identifying metadata and is not required by viewers.
    """
    preflight_rename(slide, new_name)
    new_subdir, new_mrxs, _ = destination_paths(slide, new_name)
    operations = ((slide.sub_dir_path, new_subdir), (slide.file_path, new_mrxs))
    completed: list[tuple[Path, Path]] = []

    try:
        for source, destination in operations:
            if source != destination:
                source.rename(destination)
                completed.append((source, destination))
        return MiraxSlideModel(file_path=new_mrxs, vendor="MIRAX")
    except Exception as error:
        rollback_errors: list[Exception] = []
        for source, destination in reversed(completed):
            try:
                destination.rename(source)
            except OSError as rollback_error:  # pragma: no cover
                rollback_errors.append(rollback_error)
        if rollback_errors:
            raise SlideProcessingError(
                "MIRAX renaming failed and at least one rename could not be rolled back"
            ) from error
        raise

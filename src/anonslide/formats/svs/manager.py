"""High-level classic Aperio SVS pseudonymization workflow."""

from __future__ import annotations

import struct
from pathlib import Path

import tifffile
from openslide import OpenSlideError
from pydantic import ValidationError

from anonslide.exceptions import (
    SlideCollisionError,
    SlideProcessingError,
    SlideValidationError,
)
from anonslide.labels import LabelStyle
from anonslide.managers.slide_manager import SlideManager
from anonslide.naming import path_exists, validate_new_slide_name

from .model import SvsSlideModel
from .tiff_writer import (
    erase_original_associated_images,
    write_svs_pseudonym,
)
from .transaction import SvsMutationTransaction
from .verification import assert_original_identifiers_absent, verify_svs_write


class SvsSlideManager(SlideManager):
    """Destructively pseudonymize a validated classic Aperio SVS file."""

    slide_format = "svs"
    aliases = ("aperio",)

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.warnings: list[str] = []
        if self.path.suffix.lower() != ".svs":
            raise SlideValidationError("Aperio slides must have a .svs filename")
        try:
            self.model = SvsSlideModel(file_path=self.path, vendor="APERIO")
            if self.model.format != "aperio":
                raise SlideValidationError(
                    f"OpenSlide did not detect Aperio SVS: {self.path}"
                )
        except (ValidationError, ValueError, OSError, OpenSlideError) as error:
            raise SlideValidationError(
                f"Could not load Aperio SVS: {self.path}"
            ) from error

    def slide_info(self) -> SvsSlideModel:
        """Return the current validated model without printing identifiers."""
        return self.model

    def anonymize(
        self,
        new_slide_name: str,
        label_info: dict[str, str],
        *,
        label_style: LabelStyle | None = None,
    ) -> SvsSlideModel:
        """Pseudonymize this SVS in place and return its renamed model."""
        validate_new_slide_name(new_slide_name)
        if not isinstance(label_info, dict) or not all(
            isinstance(key, str) and isinstance(value, str)
            for key, value in label_info.items()
        ):
            raise TypeError("label_info must be a dictionary of string keys and values")
        if label_style is None:
            label_style = LabelStyle()
        elif not isinstance(label_style, LabelStyle):
            raise TypeError("label_style must be a LabelStyle or None")

        new_path = self.path.with_stem(new_slide_name)
        if new_path != self.path and path_exists(new_path):
            raise SlideCollisionError(
                f"Refusing to overwrite existing slide: {new_path}"
            )

        try:
            with SvsMutationTransaction(self.path) as transaction:
                result = write_svs_pseudonym(
                    self.path,
                    new_slide_name,
                    label_info,
                    label_style,
                    transaction,
                )
                verify_svs_write(self.path, result)
                erase_original_associated_images(result, transaction)
                verify_svs_write(self.path, result)
                assert_original_identifiers_absent(
                    self.path,
                    result.structure.original_filename,
                    result.structure.original_user,
                    new_slide_name,
                )
                self._rename_and_reload(new_path)
        except (tifffile.TiffFileError, struct.error, OpenSlideError) as error:
            raise SlideProcessingError(
                "Could not safely process the SVS file"
            ) from error
        return self.model

    def _rename_and_reload(self, new_path: Path) -> None:
        """Rename last and restore the old path if final validation fails."""
        if new_path == self.path:
            self.model = SvsSlideModel(file_path=self.path, vendor="APERIO")
            return
        self.path.rename(new_path)
        try:
            self.model = SvsSlideModel(file_path=new_path, vendor="APERIO")
            if self.model.format != "aperio":
                raise SlideProcessingError(
                    "The renamed SVS is not recognized by OpenSlide"
                )
        except Exception:
            try:
                new_path.rename(self.path)
            except OSError as rollback_error:
                raise SlideProcessingError(
                    "SVS renaming failed and the original filename could not be restored"
                ) from rollback_error
            raise

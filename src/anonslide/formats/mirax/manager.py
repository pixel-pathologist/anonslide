"""High-level MIRAX slide pseudonymization workflow."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

from openslide import OpenSlide, OpenSlideError
from PIL import Image
from pydantic import ValidationError

from anonslide.exceptions import SlideProcessingError, SlideValidationError
from anonslide.labels import LabelStyle, make_image_with_info
from anonslide.managers.slide_manager import SlideManager

from . import mirax_ini, mirax_renamer
from .mirax_composite import create_sanitized_composite
from .mirax_label_patcher import MiraxLabelPatcher
from .mirax_parser import MiraxSlideParser
from .mirax_slide_model import MiraxCompositeImage, MiraxSlideModel
from .transaction import MiraxMutationTransaction


class MiraxSlideManager(SlideManager):
    """Destructively pseudonymize a MIRAX bundle with rollback backups."""

    slide_format = "mrxs"
    aliases = ("mirax",)

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.warnings: list[str] = []
        if self.path.suffix.lower() != ".mrxs":
            raise SlideValidationError("MIRAX slides must have a .mrxs filename")
        try:
            self.model = MiraxSlideModel(file_path=self.path, vendor="MIRAX")
            if self.model.format != "mirax":
                raise SlideValidationError(
                    f"OpenSlide did not detect MIRAX: {self.path}"
                )
        except (ValidationError, ValueError, OSError) as error:
            raise SlideValidationError(
                f"Could not load MIRAX slide: {self.path}"
            ) from error

    def slide_info(self) -> MiraxSlideModel:
        """Return the current validated model without printing identifiers."""
        return self.model

    def anonymize(
        self,
        new_slide_name: str,
        label_info: dict[str, str],
        *,
        label_style: LabelStyle | None = None,
    ) -> MiraxSlideModel:
        """Pseudonymize this slide in place and return its renamed model."""
        self.warnings = []
        mirax_renamer.preflight_rename(self.model, new_slide_name)
        if not isinstance(label_info, dict) or not all(
            isinstance(key, str) and isinstance(value, str)
            for key, value in label_info.items()
        ):
            raise TypeError("label_info must be a dictionary of string keys and values")
        if label_style is None:
            label_style = LabelStyle()
        elif not isinstance(label_style, LabelStyle):
            raise TypeError("label_style must be a LabelStyle or None")

        with MiraxMutationTransaction(self.model.parent_dir_path) as transaction:
            with MiraxSlideParser(self.model) as parser:
                candidates, append_required = self._prepare_image_replacements(
                    parser, label_info, label_style
                )

                for kind in candidates:
                    transaction.backup_file(parser.get_associated_image(kind).dat_path)
                transaction.backup_file(parser.index_path)
                transaction.backup_file(self.model.slidedat_ini_path)
                xml_path = self.model.xml_file_path
                if xml_path is not None:
                    transaction.backup_file(xml_path)

                for kind, image_bytes in candidates.items():
                    patcher = MiraxLabelPatcher(parser, kind)
                    if append_required[kind]:
                        patcher.patch_append_repoint(image_bytes, wipe_original=True)
                    else:
                        patcher.patch_inplace(image_bytes)

            mirax_ini.update_slide_name(self.model.slidedat_ini_path, new_slide_name)
            expected_name = mirax_ini.sanitise(new_slide_name)
            if (
                mirax_ini.get_current_slide_name(self.model.slidedat_ini_path)
                != expected_name
            ):
                raise SlideProcessingError(
                    "Could not verify the updated MIRAX SLIDE_NAME"
                )

            self._verify_patched_images(candidates)
            self._verify_openslide()

            if xml_path is not None:
                xml_path.unlink()
            self.model = mirax_renamer.rename_mrxs_files(self.model, new_slide_name)

        return self.model

    def _prepare_image_replacements(
        self,
        parser: MiraxSlideParser,
        label_info: dict[str, str],
        label_style: LabelStyle,
    ) -> tuple[dict[str, bytes], dict[str, bool]]:
        """Render and validate every candidate before the first slide write."""
        candidates: dict[str, bytes] = {}
        append_required: dict[str, bool] = {}

        label_record = parser.get_associated_image("label")
        if label_record is not None:
            current_blob = parser.read_image_bytes("label")
            with Image.open(BytesIO(current_blob)) as current_image:
                current_image.load()
                image_format = current_image.format
                width, height = current_image.size
            replacement = make_image_with_info(
                width=width,
                height=height,
                info=label_info,
                style=label_style,
            )
            candidates["label"] = self._encode_image(replacement, image_format)
        else:
            self.warnings.append("No standalone MIRAX label record was present")

        composite_record = parser.get_associated_image("composite")
        if isinstance(composite_record, MiraxCompositeImage):
            region = composite_record.barcode_region
            replacement = make_image_with_info(
                width=region.width,
                height=region.height,
                info=label_info,
                style=label_style,
            )
            candidates["composite"] = create_sanitized_composite(parser, replacement)
        elif composite_record is not None:
            raise SlideProcessingError("MIRAX composite barcode metadata is incomplete")
        else:
            self.warnings.append("No MIRAX whole-slide composite record was present")

        for kind, image_bytes in candidates.items():
            patcher = MiraxLabelPatcher(parser, kind)
            append_required[kind] = patcher.validate_replacement(
                image_bytes, allow_append=True
            )
        return candidates, append_required

    @staticmethod
    def _encode_image(image: Image.Image, image_format: str | None) -> bytes:
        """Encode a replacement using the source associated-image format."""
        if image_format not in {"JPEG", "PNG"}:
            raise SlideProcessingError(
                f"Unsupported standalone label image format: {image_format!r}"
            )
        output = BytesIO()
        rgb_image = image.convert("RGB")
        if image_format == "JPEG":
            rgb_image.save(output, format="JPEG", quality=85, optimize=True)
        else:
            rgb_image.save(output, format="PNG", optimize=True)
        return output.getvalue()

    def _verify_patched_images(self, candidates: dict[str, bytes]) -> None:
        """Re-resolve each record and verify the candidate bytes were written."""
        with MiraxSlideParser(self.model) as parser:
            for kind, expected in candidates.items():
                actual = parser.read_image_bytes(kind)
                if not actual.startswith(expected):
                    raise SlideProcessingError(
                        f"Could not verify the patched MIRAX {kind} image"
                    )

    def _verify_openslide(self) -> None:
        """Open the mutated slide and load its associated-image mapping."""
        try:
            with OpenSlide(self.model.file_path) as slide:
                _ = slide.dimensions
                _ = slide.associated_images
        except (OSError, ValueError, OpenSlideError) as error:
            raise SlideProcessingError(
                "The patched MIRAX slide could not be reopened with OpenSlide"
            ) from error

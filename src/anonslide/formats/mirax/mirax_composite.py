"""Sanitize the barcode area of a MIRAX whole-slide composite image.

This module only reads records and creates new image bytes.  It never writes
to a slide.  A caller can persist the returned bytes with
``MiraxLabelPatcher(parser, "composite")`` after all other validation passes.

The supported MIRAX layout stores the composite barcode upside down relative
to the standalone SlideBarcode image.  Its INI rectangle has inclusive right
and bottom edges.  Both conventions were verified by comparing the two image
records without modifying the source slide.
"""

from io import BytesIO

from PIL import Image

from anonslide.exceptions import SlideProcessingError

from .mirax_parser import MiraxSlideParser
from .mirax_slide_model import MiraxBarcodeRegion, MiraxCompositeImage

_SUPPORTED_FORMATS = {"JPEG", "PNG"}
_COMPOSITE_BARCODE_ROTATION = 180


class MiraxCompositeError(SlideProcessingError):
    """Raised when a whole-slide composite cannot be sanitized safely."""


def create_sanitized_composite(
    slide: MiraxSlideParser, replacement_label: Image.Image
) -> bytes:
    """Return composite bytes with the declared barcode region replaced.

    The replacement must have the same dimensions as the declared barcode
    region.  It is rotated 180 degrees to match the composite's orientation.
    No slide files are modified.

    Args:
        slide: An open MIRAX parser.
        replacement_label: The sanitized, upright PIL label image.

    Returns:
        A complete JPEG or PNG image in the composite's original format.

    Raises:
        MiraxCompositeError: If the record is absent or its image/metadata are
            inconsistent or unsupported.
        MiraxParseError: If the underlying MIRAX records cannot be read.
    """
    info = slide.get_associated_image("composite")
    if info is None:
        raise MiraxCompositeError(
            "This slide has no 'composite' associated image to sanitize"
        )
    if not isinstance(info, MiraxCompositeImage):
        raise MiraxCompositeError(
            "The composite record does not contain its required barcode metadata"
        )

    image_bytes = slide.read_image_bytes("composite")
    return replace_barcode_region(
        image_bytes,
        info.barcode_region,
        replacement_label,
        image_format=info.image_format,
        expected_size=(info.declared_width, info.declared_height),
    )


def replace_barcode_region(
    image_bytes: bytes,
    barcode_region: MiraxBarcodeRegion,
    replacement_label: Image.Image,
    *,
    image_format: str | None = None,
    expected_size: tuple[int, int] | None = None,
) -> bytes:
    """Replace an inclusive barcode rectangle in complete JPEG/PNG bytes.

    Pixels outside the rectangle are not edited.  JPEG output necessarily
    undergoes lossy re-encoding, while PNG output preserves those outside
    pixels exactly.  Dimensions and the encoded image format are preserved.
    Metadata is not copied into the new image.

    The replacement is rotated 180 degrees and must exactly match the region;
    resizing is deliberately not implicit because it can hide metadata or
    geometry errors.  The source and replacement PIL images are not modified.
    """
    if not isinstance(replacement_label, Image.Image):
        raise TypeError("replacement_label must be a PIL Image")

    declared_format = image_format.upper() if image_format is not None else None
    if declared_format is not None and declared_format not in _SUPPORTED_FORMATS:
        raise MiraxCompositeError(
            f"Unsupported composite image format: {image_format!r}"
        )

    try:
        source = Image.open(BytesIO(image_bytes))
        source.load()
    except (Image.DecompressionBombError, OSError, SyntaxError, ValueError) as err:
        raise MiraxCompositeError(
            "The composite bytes are not a complete, decodable image"
        ) from err

    with source:
        actual_format = source.format
        if actual_format not in _SUPPORTED_FORMATS:
            raise MiraxCompositeError(
                f"Unsupported decoded composite image format: {actual_format!r}"
            )
        if declared_format is not None and actual_format != declared_format:
            raise MiraxCompositeError(
                "The decoded composite format does not match Slidedat.ini"
            )
        if expected_size is not None and source.size != expected_size:
            raise MiraxCompositeError(
                "The decoded composite dimensions do not match Slidedat.ini: "
                f"expected {expected_size}, got {source.size}"
            )
        _check_region_bounds(barcode_region, source.size)

        # rotate() returns a new image, leaving the caller's label untouched.
        oriented_label = replacement_label.rotate(
            _COMPOSITE_BARCODE_ROTATION, expand=True
        )
        region_size = (barcode_region.width, barcode_region.height)
        if oriented_label.size != region_size:
            raise MiraxCompositeError(
                "The replacement label dimensions must exactly match the "
                f"barcode region: expected {region_size}, got {oriented_label.size}"
            )

        # Palette images need conversion before an RGB replacement can be
        # pasted without accidentally reinterpreting palette indices.  MIRAX
        # composites are normally RGB, which also permits JPEG 'keep' encoding.
        if source.mode == "P":
            working_image = source.convert(
                "RGBA" if "transparency" in source.info else "RGB"
            )
        else:
            working_image = source

        converted_label = oriented_label.convert(working_image.mode)
        # No mask: every pixel in the declared region, including alpha where
        # present, comes from the replacement rather than the original image.
        working_image.paste(converted_label, (barcode_region.left, barcode_region.top))

        save_options: dict[str, object] = {}
        if actual_format == "JPEG":
            if working_image is source:
                # Retain the source quantization tables and chroma subsampling.
                # The scan still needs full lossy re-encoding after pixel edits.
                save_options = {"quality": "keep", "subsampling": "keep"}
            else:
                save_options = {"quality": 95}

        output = BytesIO()
        try:
            working_image.save(output, format=actual_format, **save_options)
        except (OSError, ValueError) as err:
            raise MiraxCompositeError(
                f"Could not encode the sanitized composite as {actual_format}"
            ) from err

    return output.getvalue()


def _check_region_bounds(
    region: MiraxBarcodeRegion, image_size: tuple[int, int]
) -> None:
    width, height = image_size
    if region.right >= width or region.bottom >= height:
        raise MiraxCompositeError(
            "The declared barcode region extends beyond the composite image: "
            f"region {region.as_pil_box()}, image size {image_size}"
        )


__all__ = [
    "MiraxCompositeError",
    "create_sanitized_composite",
    "replace_barcode_region",
]

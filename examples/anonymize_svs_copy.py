"""Copy the public CMU-2 SVS sample and pseudonymize the copy.

Run from the repository root:

    uv run python examples/anonymize_svs_copy.py

Choose another output directory if the default already exists:

    uv run python examples/anonymize_svs_copy.py --output-dir /tmp/svs-demo

The original slide is never edited. Open the printed .svs path in QuPath and
inspect replacement-label.png and blank-macro.png yourself.
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

import tifffile
from openslide import OpenSlide

from anonslide import anonymize_slide

DEFAULT_SOURCE = Path("WSI/SVS/CMU-2.svs")
DEFAULT_OUTPUT = Path("anonslide-svs-demo")
NEW_NAME = "STUDY_SVS_2"


def aperio_field(description: str, key: str) -> str:
    """Read one Aperio field for this small verification example."""
    for segment in description.split("|"):
        field, separator, value = segment.partition("=")
        if separator and field.strip() == key:
            return value.strip()
    raise KeyError(key)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    source = args.source.resolve()
    output = args.output_dir.resolve()
    if output.exists():
        raise FileExistsError(
            f"Refusing to overwrite existing output directory: {output}"
        )
    output.mkdir(parents=True)

    copied_slide = output / source.name
    shutil.copy2(source, copied_slide)
    with OpenSlide(copied_slide) as slide:
        original_dimensions = slide.dimensions

    result = anonymize_slide(
        slide_path=copied_slide,
        new_slide_name=NEW_NAME,
        label_info={"Case": "STUDY_SVS", "Block": "2", "Stain": "H&E"},
    )

    assert result.format == "svs"
    assert result.slide_path == output / f"{NEW_NAME}.svs"
    assert result.slide_path.is_file()

    with tifffile.TiffFile(result.slide_path) as tif:
        for index in (0, 1):
            description = tif.pages[index].description
            assert aperio_field(description, "Filename") == NEW_NAME
            assert aperio_field(description, "User") == ""

    with OpenSlide(result.slide_path) as slide:
        assert slide.dimensions == original_dimensions
        slide.associated_images["label"].save(output / "replacement-label.png")
        macro = slide.associated_images["macro"].convert("RGB")
        assert all(channel == (255, 255) for channel in macro.getextrema())
        macro.save(output / "blank-macro.png")

    print(f"Anonymized slide: {result.slide_path}")
    print(f"Replacement label: {output / 'replacement-label.png'}")
    print(f"Blank macro: {output / 'blank-macro.png'}")
    print("Open the anonymized .svs file in QuPath to verify it yourself.")


if __name__ == "__main__":
    main()

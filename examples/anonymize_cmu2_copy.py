"""Copy the public CMU-2 MIRAX sample and pseudonymize the copy.

Run from the repository root:

    uv run python examples/anonymize_cmu2_copy.py

Choose another output directory if the default already exists:

    uv run python examples/anonymize_cmu2_copy.py --output-dir /tmp/cmu2-demo

The original slide is never edited. Open the printed .mrxs path in QuPath and
inspect replacement-label.png to check the generated label yourself.
"""

from __future__ import annotations

import argparse
import shutil
from configparser import RawConfigParser
from pathlib import Path

from openslide import OpenSlide

from anonslide import anonymize_slide

DEFAULT_SOURCE = Path("WSI/CMU-2/CMU-2.mrxs")
DEFAULT_OUTPUT = Path("anonslide-cmu2-demo")
NEW_NAME = "STUDY_CMU_2"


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
    shutil.copytree(source.with_suffix(""), copied_slide.with_suffix(""))
    source_xml = source.with_suffix(".xml")
    if source_xml.exists():
        shutil.copy2(source_xml, copied_slide.with_suffix(".xml"))

    with OpenSlide(copied_slide) as slide:
        original_dimensions = slide.dimensions

    result = anonymize_slide(
        slide_path=copied_slide,
        new_slide_name=NEW_NAME,
        label_info={"Case": "STUDY_CMU", "Block": "2", "Stain": "H&E"},
    )

    assert result.slide_path == output / f"{NEW_NAME}.mrxs"
    assert result.slide_path.is_file()
    assert result.slide_path.with_suffix("").is_dir()
    assert not result.slide_path.with_suffix(".xml").exists()

    ini_path = result.slide_path.with_suffix("") / "Slidedat.ini"
    config = RawConfigParser()
    config.optionxform = str
    with ini_path.open(encoding="utf-8-sig") as ini_file:
        config.read_file(ini_file)
    assert config["GENERAL"]["SLIDE_NAME"] == NEW_NAME

    with OpenSlide(result.slide_path) as slide:
        assert slide.dimensions == original_dimensions
        label = slide.associated_images.get("label")
        if label is not None:
            label.save(output / "replacement-label.png")

    print(f"Anonymized slide: {result.slide_path}")
    print(f"Replacement label: {output / 'replacement-label.png'}")
    for warning in result.warnings:
        print(f"Warning: {warning}")
    print("Open the anonymized .mrxs file in QuPath to verify it yourself.")


if __name__ == "__main__":
    main()

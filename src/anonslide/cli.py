"""Command-line interface for anonslide."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from importlib.metadata import PackageNotFoundError, version

from anonslide.api import anonymize_slide
from anonslide.exceptions import AnonslideError


def _package_version() -> str:
    try:
        return version("anonslide")
    except PackageNotFoundError:
        return "unknown"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="anonslide",
        description="Pseudonymize a supported whole-slide image in place.",
        epilog=(
            "WARNING: this modifies the slide destructively, including format-specific "
            "metadata and associated images. Keep an independent backup. "
            "Repeat --label to add rows."
        ),
    )
    parser.add_argument("slide_path", help="path to a supported whole-slide image")
    parser.add_argument(
        "--new-name", required=True, help="new filename stem and SLIDE_NAME pseudonym"
    )
    parser.add_argument(
        "--label",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="label row; repeat in the desired top-to-bottom order",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {_package_version()}"
    )
    return parser


def _parse_labels(items: list[str]) -> dict[str, str]:
    labels: dict[str, str] = {}
    for item in items:
        key, separator, value = item.partition("=")
        if not separator or not key.strip() or not value.strip():
            raise ValueError(f"Invalid --label {item!r}; expected non-empty KEY=VALUE")
        key = key.strip()
        if key in labels:
            raise ValueError(f"Duplicate label key: {key}")
        labels[key] = value.strip()
    return labels


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    arguments = parser.parse_args(argv)
    try:
        labels = _parse_labels(arguments.label)
        result = anonymize_slide(
            slide_path=arguments.slide_path,
            new_slide_name=arguments.new_name,
            label_info=labels,
        )
    except (AnonslideError, OSError, ValueError) as error:
        print(f"anonslide: error: {error}", file=sys.stderr)
        return 1

    for warning in result.warnings:
        print(f"anonslide: warning: {warning}", file=sys.stderr)
    print(result.slide_path)
    return 0

# anonslide

**Beta software for MIRAX whole-slide image pseudonymization.**

Anonslide changes identifying slide filenames, the MIRAX slide name, and label imagery without rescanning or re-exporting the diagnostic image pyramid. It provides a small Python API, an extensible label renderer, and a command-line interface.

> **Destructive operation:** anonslide modifies the supplied slide **in place** and removes its optional XML sidecar. Keep an independent backup of the original slide. Test the processed copy in your viewer and follow your institution's de-identification procedure before transferring it.

## Supported software and formats

- Python 3.12 or later
- MIRAX `.mrxs` slides with their matching data directory
- Other WSI formats are not supported in this beta

## Installation

```bash
python -m pip install anonslide
```

Or add it to a uv project:

```bash
uv add anonslide
```

## Python quickstart

```python
from anonslide import anonymize_slide

result = anonymize_slide(
    slide_path="original-slide.mrxs",
    new_slide_name="STUDY_004_A1",
    label_info={
        "Case": "STUDY_004",
        "Block": "A1",
        "Stain": "H&E",
    },
)

print(result.slide_path)  # STUDY_004_A1.mrxs
```

The dictionary order determines the top-to-bottom label row order. The caller supplies all pseudonyms; anonslide does not create or retain an identity mapping.

The new name must contain 1-128 ASCII letters, numbers, spaces, underscores, or hyphens, and must start with a letter or number. Do not include a file extension.

### Custom label styling

```python
from anonslide import LabelStyle, anonymize_slide

style = LabelStyle(
    font_path="/path/to/AnotherFont.ttf",
    font_size=54,
    background_color="#ffffff",
    text_color="#202020",
    key_color="#005a9c",
    border_color="#005a9c",
)

result = anonymize_slide(
    slide_path="original-slide.mrxs",
    new_slide_name="STUDY_004_A1",
    label_info={"Case": "STUDY_004", "Block": "A1"},
    label_style=style,
)
```

Omit `font_path` to use the font packaged with anonslide. Colors accept PicTex-compatible named colors and hexadecimal values. `font_size` is a maximum: anonslide reduces it when needed to fit the label dimensions and raises an error rather than silently clipping text that still cannot fit. Font, color, and layout validation occurs before slide mutation.

## Command line

```bash
anonslide original-slide.mrxs \
  --new-name STUDY_004_A1 \
  --label Case=STUDY_004 \
  --label Block=A1 \
  --label Stain=H\&E
```

Repeat `--label` in the desired row order. Quote values containing spaces or shell-special characters. If no `--label` is supplied, the replacement label is blank.

On success, the command prints only the new slide path. Errors go to stderr and produce a nonzero exit status.

```bash
anonslide --help
anonslide --version
```

## Runnable CMU-2 example

If you have the public CMU-2 MIRAX sample at `WSI/CMU-2/CMU-2.mrxs`, this example copies it and pseudonymizes only the copy:

```bash
uv run python examples/anonymize_cmu2_copy.py
```

It writes `anonslide-cmu2-demo/STUDY_CMU_2.mrxs`, checks the renamed bundle and `SLIDE_NAME`, compares OpenSlide dimensions, and exports `replacement-label.png` for visual inspection. The output directory is ignored by Git and the script refuses to overwrite an existing demo. Use `--output-dir` to choose another location.

## What MIRAX pseudonymization does

| Component | Behavior |
| --- | --- |
| `.mrxs` file and matching data directory | Renamed to the supplied pseudonym |
| `Slidedat.ini` `SLIDE_NAME` | Replaced with an uppercase, underscore-separated pseudonym |
| Standalone label image | Replaced with the generated label at the original dimensions |
| Label/barcode region in `ScanDataLayer_WholeSlide` | Replaced with the generated label while retaining the surrounding composite |
| Optional `.xml` sidecar | Removed because it can retain original metadata and is not required by viewers |
| `SLIDE_ID` | **Retained intentionally** as internal numeric metadata |
| `BARCODE_VALUE` | **Retained** because it stores stain type in the supported workflow |
| Other acquisition metadata | Retained unless explicitly listed above |
| Diagnostic pyramid | Not re-exported or re-scanned |

Only the standalone label and declared composite label region are edited in the current implementation. Other associated images should still be inspected for your scanner and workflow. Anonslide does not perform general OCR or guarantee removal of every possible direct or indirect identifier.

The original INI line endings, BOM, comments, and unrelated fields are preserved when changing `SLIDE_NAME`. Destination collisions and invalid names are rejected before mutation. Temporary recovery copies are used to restore changed files if processing fails; they are not a substitute for your independent backup.

## Privacy and compatibility limitations

- This is pseudonymization software, not a guarantee of legal or regulatory anonymization.
- Retained numeric IDs, acquisition metadata, tissue appearance, and other technical metadata may permit linkage.
- Overwriting file bytes does not guarantee secure physical erasure from SSDs, snapshots, journals, backups, or copy-on-write filesystems.
- MIRAX layouts vary. Unsupported or inconsistent structures should cause an error rather than silent partial processing.
- Verify both the standalone label and whole-slide composite, reopen the result in OpenSlide and your clinical/research viewer, and inspect any sidecars before transfer.
- Do not open or modify the only copy of an original research slide.

## Development

```bash
uv sync
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv build
```

Portable tests use temporary files. Opt-in MIRAX integration tests require a local slide:

```bash
ANONSLIDE_TEST_MRXS=/path/to/slide.mrxs uv run pytest -m integration
```

Mutation tests copy the slide to a temporary directory first. Never point a mutation test at an original slide. See `AGENTS.md` for architecture, privacy, testing, and branching rules.

## License

Anonslide is available under the MIT License. The bundled JetBrains Mono Nerd Font remains under the SIL Open Font License 1.1; see `THIRD_PARTY_NOTICES.md` and the included `OFL.txt`.

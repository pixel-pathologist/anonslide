# Anonslide contributor guide

## Project purpose

Anonslide is a Python library and CLI for pseudonymizing whole-slide images without rescanning them. MIRAX (`.mrxs`) is the only supported format in the initial beta.

The primary user is a programmer or researcher who should not need to understand vendor-specific file structures. Advanced users may extend format managers and label rendering.

## Development workflow

- Use uv for environments, dependencies, builds, and publishing.
- Support Python 3.12 and later.
- Use pytest for tests and Ruff for formatting and linting.
- Never commit directly to `main`. Work on a feature or release branch created from `main` or an agreed staging branch.
- Keep packaging, privacy fixes, API work, CLI work, tests, and documentation in focused commits.
- Merge only after verification and maintainer approval.
- Never commit real identifying WSI data, identity mappings, credentials, or PyPI tokens.

Common commands:

```bash
uv sync
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv build
```

## Public API

The basic programmer workflow is:

```python
from anonslide import anonymize_slide

result = anonymize_slide(
    slide_path="slide.mrxs",
    new_slide_name="STUDY_004_A1",
    label_info={"Case": "STUDY_004", "Block": "A1", "Stain": "H&E"},
)
```

The high-level function must:

- Accept `str | Path` paths and caller-supplied pseudonyms.
- Use `label_info` iteration order for label rows.
- Return a result object rather than reporting success only through printing.
- Raise documented exceptions on failure.
- Hide format detection and format-specific implementation details.
- Never persist an original-to-pseudonym mapping.

Only stable public API, result, style, and exception exports belong at the package root. Internal modules are not covered by the same compatibility promise.

## Architecture

- `anonslide.api`: user-facing orchestration.
- `anonslide.cli`: argument parsing and console behavior only.
- `anonslide.managers`: manager abstraction and registry/factory; this is the future dependency-injection boundary.
- `anonslide.formats.mirax`: MIRAX parsing, metadata, associated-image processing, and bundle renaming.
- `anonslide.labels`: label rendering and immutable style configuration.
- `anonslide.models`: shared models, results, and exceptions where appropriate.

Format-specific details must not leak into the basic public workflow. Preserve the manager abstraction when adding formats.

## Destructive-operation safety

In-place modification is the documented default. Documentation must advise users to retain an independent original backup.

- Perform all possible validation before the first mutation.
- Reject invalid names and every destination collision. Never silently overwrite an existing slide component.
- Do not swallow validation, parsing, or write exceptions.
- Do not report success after a partial failure.
- Stage changes and restore them on failure where practical, especially multi-file renames and XML removal.
- Preserve diagnostic tissue data.
- Do not claim that overwriting a file guarantees secure physical erasure from SSDs, copy-on-write filesystems, journals, snapshots, or backups.
- Never run mutation routines against original research slides. Tests and manual verification must use temporary copies.

## MIRAX privacy policy

For the supported MIRAX workflow:

- Rename the `.mrxs` file and associated data directory consistently.
- Replace `Slidedat.ini` `SLIDE_NAME` with the pseudonym.
- Leave `SLIDE_ID` unchanged intentionally and document it as retained internal metadata.
- Leave `BARCODE_VALUE` unchanged by default because it stores stain type in the supported workflow.
- Remove the optional external XML from the anonymized slide rather than merely renaming it.
- Replace the standalone label image.
- Replace or redact the corresponding identifying region in `ScanDataLayer_WholeSlide` without altering diagnostic tissue imagery.
- Inspect other associated images for identifying content. If an expected identifying image or region cannot be processed safely, fail clearly rather than silently claiming success.
- Never limit privacy verification to the standalone label.
- Do not print original slide names, identifiers, metadata dumps, or label contents during normal library operation.

## Aperio SVS privacy policy

For classic Aperio SVS layouts explicitly supported by the parser:

- Rename the single `.svs` file consistently with the pseudonym.
- Replace the Aperio `Filename` value in both base and thumbnail `ImageDescription` tags, omitting the `.svs` extension.
- Clear the `User` value while retaining the field. Retain `ImageID`, acquisition timestamps, scanner identifiers, geometry, optical metadata, and ICC data intentionally.
- Replace the standalone label using the shared label engine.
- Replace macro pixels with a blank RGB image at the original dimensions. The replacement standalone label carries the pseudonymous details.
- Preserve thumbnail pixels and every diagnostic compressed tile extent byte-for-byte.
- Reject unknown Aperio metadata fields, malformed offsets, unsupported associated-image layouts, and BigTIFF before the first mutation.
- Append replacement metadata and uncompressed RGB associated-image strips, then repoint only the relevant TIFF entries. Zero old identifying extents after verification.
- Use a sparse undo journal for overwritten ranges and truncate appended bytes on rollback. Rename only after content verification.
- Verify with fresh TIFF readers, OpenSlide, and QuPath on temporary copies. ImageScope compatibility is unverified.

## Label extensibility

Label styling uses an immutable `LabelStyle`. It supports a caller-provided font path, font size, and background, text, key, and border colors while preserving the original defaults.

- Package the default font and load it using `importlib.resources`.
- Validate fonts, sizes, colors, and layout before modifying a slide.
- Treat `font_size` as a maximum and reduce it to fit the available label dimensions. Never silently clip pseudonyms or other text; raise an error if the content cannot fit readably.
- Keep styling independent of MIRAX parsing and patching.
- Python API styling is part of the beta; extra CLI styling options are optional.

## Testing

- Portable tests must not depend on absolute local paths or untracked `WSI/` data.
- Keep real-slide integration tests separate from the default portable suite.
- Always copy integration fixtures into temporary directories before mutation.
- Test collisions, invalid names, INI updates, XML removal, label patching, composite processing, and failure paths.
- A successful function return is not sufficient verification: inspect output files and images.
- Avoid fragile whole-image snapshots unless they test a stable rendering contract.

## Definition of done

- Ruff and the portable pytest suite pass.
- The built wheel contains all modules and package resources.
- The wheel installs into clean Python 3.12 and 3.14 environments.
- `anonslide --help` works from the installed wheel.
- A temporary MIRAX copy completes the workflow and opens in OpenSlide.
- The standalone label and whole-slide composite no longer contain the original readable identifier.
- XML is absent and retained metadata follows the policy above.
- README examples and limitations match actual behavior.
- QuPath compatibility is checked manually when available.

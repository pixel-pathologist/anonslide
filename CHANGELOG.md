# Changelog

## 0.2.0b1 — 2026-12-06

- Added classic Aperio SVS support through the unchanged `anonymize_slide()` API and CLI.
- Added Aperio `Filename` replacement and `User` clearing in base and thumbnail metadata.
- Added standalone label replacement and blank macro replacement using uncompressed RGB strips.
- Preserved diagnostic pyramid compressed extents byte-for-byte.
- Added sparse rollback, strict layout validation, and SVS integration tests on both OpenSlide CMU samples.

## 0.1.0b1 — 2026-12-05

- Initial MIRAX beta with a high-level Python API and CLI.
- Added MIRAX filename and `SLIDE_NAME` pseudonymization, standalone and whole-slide composite label replacement, configurable label styling, and rollback support.

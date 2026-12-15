# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- `cartouche convert`: PDF (or DOCX/ODT via LibreOffice) → MapInfo MIF/MID sheets and
  georeferenced raster TAB files, with optional PNG previews.
- Page stitching: tables broken by page breaks are joined without a seam.
- "Table continued" parts are attached to the right of the table, row by row.
- Splitting a document into objects by a title rule (`--split-by`, `--header-start`).
- Diagram blocks found by bold "Схема …"/"Scheme …" captions, laid out in a grid.
- Font family, bold and italic are kept from the PDF.
- Synthetic test document (`tests/fixtures`) reproducing real-world quirks.
- Package skeleton, CLI with `inspect` and `doctor` commands.
- LibreOffice discovery on Windows, macOS and Linux for optional `.docx`/`.odt` input.
- CI: lint and tests on Windows, macOS and Linux.

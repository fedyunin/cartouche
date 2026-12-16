# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- MapInfo workspace (`.wor`) per object, experimental: imports the MIF files once, opens
  a map window per sheet (pictures included) and a boundary window with labelled points,
  and a classic layout per sheet with the map framed at the project scale.
  `--no-workspace`, `[output] workspace`.
- Boundary and corner-point layers from a coordinates table: MIF/MID (WGS 84) for MapInfo,
  GeoPackage with default styles and point labels for QGIS. Decimal degrees, DMS and
  "lat, lon" columns; a point given in two formats is cross-checked; area and perimeter
  on the WGS 84 ellipsoid. `--no-boundaries`, `[geo] boundaries`.
- QGIS target (`-t qgis`): print layout templates (`.qpt`) with native fixed tables —
  merged cells, column widths, row heights, fonts, alignment — plus caption labels and
  embedded scheme pictures. Checked by loading the templates in QGIS 4.2.
- Table structure recovered from ruling lines (rows, columns, merged cells); text wrapped
  by Word is turned back into paragraphs for tables that wrap text themselves.
- Project settings in `cartouche.toml` (`cartouche init` writes a template); found next to
  the input or in the current folder, command-line options override it.
- Caption clean-up: stray leading punctuation, optional removal of "Таблица N." numbers,
  user `replace`/`drop` rules.
- `--line-width`, `--drop-table-numbers`, `scheme_columns` setting.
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

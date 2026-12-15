# Cartouche

[![CI](https://github.com/fedyunin/cartouche/actions/workflows/ci.yml/badge.svg)](https://github.com/fedyunin/cartouche/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

[Русская версия](README.ru.md)

**Cartouche** turns the tables, text blocks and diagrams of a Word document into
**vector** map elements for GIS: MapInfo (MIF/MID, georeferenced rasters, workspaces)
and QGIS (layout templates, SVG, GeoPackage). Legends and explanatory tables stay sharp
at any zoom and print scale, with no screenshots.

> In cartography, a *cartouche* is the framed block on a map that holds its title,
> legend and notes.

> **Status: early development.** The prototype pipeline works on real projects; it is
> being turned into this package. The CLI currently has diagnostic commands only.

## Why

Putting a table from a report onto a map usually means a screenshot. GIS viewers scale
rasters down with nearest-neighbour sampling, so thin table lines vanish and text turns
pale and ragged, even at 600 dpi. MapInfo's browser frame can't do merged cells or
multi-row headers; ArcGIS Pro's table frame is built from attributes and doesn't format cells.

Cartouche takes the laid-out document as a PDF, reads its real vector geometry (every
table line and every line of text with exact coordinates) and writes it in GIS-native
formats, in true scale.

## How it works

1. **Input:** a PDF exported from Word or LibreOffice (*File → Export as PDF*).
   No external software required. A `.docx`/`.odt` can also be passed directly if
   LibreOffice is installed.
2. **Extract:** table lines, text runs (font, size, bold), images.
3. **Assemble:** stitch tables split across pages, merge "table continued" parts,
   group blocks (tables, diagrams, text) and split the document into objects by heading rules.
4. **Lay out** sheets: tables in a column, diagrams in a grid.
5. **Write:** one internal model, several targets.

| Target | Output | Status |
|---|---|---|
| MapInfo | MIF/MID (lines + text objects), raster `.TAB`, `.WOR` | planned (prototype works) |
| QGIS | `.qpt` layout template with native manual tables (merged cells, QGIS 3.40+) | planned |
| Any | SVG, DXF | planned |
| GIS layers | boundary polygon + corner points from a coordinates table (MIF, GeoPackage) | planned |

Scale: 1 pt of the sheet = 3.5278 m, so at a 1:10 000 map frame the table prints at its
original size. Change the frame scale to make it larger or smaller; sharpness is kept.

## Installation

Requires Python 3.11+. Works on Windows, macOS and Linux. MapInfo itself is Windows-only,
but the generated files open anywhere.

```bash
pip install git+https://github.com/fedyunin/cartouche
```

Standalone builds for Windows/macOS/Linux will be published on the
[Releases](https://github.com/fedyunin/cartouche/releases) page.

## Usage

```bash
cartouche doctor              # check the environment
cartouche inspect report.pdf  # pages, table lines, images, fonts
```

Planned:

```bash
cartouche report.pdf -o out/ --target mapinfo --target qgis --scale 10000 \
    --split-by "NURSERY «(.+?)»"
```

## Roadmap

- [ ] PDF → MIF/MID for MapInfo (port the prototype)
- [ ] Page stitching and "table continued" merging
- [ ] Project config (TOML): split rule, fonts, scale, gaps, grid
- [ ] SVG writer
- [ ] QGIS `.qpt` with native manual tables
- [ ] Boundary and corner-point layers from a coordinates table
- [ ] MapInfo `.WOR` with layout frames at the right scale
- [ ] DXF writer
- [ ] Interface in English, Russian and Kazakh
- [ ] GUI with preview
- [ ] Standalone builds via GitHub Actions

## Development

```bash
git clone https://github.com/fedyunin/cartouche
cd cartouche
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest
ruff check . && ruff format --check .
```

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)

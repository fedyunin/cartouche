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

> **Status: early development.** PDF → MapInfo (MIF/MID + raster TAB) and
> PDF → QGIS layout templates (`.qpt`) and boundary layers from coordinate tables work.
> SVG, DXF and a GUI are on the roadmap.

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
| MapInfo | MIF/MID (lines + text objects), raster `.TAB` | **works** |
| MapInfo | `.WOR` workspace with layout frames | experimental |
| QGIS | `.qpt` layout template with native fixed tables (merged cells, QGIS 3.40+) | **works** |
| Any | SVG, DXF | planned |
| GIS layers | boundary polygon + corner points from a coordinates table (MIF, GeoPackage) | **works** |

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

Export the report from Word or LibreOffice to PDF, then:

```bash
cartouche convert report.pdf -o out/ --preview
```

Split a report into objects (one output folder each) by a title rule. Group 1 of the
regular expression names the object; `--header-start` marks where the next title page
begins, so it doesn't end up on the sheets:

```bash
cartouche convert report.pdf -o out/ \
    --split-by "NURSERY «(.+?)»" --header-start "WORKING PROJECT"
```

For each object you get:

```
out/<object>/
  <object>_1_tables.mif/.mid       all tables and text blocks, in a column
  <object>_2_schemes.mif/.mid      diagrams in a grid (caption, picture, notes)
  <object>_2_schemes_img01.png/.tab  pictures, georeferenced in the same coordinates
  <object>_boundary.mif/.mid       boundary polygon (WGS 84), when there is a coordinates table
  <object>_points.mif/.mid         its corner points with their numbers
  <object>_boundary.gpkg           the same for QGIS: layers boundary and points (-t qgis)
  <object>.wor                     MapInfo workspace: map windows and layouts, ready to print
  *_preview.png                    with --preview (needs `pip install cartouche[preview]`)
```

In MapInfo: *File → Open Workspace* and pick `<object>.wor` (experimental). It imports
the `.mif` files into tables (only the first time, so later edits are kept), opens a map
window per sheet with its pictures, a window with the boundary and labelled points, and
a layout per sheet with the map in a frame at 1:10 000 (or your `--scale`). By hand:
*Table → Import* the `.mif`, open the `.tab` rasters in the same map window, then put the
window on a layout frame at that scale. `--no-workspace` skips the `.wor`.

What the converter handles:

- tables broken by page breaks are stitched back together;
- a "table continued" part is attached to the right, row by row;
- table cells are never glued together, even when the text touches;
- diagrams are found by their bold caption ("Схема …" / "Scheme …");
- fonts are kept (Times New Roman, Arial, Calibri…), bold and italic too; `--font` overrides.

### QGIS

```bash
cartouche convert report.pdf -o out/ -t qgis            # QGIS only
cartouche convert report.pdf -o out/ -t qgis -t mapinfo # both
```

Every sheet becomes a print layout template, `<object>_1_tables.qpt` and so on. In QGIS:
*Project → New Print Layout*, then *Layout → Add Items from Template…* and pick the `.qpt`
(or create the layout from the template in the *Layout Manager*).

Tables arrive as native **fixed tables**: double-click one to edit cells, merge or split
them, change fonts. Exported to PDF they stay vector. The table structure (rows, columns,
merged cells) is recovered from the table lines; text wrapped by Word is turned back into
paragraphs, so QGIS wraps it to the column width itself. Captions and notes become labels,
scheme pictures are embedded in the template. Merged cells need QGIS 3.40 or newer.

### Boundary and corner points

When an object has a table of corner-point coordinates, Cartouche also writes the site
boundary and its points as real map layers in WGS 84 (EPSG:4326): MIF/MID for MapInfo,
a GeoPackage for QGIS. The table is recognised by its headers ("Широта"/"Latitude",
"Долгота"/"Longitude", a "lat, lon" column) and accepts decimal degrees (with a dot or
a comma) and degrees-minutes-seconds. When the table gives a point in both formats, they
are compared and differences reported — usually typos in the document. The boundary
carries its area (ha) and perimeter (m), measured on the WGS 84 ellipsoid; the console
shows them too, handy for checking against the area in the report. In QGIS the layers
open styled, with the point numbers labelled. Turn it off with `--no-boundaries` or
`[geo] boundaries = false`.

### Project settings

Keep the rules for a project in `cartouche.toml` instead of typing them each time:

```bash
cartouche init            # writes cartouche.toml with every setting, commented
```

```toml
[split]
title = 'NURSERY «(.+?)»'
end = 'WORKING PROJECT'

[style]
scale = 10000
font = 'Arial'

[cleanup]
caption_numbers = 'drop'   # "Table 8. Soil legend" -> "Soil legend"
drop = ['^Draft$']
replace = [ { find = '\s+ha$', with = ', ha' } ]
```

`convert` picks up `cartouche.toml` next to the input file or in the current folder
(`-c` gives another file, `--no-config` ignores it). Command-line options win over the file.

Word leftovers are cleaned from captions by default: a caption whose number was deleted
by hand (". Soil legend") loses the stray dot. Text inside table cells is left as is.

Other commands:

```bash
cartouche inspect report.pdf  # pages, table lines, images, fonts
cartouche doctor              # check the environment
```

## Roadmap

- [x] PDF → MIF/MID for MapInfo, raster TAB for pictures
- [x] Page stitching and "table continued" merging
- [x] Clean-up of Word leftovers in captions, user replace/drop rules
- [x] Project config (`cartouche.toml`): split rule, fonts, scale, gaps, grid, cleanup
- [ ] SVG writer
- [x] QGIS `.qpt` with native fixed tables
- [x] Boundary and corner-point layers from a coordinates table
- [ ] MapInfo `.WOR` with layout frames at the right scale (written, testing in MapInfo)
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

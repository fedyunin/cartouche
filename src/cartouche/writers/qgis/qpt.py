"""Write a sheet as a QGIS print layout template (.qpt).

Tables become native fixed tables (``QgsLayoutItemManualTable``) with merged cells, column
widths, row heights, fonts and alignment, so they stay editable in QGIS. Merged cells need
QGIS 3.40 or newer. Captions and free text become labels, pictures are embedded.

The XML follows what QGIS itself writes (checked against QGIS 4.2.2); attributes QGIS
fills with defaults are left out.
"""

from __future__ import annotations

import base64
import io
import uuid
from collections import Counter
from itertools import pairwise
from pathlib import Path

from lxml import etree

from cartouche.grid import Cell, Grid, table_grid
from cartouche.model import Block, Picture, Sheet, Text

MM_PER_PT = 25.4 / 72
MARGIN_MM = 10.0  # page margin around the sheet
CELL_MARGIN_MM = 0.5  # QGIS uses one margin for all four sides of a cell

# QgsLayoutItemRegistry item types
PAGE, PICTURE, LABEL, FRAME, MANUAL_TABLE = 65638, 65640, 65641, 65647, 65652
# Qt alignment flags
LEFT, RIGHT, HCENTER, TOP, BOTTOM, VCENTER = 1, 2, 4, 32, 64, 128


def _mm(pt: float) -> str:
    return f"{pt * MM_PER_PT:.3f}".rstrip("0").rstrip(".")


def _num(v: float) -> str:
    return f"{v:.3f}".rstrip("0").rstrip(".")


def _uuid() -> str:
    return "{" + str(uuid.uuid4()) + "}"


def _text_style(family: str, size: float, bold: bool = False, italic: bool = False):
    e = etree.Element(
        "text-style",
        fontFamily=family,
        fontSize=_num(size),
        fontSizeUnit="Point",
        fontWeight="700" if bold else "400",
        fontItalic="1" if italic else "0",
        fontUnderline="0",
        fontStrikeout="0",
        textColor="0,0,0,255,rgb:0,0,0,1",
        textOpacity="1",
        multilineHeight="1",
        multilineHeightUnit="Percentage",
    )
    etree.SubElement(e, "families")
    return e


def _layout_object(parent) -> None:
    lo = etree.SubElement(parent, "LayoutObject")
    ddp = etree.SubElement(lo, "dataDefinedProperties")
    o = etree.SubElement(ddp, "Option", type="Map")
    etree.SubElement(o, "Option", name="name", type="QString", value="")
    etree.SubElement(o, "Option", name="properties")
    etree.SubElement(o, "Option", name="type", type="QString", value="collection")
    etree.SubElement(etree.SubElement(lo, "customproperties"), "Option")


def _item(parent, kind: int, x: float, y: float, w: float, h: float, z: int, **attrs):
    """A LayoutItem at (x, y) mm with size (w, h) mm."""
    uid = _uuid()
    e = etree.SubElement(
        parent,
        "LayoutItem",
        type=str(kind),
        uuid=uid,
        templateUuid=uid,
        id="",
        position=f"{_num(x)},{_num(y)},mm",
        positionOnPage=f"{_num(x)},{_num(y)},mm",
        size=f"{_num(w)},{_num(h)},mm",
        zValue=str(z),
        visibility="1",
        frame="false",
        background="false",
        referencePoint="0",
        itemRotation="0",
        opacity="1",
        blendMode="0",
        excludeFromExports="0",
        positionLock="false",
        groupUuid="",
        **attrs,
    )
    etree.SubElement(e, "FrameColor", alpha="255", red="0", green="0", blue="0")
    etree.SubElement(e, "BackgroundColor", alpha="255", red="255", green="255", blue="255")
    _layout_object(e)
    return e


def _font(texts: list[Text], default: Text | None = None) -> tuple[str, float, bool, bool]:
    if not texts:
        t = default
        return (t.font, round(t.size, 1), False, False) if t else ("Arial", 10.0, False, False)
    family = Counter(t.font for t in texts).most_common(1)[0][0]
    size = Counter(round(t.size, 1) for t in texts).most_common(1)[0][0]
    bold = sum(t.bold for t in texts) * 2 > len(texts)
    italic = sum(t.italic for t in texts) * 2 > len(texts)
    return family, size, bold, italic


def _align(grid: Grid, cell: Cell) -> tuple[int, int]:
    if not cell.texts:
        return HCENTER, VCENTER
    x0, y0, x1, y1 = grid.box(cell)
    left = min(t.x0 for t in cell.texts) - x0
    right = x1 - max(t.x1 for t in cell.texts)
    top = min(t.top for t in cell.texts) - y0
    bottom = y1 - max(t.bottom for t in cell.texts)
    h = HCENTER if abs(left - right) < 3 else (LEFT if left < right else RIGHT)
    v = VCENTER if abs(top - bottom) < 3 else (TOP if top < bottom else BOTTOM)
    return h, v


def _option(parent, name: str, kind: str, value: str) -> None:
    etree.SubElement(parent, "Option", name=name, type=kind, value=value)


def _table(root, grid: Grid, font: str | None, z: int) -> int:
    stroke = grid.line_width * MM_PER_PT
    pad = 2 * CELL_MARGIN_MM + stroke
    widths = [max((b - a) * MM_PER_PT - pad, 0.1) for a, b in pairwise(grid.xs)]
    heights = [max((b - a) * MM_PER_PT - pad, 0.1) for a, b in pairwise(grid.ys)]
    all_texts = [t for c in grid.cells for t in c.texts]
    base = _font(all_texts)
    mf_uuid = _uuid()

    frame = _item(
        root,
        FRAME,
        MARGIN_MM + grid.xs[0] * MM_PER_PT,
        MARGIN_MM + grid.ys[0] * MM_PER_PT,
        (grid.xs[-1] - grid.xs[0]) * MM_PER_PT + stroke,
        (grid.ys[-1] - grid.ys[0]) * MM_PER_PT + stroke,
        z,
        multiFrame=mf_uuid,
        multiFrameTemplateUuid=mf_uuid,
        sectionX="0",
        sectionY="0",
        sectionWidth=_num((grid.xs[-1] - grid.xs[0]) * MM_PER_PT + stroke),
        sectionHeight=_num((grid.ys[-1] - grid.ys[0]) * MM_PER_PT + stroke),
        hidePageIfEmpty="0",
        hideBackgroundIfEmpty="0",
    )

    mf = etree.SubElement(
        root,
        "LayoutMultiFrame",
        type=str(MANUAL_TABLE),
        uuid=mf_uuid,
        templateUuid=mf_uuid,
        resizeMode="0",
        cellMargin=_num(CELL_MARGIN_MM),
        emptyTableMode="0",
        emptyTableMessage="",
        showEmptyRows="0",
        includeHeader="0",
        headerMode="2",
        headerHAlignment="0",
        showGrid="1",
        horizontalGrid="1",
        verticalGrid="1",
        gridStrokeWidth=_num(stroke),
        gridColor="0,0,0,255,rgb:0,0,0,1",
        backgroundColor="255,255,255,0,rgb:1,1,1,0",
        wrapBehavior="1",
    )
    etree.SubElement(mf, "childFrame", uuid=frame.get("uuid"), templateUuid=frame.get("uuid"))
    _layout_object(mf)
    fam = font or base[0]
    for tag in ("headerTextFormat", "contentTextFormat"):
        etree.SubElement(mf, tag).append(_text_style(fam, base[1]))
    cols = etree.SubElement(mf, "displayColumns")
    for w in widths:
        c = etree.SubElement(
            cols,
            "column",
            attribute="",
            heading="",
            hAlignment="1",
            vAlignment="128",
            sortByRank="0",
            sortOrder="0",
            width=_num(w),
        )
        etree.SubElement(c, "backgroundColor", alpha="0", red="0", green="0", blue="0")
    etree.SubElement(mf, "sortColumns")
    etree.SubElement(mf, "cellStyles")
    etree.SubElement(mf, "headers")

    by_pos = {(c.row, c.col): c for c in grid.cells}
    pad = grid.pad
    contents = etree.SubElement(mf, "contents")
    for r in range(grid.n_rows):
        row = etree.SubElement(contents, "row")
        for k in range(grid.n_cols):
            o = etree.SubElement(row, "Option", type="Map")
            cell = by_pos.get((r, k))
            _option(o, "background", "color", "")
            _option(o, "foreground", "color", "")
            text = ""
            if cell:
                x0, _, x1, _ = grid.box(cell)
                room = (x1 - x0) - (2 * CELL_MARGIN_MM + stroke) / MM_PER_PT
                text = cell.paragraph(x1 - x0, pad, fit=room)
            _option(o, "content", "QString", text)
            if cell is None:
                continue
            h, v = _align(grid, cell)
            _option(o, "halign", "int", str(h))
            _option(o, "valign", "int", str(v))
            if cell.row_span > 1:
                _option(o, "row_span", "int", str(cell.row_span))
            if cell.col_span > 1:
                _option(o, "column_span", "int", str(cell.col_span))
            if cell.texts:
                f = _font(cell.texts)
                style = _text_style(font or f[0], f[1], f[2], f[3])
                _option(o, "text_format", "QString", etree.tostring(style, encoding="unicode"))
    rh = etree.SubElement(mf, "rowHeights")
    for h in heights:
        etree.SubElement(rh, "row", height=_num(h))
    cw = etree.SubElement(mf, "columnWidths")
    for w in widths:
        etree.SubElement(cw, "column", width=_num(w))
    return z + 1


def _label(root, t: Text, font: str | None, z: int) -> int:
    # QGIS measures fonts a little differently than Word: give the label room on both
    # sides and centre the text, so it stays where it was
    w = (t.x1 - t.x0) * 1.15 + 4
    cx = (t.x0 + t.x1) / 2
    e = _item(
        root,
        LABEL,
        MARGIN_MM + (cx - w / 2) * MM_PER_PT,
        MARGIN_MM + (t.bottom - t.size * 1.25) * MM_PER_PT,
        w * MM_PER_PT,
        t.size * 1.5 * MM_PER_PT,
        z,
        labelText=t.text,
        htmlState="0",
        marginX="0",
        marginY="0",
        halign=str(HCENTER),
        valign=str(VCENTER),
    )
    e.append(_text_style(font or t.font, round(t.size, 1), t.bold, t.italic))
    return z + 1


def _picture(root, p: Picture, z: int) -> int:
    buf = io.BytesIO()
    p.image.save(buf, format="PNG")
    w, h = (p.x1 - p.x0) * MM_PER_PT, (p.bottom - p.top) * MM_PER_PT
    _item(
        root,
        PICTURE,
        MARGIN_MM + p.x0 * MM_PER_PT,
        MARGIN_MM + p.top * MM_PER_PT,
        w,
        h,
        z,
        file="base64:" + base64.b64encode(buf.getvalue()).decode("ascii"),
        mode="2",  # raster
        resizeMode="0",  # zoom: keep proportions inside the frame
        anchorPoint="0",
        pictureWidth=_num(w),
        pictureHeight=_num(h),
        pictureRotation="0",
        northMode="0",
        northOffset="0",
        mapUuid="",
    )
    return z + 1


def _block(root, block: Block, font: str | None, z: int) -> int:
    grid = table_grid(block) if block.kind == "table" else None
    texts = [i for i in block.items if isinstance(i, Text)]
    if grid is not None:
        z = _table(root, grid, font, z)
        texts = grid.outside
    for t in texts:
        z = _label(root, t, font, z)
    for p in (i for i in block.items if isinstance(i, Picture)):
        z = _picture(root, p, z)
    return z


def build_layout(sheet: Sheet, name: str, font: str | None = None) -> etree._Element:
    root = etree.Element("Layout", name=name, units="mm", printResolution="300", worldFileMap="")
    etree.SubElement(
        root, "Snapper", snapToGrid="0", snapToGuides="1", snapToItems="1", tolerance="5"
    )
    etree.SubElement(
        root, "Grid", resolution="10", resUnits="mm", offsetX="0", offsetY="0", offsetUnits="mm"
    )
    pages = etree.SubElement(root, "PageCollection")
    _item(
        pages,
        PAGE,
        0,
        0,
        sheet.width * MM_PER_PT + 2 * MARGIN_MM,
        sheet.height * MM_PER_PT + 2 * MARGIN_MM,
        0,
    ).set("background", "true")
    etree.SubElement(pages, "GuideCollection", visible="1")
    z = 1
    for block in sheet.blocks:
        z = _block(root, block, font, z)
    return root


def write_sheet(sheet: Sheet, outdir: Path, basename: str, font: str | None = None) -> list[Path]:
    """Write ``<basename>.qpt``. Returns the written paths."""
    outdir.mkdir(parents=True, exist_ok=True)
    path = outdir / f"{basename}.qpt"
    root = build_layout(sheet, basename, font)
    etree.ElementTree(root).write(
        str(path), encoding="UTF-8", xml_declaration=False, pretty_print=True
    )
    return [path]

"""Read vector geometry from a laid-out PDF and stitch its pages into one long sheet."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import pdfplumber
import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c

from cartouche.fonts import parse_font
from cartouche.model import Item, Line, Picture, Text

log = logging.getLogger(__name__)

THIN = 1.5  # a filled rectangle thinner than this (pt) is a drawn line (Word table borders)
PAGE_GAP = 20.0  # gap inserted between stitched pages, larger than the block gap
ALIGN_TOL = 1.5  # pt, tolerance when matching a table split across pages


@dataclass
class Page:
    number: int
    items: list[Item]

    @property
    def top(self) -> float:
        return min(i.top for i in self.items)

    @property
    def bottom(self) -> float:
        return max(i.bottom for i in self.items)


def _lines(page: pdfplumber.page.Page) -> list[Line]:
    out = []
    for ln in page.lines:
        out.append(Line(ln["x0"], ln["top"], ln["x1"], ln["bottom"], ln.get("linewidth") or 0.5))
    for r in page.rects:
        w, h = r["x1"] - r["x0"], r["bottom"] - r["top"]
        if h < THIN and w >= THIN:
            y = (r["top"] + r["bottom"]) / 2
            out.append(Line(r["x0"], y, r["x1"], y, max(h, 0.25)))
        elif w < THIN and h >= THIN:
            x = (r["x0"] + r["x1"]) / 2
            out.append(Line(x, r["top"], x, r["bottom"], max(w, 0.25)))
    return out


def _phrases(page: pdfplumber.page.Page, vlines: list[Line]) -> list[Text]:
    """Join words into phrases: same baseline, size and font, small gap, no table line between."""
    words = page.extract_words(x_tolerance=1.5, y_tolerance=1, extra_attrs=["size", "fontname"])
    words.sort(key=lambda w: (round(w["bottom"]), w["x0"]))
    phrases: list[dict] = []
    for w in words:
        if phrases:
            q = phrases[-1]
            same = (
                abs(q["bottom"] - w["bottom"]) < 1
                and abs(q["size"] - w["size"]) < 0.1
                and q["fontname"] == w["fontname"]
            )
            gap = w["x0"] - q["x1"]
            crossed = any(
                q["x1"] - 0.5 < v.x0 < w["x0"] + 0.5
                and v.top - 1 < w["bottom"]
                and v.bottom + 1 > w["top"]
                for v in vlines
            )
            if same and 0 <= gap < w["size"] * 0.6 and not crossed:
                q["text"] += " " + w["text"]
                q["x1"] = w["x1"]
                continue
        phrases.append(dict(w))
    out = []
    for p in phrases:
        family, bold, italic = parse_font(p["fontname"])
        out.append(
            Text(
                p["text"], p["x0"], p["top"], p["x1"], p["bottom"], p["size"], family, bold, italic
            )
        )
    return out


def _pictures(pdf: pdfium.PdfDocument, index: int) -> list[Picture]:
    page = pdf[index]
    height = page.get_height()
    out = []
    for obj in page.get_objects(filter=[pdfium_c.FPDF_PAGEOBJ_IMAGE]):
        left, bottom, right, top = obj.get_bounds()
        try:
            img = obj.get_bitmap(render=False).to_pil()
        except Exception as exc:  # pragma: no cover - depends on PDF internals
            log.warning("page %d: cannot decode image: %s", index + 1, exc)
            continue
        out.append(Picture(left, height - top, right, height - bottom, img.convert("RGB")))
    return out


def read_pages(path: Path) -> list[Page]:
    """Extract lines, phrases and pictures from every non-empty page."""
    pages = []
    with pdfplumber.open(path) as plumber:
        pdf = pdfium.PdfDocument(path)
        try:
            for i, page in enumerate(plumber.pages):
                lines = _lines(page)
                items: list[Item] = [*lines]
                items += _phrases(page, [ln for ln in lines if ln.vertical])
                items += _pictures(pdf, i)
                if items:
                    pages.append(Page(i + 1, items))
        finally:
            pdf.close()
    return pages


def _edge_hline(items: list[Item], y: float, pick_max: bool) -> Line | None:
    """The longest horizontal line lying on the page's content edge, if the edge is a line."""
    cands = [i for i in items if isinstance(i, Line) and i.horizontal and abs(i.top - y) < 0.5]
    if not cands:
        return None
    others = [i for i in items if not (isinstance(i, Line) and i.horizontal)]
    edge = max(o.bottom for o in others) if pick_max else min(o.top for o in others)
    if others and (edge > y + 0.5 if pick_max else edge < y - 0.5):
        return None  # something sticks out beyond the line: not a table edge
    return max(cands, key=lambda ln: ln.x1 - ln.x0)


def stitch(pages: list[Page]) -> tuple[list[Item], list[float]]:
    """Lay pages one under another, removing page margins.

    If a table is split by a page break (the previous page ends with a horizontal line and
    the next one starts with a line of the same extent), the two lines are made to coincide.
    Returns the items and the y of every page break that left a gap.
    """
    out: list[Item] = []
    breaks: list[float] = []
    prev: list[Item] | None = None
    prev_bottom = 0.0
    for page in pages:
        top = page.top
        dy = prev_bottom + PAGE_GAP - top if prev is not None else -top
        items = page.items
        if prev is not None:
            a = _edge_hline(prev, prev_bottom, pick_max=True)
            b = _edge_hline(items, top, pick_max=False)
            if a and b and abs(a.x0 - b.x0) < ALIGN_TOL and abs(a.x1 - b.x1) < ALIGN_TOL:
                dy = prev_bottom - top
                items = [
                    i
                    for i in items
                    if not (isinstance(i, Line) and i.horizontal and abs(i.top - top) < 0.5)
                ]
                log.debug("page %d continues a table from the previous page", page.number)
        if prev is not None and dy > prev_bottom - top + 0.01:
            breaks.append(top + dy)
        moved = [i.moved(0, dy) for i in items]
        out += moved
        prev = moved
        prev_bottom = max(i.bottom for i in moved)
    return out, breaks


def read_pdf(path: Path) -> tuple[list[Item], list[float]]:
    """Items of the whole document on one long sheet, and the page break positions."""
    return stitch(read_pages(Path(path)))

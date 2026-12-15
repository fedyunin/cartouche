"""Split the document into objects and blocks, merge table continuations, lay out sheets."""

from __future__ import annotations

import logging
import re
from bisect import bisect_right
from dataclasses import dataclass, field
from itertools import pairwise

from cartouche.cleanup import CleanupOptions, clean_block
from cartouche.model import Block, DocObject, Item, Line, Picture, Sheet, Text

log = logging.getLogger(__name__)


@dataclass
class LayoutOptions:
    split_by: str | None = None  # regex; group 1 (or the whole match) is the object title
    header_start: str | None = None  # regex: where an object's content ends (title page)
    scheme_caption: str = r"^(Схема|Scheme)\s"
    continuation: str = r"^\s*(продолжение таблицы|окончание таблицы|table continued|continued)\b"
    block_gap: float = 15.0  # vertical gap (pt) that separates blocks
    sheet_gap: float = 22.0  # gap between blocks on a sheet
    scheme_columns: int = 0  # schemes per row on the schemes sheet; 0 = auto
    cleanup: CleanupOptions = field(default_factory=CleanupOptions)


# --- objects -------------------------------------------------------------------------------


def split_objects(
    items: list[Item], opts: LayoutOptions, default_title: str
) -> list[tuple[str, list[Item]]]:
    texts = sorted((i for i in items if isinstance(i, Text)), key=lambda t: t.top)
    if not opts.split_by:
        return [(default_title, items)]
    rx = re.compile(opts.split_by)
    starts: list[tuple[str, Text]] = []  # (title, title line)
    for t in texts:
        m = rx.search(t.text)
        if m:
            starts.append(((m.group(1) if m.groups() else m.group(0)).strip(), t))
    if not starts:
        log.warning("split rule %r matched nothing; using the whole document", opts.split_by)
        return [(default_title, items)]
    headers = [t.top for t in texts if opts.header_start and re.search(opts.header_start, t.text)]
    out = []
    for k, (title, line) in enumerate(starts):
        y0 = line.bottom + 0.1
        y1 = starts[k + 1][1].top if k + 1 < len(starts) else float("inf")
        y1 = min([y1, *(h for h in headers if h > y0)])
        chunk = [i for i in items if y0 <= i.top < y1]
        if chunk:
            out.append((title, chunk))
    return out


# --- blocks --------------------------------------------------------------------------------


def _group(items: list[Item], gap: float) -> list[list[Item]]:
    groups: list[list[Item]] = []
    bottom = -float("inf")
    for it in sorted(items, key=lambda i: i.top):
        if groups and it.top <= bottom + gap:
            groups[-1].append(it)
            bottom = max(bottom, it.bottom)
        else:
            groups.append([it])
            bottom = it.bottom
    return groups


def _split_tables(group: list[Item]) -> list[list[Item]]:
    """Split a group holding several tables stacked closely: tables are separated by the
    vertical ranges no vertical table line covers. Text between two tables is the lower
    table's title."""
    spans: list[list[float]] = []
    for v in sorted((i for i in group if isinstance(i, Line) and i.vertical), key=lambda v: v.top):
        if spans and v.top <= spans[-1][1] + 1:
            spans[-1][1] = max(spans[-1][1], v.bottom)
        else:
            spans.append([v.top, v.bottom])
    if len(spans) < 2:
        return [group]
    parts: list[list[Item]] = [[] for _ in spans]
    for it in group:
        # first table whose span ends below the item's top (titles go with the table below)
        k = next((n for n, (_, b) in enumerate(spans) if it.top < b + 0.5), len(spans) - 1)
        parts[k].append(it)
    return [p for p in parts if p]


def _close_page_gaps(items: list[Item], breaks: list[float]) -> list[Item]:
    """Pull up the part of a block that continued on the next page: the page gap becomes
    the block's usual line gap."""
    texts = sorted((i for i in items if isinstance(i, Text)), key=lambda t: t.top)
    gaps = sorted(b.top - a.bottom for a, b in pairwise(texts) if b.top > a.bottom)
    for y in sorted(breaks, reverse=True):
        above = [i.bottom for i in items if i.top < y]
        below = [i.top for i in items if i.top >= y]
        if not above or not below:
            continue
        normal = gaps[len(gaps) // 2] if gaps else 0.0
        shift = min(below) - max(above) - normal
        if shift > 0:
            items = [i.moved(0, -shift) if i.top >= y else i for i in items]
    return items


def find_blocks(
    items: list[Item], opts: LayoutOptions, breaks: list[float] | None = None
) -> list[Block]:
    cap_rx = re.compile(opts.scheme_caption)
    caps = sorted(
        (i for i in items if isinstance(i, Text) and i.bold and cap_rx.search(i.text)),
        key=lambda t: t.top,
    )
    taken: set[int] = set()
    schemes = []
    for k, cap in enumerate(caps):
        end = caps[k + 1].top if k + 1 < len(caps) else float("inf")
        # a scheme ends where the next table starts
        line_tops = [i.top for i in items if isinstance(i, Line) and cap.bottom < i.top < end]
        end = min([end, *line_tops])
        members = [i for i in items if cap.top - 0.5 <= i.top < end and id(i) not in taken]
        taken.update(id(i) for i in members)
        schemes.append(Block("scheme", _close_page_gaps(members, breaks or []), title=cap.text))
    flow = [i for i in items if id(i) not in taken]
    blocks = [
        Block("table" if any(isinstance(i, Line) for i in part) else "text", part)
        for g in _group(flow, opts.block_gap)
        for part in _split_tables(g)
    ]
    blocks = merge_continuations(blocks, opts)
    cleaned = (clean_block(b, opts.cleanup) for b in blocks + schemes)
    return [b for b in cleaned if b.items]


# --- "table continued" -----------------------------------------------------------------------


def _hline_ys(block: Block) -> list[float]:
    ys: list[float] = []
    for y in sorted(i.top for i in block.items if isinstance(i, Line) and i.horizontal):
        if not ys or y - ys[-1] > 0.5:
            ys.append(y)
    return ys


def _table_x(block: Block) -> tuple[float, float]:
    lines = [i for i in block.items if isinstance(i, Line)]
    return min(ln.x0 for ln in lines), max(ln.x1 for ln in lines)


def _piecewise(src: list[float], dst: list[float]):
    def f(y: float) -> float:
        if y <= src[0]:
            return y + dst[0] - src[0]
        if y >= src[-1]:
            return y + dst[-1] - src[-1]
        k = bisect_right(src, y) - 1
        t = (y - src[k]) / (src[k + 1] - src[k])
        return dst[k] + t * (dst[k + 1] - dst[k])

    return f


def _cell_span(item: Item, hlines: list[Line]) -> tuple[float, float] | None:
    """Top and bottom borders of the table cell holding the item (handles merged cells)."""
    cx, cy = (item.x0 + item.x1) / 2, (item.top + item.bottom) / 2
    over = [ln.top for ln in hlines if ln.x0 - 0.5 <= cx <= ln.x1 + 0.5]
    above = [y for y in over if y <= cy]
    below = [y for y in over if y > cy]
    return (max(above), min(below)) if above and below else None


def _remap(
    item: Item, src: list[float], dst: list[float], hlines: list[Line], dx: float = 0.0
) -> Item:
    """Move an item from rows ``src`` to rows ``dst`` (row boundary y lists of equal length).

    Lines are stretched with the rows; text and pictures keep their size and move with the
    middle of the cell they sit in."""
    f = _piecewise(src, dst)
    if isinstance(item, Line):
        return Line(item.x0 + dx, f(item.top), item.x1 + dx, f(item.bottom), item.width)
    if isinstance(item, Text | Picture):
        c = (item.top + item.bottom) / 2
        span = _cell_span(item, hlines)
        dy = (f(span[0]) + f(span[1])) / 2 - (span[0] + span[1]) / 2 if span else f(c) - c
        return item.moved(dx, dy)
    raise TypeError(item)


def _hlines(block: Block) -> list[Line]:
    return [i for i in block.items if isinstance(i, Line) and i.horizontal]


def merge_continuations(blocks: list[Block], opts: LayoutOptions) -> list[Block]:
    """Attach a "table continued" part to the right of the previous table, row by row."""
    rx = re.compile(opts.continuation, re.I)
    out: list[Block] = []
    for b in blocks:
        marker = next((i for i in b.items if isinstance(i, Text) and rx.search(i.text)), None)
        left = next((x for x in reversed(out) if x.kind == "table"), None)
        if marker is None or b.kind != "table" or left is None:
            out.append(b)
            continue
        right = Block("table", [i for i in b.items if i is not marker])
        src, dst = _hline_ys(right), _hline_ys(left)
        dx = _table_x(left)[1] - _table_x(right)[0]
        if len(src) >= 2 and len(src) == len(dst):
            # same rows: every row gets the height of the taller part, like one Word table
            rows = [dst[0]]
            for k in range(len(src) - 1):
                rows.append(rows[-1] + max(src[k + 1] - src[k], dst[k + 1] - dst[k]))
            lh, rh = _hlines(left), _hlines(right)
            left.items = [_remap(i, dst, rows, lh) for i in left.items]
            left.items += [_remap(i, src, rows, rh, dx) for i in right.items]
        else:
            if len(src) >= 2 and len(dst) >= 2:
                log.warning(
                    "table continuation has %d row lines, the table it continues has %d: "
                    "placed side by side, aligned by top",
                    len(src),
                    len(dst),
                )
            dy = (dst[0] - src[0]) if src and dst else left.top - right.top
            left.items += [i.moved(dx, dy) for i in right.items]
    return out


# --- sheets --------------------------------------------------------------------------------


def _dedupe(items: list[Item]) -> list[Item]:
    seen = set()
    out = []
    for i in items:
        if isinstance(i, Line):
            key = (round(i.x0, 1), round(i.top, 1), round(i.x1, 1), round(i.bottom, 1))
            if key in seen:
                continue
            seen.add(key)
        out.append(i)
    return out


def _place(block: Block, x: float, y: float) -> Block:
    dx, dy = x - block.x0, y - block.top
    return Block(block.kind, [i.moved(dx, dy) for i in block.items], block.title)


def _sheet(name: str, placed: list[Block]) -> Sheet:
    return Sheet(name, _dedupe([i for b in placed for i in b.items]), placed)


def layout_sheets(obj: DocObject, opts: LayoutOptions) -> list[Sheet]:
    sheets = []
    flow = [b for b in obj.blocks if b.kind != "scheme"]
    if flow:
        width = max(b.width for b in flow)
        y, placed = 0.0, []
        for b in flow:
            placed.append(_place(b, (width - b.width) / 2, y))
            y += b.height + opts.sheet_gap
        sheets.append(_sheet("tables", placed))
    schemes = [b for b in obj.blocks if b.kind == "scheme"]
    if schemes:
        n = len(schemes)
        cols = opts.scheme_columns or (n if n <= 2 else (2 if n <= 4 else 3))
        colw = max(b.width for b in schemes)
        gap = 2 * opts.sheet_gap
        y, placed = 0.0, []
        for r in range(0, n, cols):
            row = schemes[r : r + cols]
            for c, b in enumerate(row):
                placed.append(_place(b, c * (colw + gap) + (colw - b.width) / 2, y))
            y += max(b.height for b in row) + gap
        sheets.append(_sheet("schemes", placed))
    return sheets


def build_objects(
    items: list[Item], opts: LayoutOptions, default_title: str, breaks: list[float] | None = None
) -> list[DocObject]:
    objects = []
    for title, chunk in split_objects(items, opts, default_title):
        obj = DocObject(title, find_blocks(chunk, opts, breaks))
        obj.sheets = layout_sheets(obj, opts)
        objects.append(obj)
    return objects

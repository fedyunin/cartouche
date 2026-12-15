"""Recover a table's structure (rows, columns, merged cells) from its drawn lines.

The PDF has no table model, only ruling lines and text. Row boundaries are the distinct
y of horizontal lines, column boundaries the distinct x of vertical lines. Two neighbouring
grid cells belong to one merged cell when no line separates them. Text goes to the cell
holding its centre.
"""

from __future__ import annotations

import logging
import re
from collections import Counter
from dataclasses import dataclass, field

from cartouche.model import Block, Line, Text

log = logging.getLogger(__name__)

TOL = 1.0  # pt: lines this close are the same boundary
WORD_PAD = 5.4  # pt: Word's default left/right cell margin (0.19 cm)
TAIL = 2  # longest tail (letters) of a word the layout broke mid-word: "Наименовани|е"

_HYPHENATED = re.compile(r"[^\W\d_]-$")
_GLUE_AFTER = re.compile(r"[-/]$")  # "10-20-" + "10-40", "п/" + "п"
_GLUE_BEFORE = re.compile(r"^[,.;:)!?]")  # "посадки" + ", га"
_STARTS_LOWER = re.compile(r"^[a-zа-яёәғқңөұүһі0-9]")


@dataclass
class Cell:
    row: int
    col: int
    row_span: int = 1
    col_span: int = 1
    texts: list[Text] = field(default_factory=list)

    @property
    def size(self) -> float:
        return max((t.size for t in self.texts), default=10.0)

    def lines(self) -> list[tuple[str, float]]:
        """Text lines as laid out in the document: (text, width in pt)."""
        rows: list[list[Text]] = []
        for t in sorted(self.texts, key=lambda t: (t.bottom, t.x0)):
            if rows and abs(rows[-1][0].bottom - t.bottom) < t.size * 0.3:
                rows[-1].append(t)
            else:
                rows.append([t])
        out = []
        for row in rows:
            row.sort(key=lambda t: t.x0)
            out.append((" ".join(t.text for t in row), row[-1].x1 - row[0].x0))
        return out

    @property
    def content(self) -> str:
        """Text lines joined with newlines, as laid out in the document."""
        return "\n".join(text for text, _ in self.lines())

    def paragraph(self, width: float, pad: float = WORD_PAD, fit: float | None = None) -> str:
        """The cell text with the document's line wrapping undone, for a table that wraps
        text itself: broken and hyphenated words are joined, soft line breaks become
        spaces, hard breaks stay. ``width`` is the cell width, ``pad`` the document's
        cell margin, pt. Words are only glued back when the result is no wider than
        ``fit`` (the room the target table gives a line), since it cannot break them.

        A word is broken mid-word only when it does not fit an empty line, so its first
        part is alone on its line and the rest is short; a whole word moved to the next
        line is longer. Geometry alone cannot tell them apart: tables are often sized to
        their longest word."""
        avail = max(width - 2 * pad, 1.0)
        lines = self.lines()
        if not lines:
            return ""
        chars = sum(len(t) for t, _ in lines)
        char_w = sum(w for _, w in lines) / max(chars, 1)

        def fits(joined: str) -> bool:
            token = joined.split()[-1] if joined.split() else ""
            return fit is None or len(token) * char_w <= fit

        prev, prev_w = lines[0]
        out = prev
        for text, w in lines[1:]:
            head = text.split()[0] if text.split() else ""
            words = text.split()
            first_w = w * len(words[0]) / max(len(text), 1) if words else 0.0
            tail = re.match(r"[^\W\d_]*", words[0]).group() if words else ""
            lower = bool(_STARTS_LOWER.match(text))
            single = " " not in prev.strip()
            fills = prev_w + 0.6 * self.size > avail
            if lower and _HYPHENATED.search(prev) and fits(out[:-1] + head):
                out = out[:-1] + text  # "обыкно-" + "венная"
            elif (
                prev[-1:].isalpha()
                and re.match(r"-[^\W\d_]", text)
                and text[1:2].islower()
                and fits(out + head[1:])
            ):
                out += text[1:]  # "выращи" + "-вания"
            elif (_GLUE_AFTER.search(prev) or _GLUE_BEFORE.match(text)) and fits(out + head):
                out += text
            elif single and prev[-1:].isdigit() and text[:1].isdigit() and fits(out + head):
                out += text  # "0,0" + "2": a number broken by a narrow cell
            elif (
                lower
                and single
                and prev[-1:].isalpha()
                and 0 < len(tail) <= TAIL
                and len(words[0]) - len(tail) <= 1  # at most a punctuation mark after it
                and fits(out + head)
            ):
                out += text  # "Наименовани" + "е": the word did not fit the cell
            elif single and fills and (lower or text[:1].isdigit()):
                out += "\n" + text  # broken word or whole word moved down: keep the break
            elif prev_w + first_w + 3 > avail:
                out += " " + text  # soft wrap: the next word did not fit the line
            else:
                out += "\n" + text  # the line ended early: a hard break
            prev, prev_w = text, w
        return out


@dataclass
class Grid:
    xs: list[float]  # column boundaries, pt
    ys: list[float]  # row boundaries, pt
    cells: list[Cell]  # top-left cell of every (merged) cell, row by row
    outside: list[Text]  # text that is not in the table (captions)
    line_width: float = 0.5

    @property
    def pad(self) -> float:
        """The document's left/right cell margin: the smallest gap between text and its
        cell's left border."""
        gaps = [t.x0 - self.xs[c.col] for c in self.cells for t in c.texts]
        return min(max(min(gaps, default=WORD_PAD), 1.0), 3 * WORD_PAD)

    @property
    def n_rows(self) -> int:
        return len(self.ys) - 1

    @property
    def n_cols(self) -> int:
        return len(self.xs) - 1

    def box(self, c: Cell) -> tuple[float, float, float, float]:
        return (
            self.xs[c.col],
            self.ys[c.row],
            self.xs[c.col + c.col_span],
            self.ys[c.row + c.row_span],
        )


def _cluster(values: list[float]) -> list[float]:
    out: list[list[float]] = []
    for v in sorted(values):
        if out and v - out[-1][-1] <= TOL:
            out[-1].append(v)
        else:
            out.append([v])
    return [sum(g) / len(g) for g in out]


def _covered(lines: list[Line], pos: float, mid: float, vertical: bool) -> bool:
    """Is there a line at ``pos`` passing through ``mid`` (along the line)?"""
    for ln in lines:
        if vertical:
            if abs(ln.x0 - pos) <= TOL and ln.top - TOL <= mid <= ln.bottom + TOL:
                return True
        elif abs(ln.top - pos) <= TOL and ln.x0 - TOL <= mid <= ln.x1 + TOL:
            return True
    return False


def table_grid(block: Block) -> Grid | None:
    """The block's table structure, or None when it has no proper grid."""
    lines = [i for i in block.items if isinstance(i, Line)]
    hl = [ln for ln in lines if ln.horizontal]
    vl = [ln for ln in lines if ln.vertical]
    if len(hl) < 2 or len(vl) < 2:
        return None
    ys, xs = _cluster([ln.top for ln in hl]), _cluster([ln.x0 for ln in vl])
    if len(ys) < 2 or len(xs) < 2:
        return None
    nr, nc = len(ys) - 1, len(xs) - 1
    rmid = [(ys[r] + ys[r + 1]) / 2 for r in range(nr)]
    cmid = [(xs[c] + xs[c + 1]) / 2 for c in range(nc)]

    # union-find over grid cells: join neighbours with no line between them
    parent = list(range(nr * nc))

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for r in range(nr):
        for c in range(nc):
            if c + 1 < nc and not _covered(vl, xs[c + 1], rmid[r], vertical=True):
                parent[find(r * nc + c + 1)] = find(r * nc + c)
            if r + 1 < nr and not _covered(hl, ys[r + 1], cmid[c], vertical=False):
                parent[find((r + 1) * nc + c)] = find(r * nc + c)

    regions: dict[int, list[tuple[int, int]]] = {}
    for r in range(nr):
        for c in range(nc):
            regions.setdefault(find(r * nc + c), []).append((r, c))
    owner: dict[tuple[int, int], Cell] = {}
    cells: list[Cell] = []
    for members in regions.values():
        r0, c0 = min(r for r, _ in members), min(c for _, c in members)
        r1, c1 = max(r for r, _ in members), max(c for _, c in members)
        if len(members) != (r1 - r0 + 1) * (c1 - c0 + 1):
            log.warning("table cell at row %d, column %d is not a rectangle", r0 + 1, c0 + 1)
        if any((r, c) in owner for r in range(r0, r1 + 1) for c in range(c0, c1 + 1)):
            # overlapping non-rectangular regions: keep the grid cells separate
            for r, c in members:
                if (r, c) not in owner:
                    owner[(r, c)] = Cell(r, c)
                    cells.append(owner[(r, c)])
            continue
        cell = Cell(r0, c0, r1 - r0 + 1, c1 - c0 + 1)
        cells.append(cell)
        for r in range(r0, r1 + 1):
            for c in range(c0, c1 + 1):
                owner[(r, c)] = cell
    cells.sort(key=lambda c: (c.row, c.col))

    outside: list[Text] = []
    for t in (i for i in block.items if isinstance(i, Text)):
        cx, cy = (t.x0 + t.x1) / 2, (t.top + t.bottom) / 2
        if not (xs[0] < cx < xs[-1] and ys[0] < cy < ys[-1]):
            outside.append(t)
            continue
        r = next(k for k in range(nr) if cy < ys[k + 1])
        c = next(k for k in range(nc) if cx < xs[k + 1])
        owner[(r, c)].texts.append(t)
    width = Counter(round(ln.width, 2) for ln in lines).most_common(1)[0][0]
    return Grid(xs, ys, cells, outside, width)

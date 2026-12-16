"""Corner-point tables: find the table of boundary coordinates and read its points.

A coordinates table has a latitude and a longitude column (found by their headers) with
decimal degrees, degrees-minutes-seconds, or both in one "lat, lon" column. When the
table repeats a point in two formats, the values are compared and differences reported:
they are usually typos in the document.
"""

from __future__ import annotations

import logging
import math
import re
from dataclasses import dataclass, field

from cartouche.grid import table_grid
from cartouche.model import Block

log = logging.getLogger(__name__)

WGS84_A = 6_378_137.0  # m, semi-major axis
WGS84_F = 1 / 298.257223563
_E2 = WGS84_F * (2 - WGS84_F)
_E = math.sqrt(_E2)
MIN_POINTS = 3
MISMATCH = 0.5 / 3600  # degrees: decimal and DMS values farther apart are reported

_LAT = re.compile(r"широт|latitude|\blat\b|ендік|\(N\)|северн", re.I)
_LON = re.compile(r"долгот|longitude|\blon|бойлық|\(E\)|восточн", re.I)
_NUM = re.compile(r"№|точк|point|номер|\bno\b|\bnr\b", re.I)
_HEMI = "NSEWСЮВЗ"
_SOUTH_WEST = set("SWЮЗ")
_DECIMAL = re.compile(rf"^([-+]?\d{{1,3}}[.,]\d+)\s*°?\s*([{_HEMI}])?$", re.I)
_DMS = re.compile(
    r"^([-+]?\d{1,3})\s*°\s*(\d{1,2})\s*['′’]\s*(?:(\d{1,2}(?:[.,]\d+)?)\s*(?:\"|″|”|''|’’)?)?"
    rf"\s*([{_HEMI}])?$",
    re.I,
)
_PAIR = re.compile(r"^([-+]?\d{1,3}\.\d+)\s*[,;]?\s+([-+]?\d{1,3}\.\d+)$")


@dataclass(frozen=True)
class Point:
    label: str  # point number as written, e.g. "1"
    lat: float
    lon: float


@dataclass
class Boundary:
    """The points of one coordinates table, in document order."""

    title: str
    points: list[Point] = field(default_factory=list)

    @property
    def ring(self) -> list[Point]:
        """The points without a repeated closing point."""
        pts = self.points
        if len(pts) > 1 and (pts[0].lat, pts[0].lon) == (pts[-1].lat, pts[-1].lon):
            return pts[:-1]
        return pts

    @property
    def area_m2(self) -> float:
        """Area on the WGS 84 ellipsoid: the spherical-excess sum on the authalic sphere
        (same area as the ellipsoid) with latitudes made authalic."""
        ring = self.ring
        if len(ring) < 3:
            return 0.0
        total = 0.0
        for a, b in zip(ring, ring[1:] + ring[:1], strict=True):
            total += math.radians(b.lon - a.lon) * (2 + _sin_authalic(a.lat) + _sin_authalic(b.lat))
        return abs(total) * _AUTHALIC_R**2 / 2

    @property
    def perimeter_m(self) -> float:
        ring = self.ring
        if len(ring) < 2:
            return 0.0
        return sum(_distance(a, b) for a, b in zip(ring, ring[1:] + ring[:1], strict=True))


def _q(lat: float) -> float:
    s = math.sin(math.radians(lat))
    return (1 - _E2) * (s / (1 - _E2 * s * s) - math.log((1 - _E * s) / (1 + _E * s)) / (2 * _E))


_QP = _q(90)
_AUTHALIC_R = WGS84_A * math.sqrt(_QP / 2)


def _sin_authalic(lat: float) -> float:
    return _q(lat) / _QP


def _distance(a: Point, b: Point) -> float:
    """Ellipsoidal distance for a short edge: meridian and prime-vertical radii at the
    middle latitude (error far below a millimetre per 100 m)."""
    mid = math.radians((a.lat + b.lat) / 2)
    w = 1 - _E2 * math.sin(mid) ** 2
    m = WGS84_A * (1 - _E2) / w**1.5  # meridian radius
    n = WGS84_A / math.sqrt(w)  # prime vertical radius
    dy = m * math.radians(b.lat - a.lat)
    dx = n * math.cos(mid) * math.radians(b.lon - a.lon)
    return math.hypot(dx, dy)


def _sign(value: float, hemi: str | None) -> float:
    return -abs(value) if hemi and hemi.upper() in _SOUTH_WEST else value


def parse_decimal(text: str) -> float | None:
    m = _DECIMAL.match(text.strip())
    if not m:
        return None
    return _sign(float(m.group(1).replace(",", ".")), m.group(2))


def parse_dms(text: str) -> float | None:
    m = _DMS.match(text.strip())
    if not m:
        return None
    deg, minutes = int(m.group(1)), int(m.group(2))
    sec = float((m.group(3) or "0").replace(",", "."))
    if minutes >= 60 or sec >= 60:
        return None
    value = abs(deg) + minutes / 60 + sec / 3600
    return _sign(-value if m.group(1).startswith("-") else value, m.group(4))


def parse_angle(text: str) -> tuple[float, str] | None:
    """A coordinate in decimal degrees or DMS, with its format."""
    for parse, kind in ((parse_decimal, "decimal"), (parse_dms, "dms")):
        v = parse(text)
        if v is not None:
            return v, kind
    return None


def parse_pair(text: str) -> tuple[float, float] | None:
    m = _PAIR.match(text.strip())
    return (float(m.group(1)), float(m.group(2))) if m else None


def _matrix(block: Block) -> tuple[list[list[str]], str] | None:
    """The table as rows of cell strings (merged cells in their first column)."""
    grid = table_grid(block)
    if grid is None:
        return None
    rows = [[""] * grid.n_cols for _ in range(grid.n_rows)]
    for c in grid.cells:
        rows[c.row][c.col] = " ".join(c.content.split())
        for k in range(1, c.col_span):  # headers spanning columns apply to all of them
            if not parse_angle(rows[c.row][c.col]):
                rows[c.row][c.col + k] = rows[c.row][c.col]
    title = " ".join(t.text for t in sorted(grid.outside, key=lambda t: (t.top, t.x0)))
    return rows, title


def _headers(rows: list[list[str]], col: int) -> str:
    return " ".join(
        r[col] for r in rows if r[col] and not parse_angle(r[col]) and not parse_pair(r[col])
    )


def _best(rows, cols: list[int], limit: float) -> tuple[int, str] | None:
    """The column (and its format) with the most values in range; decimal wins ties."""
    best = None
    for col in cols:
        for kind in ("decimal", "dms"):
            n = 0
            for r in rows:
                v = parse_angle(r[col])
                n += bool(v and v[1] == kind and abs(v[0]) <= limit)
            if n and (best is None or (n, kind == "decimal") > best[0]):
                best = ((n, kind == "decimal"), col, kind)
    return (best[1], best[2]) if best else None


def read_boundary(block: Block) -> Boundary | None:
    """The block's points, when it is a coordinates table."""
    if block.kind != "table":
        return None
    found = _matrix(block)
    if found is None:
        return None
    rows, title = found
    ncols = len(rows[0])
    heads = [_headers(rows, c) for c in range(ncols)]
    lat_cols = [c for c in range(ncols) if _LAT.search(heads[c]) and not _LON.search(heads[c])]
    lon_cols = [c for c in range(ncols) if _LON.search(heads[c]) and not _LAT.search(heads[c])]
    lat, lon = _best(rows, lat_cols, 90), _best(rows, lon_cols, 180)
    num_col = next(
        (c for c in range(ncols) if _NUM.search(heads[c]) and c not in lat_cols + lon_cols),
        None,
    )

    def value(row, spec, limit):
        if spec is None:
            return None
        v = parse_angle(row[spec[0]])
        return v[0] if v and v[1] == spec[1] and abs(v[0]) <= limit else None

    points: list[Point] = []
    if lat and lon:
        for row in rows:
            y, x = value(row, lat, 90), value(row, lon, 180)
            if y is not None and x is not None:
                points.append(Point(_label(row, num_col, len(points)), y, x))
                _cross_check(row, points[-1], lat_cols, lon_cols, lat, lon)
    else:  # one "lat, lon" column, e.g. copied from Google Maps
        pair_cols = [c for c in range(ncols) if _LAT.search(heads[c]) and _LON.search(heads[c])]
        for col in pair_cols:
            for row in rows:
                p = parse_pair(row[col])
                if p and abs(p[0]) <= 90 and abs(p[1]) <= 180:
                    points.append(Point(_label(row, num_col, len(points)), *p))
            if points:
                break
    if len(points) < MIN_POINTS:
        return None
    return Boundary(title, points)


def _label(row: list[str], col: int | None, index: int) -> str:
    if col is not None and re.fullmatch(r"\w{1,8}", row[col]):
        return row[col]
    return str(index + 1)


def _cross_check(row, point: Point, lat_cols, lon_cols, lat, lon) -> None:
    """Compare the point with the same coordinate written in another format."""
    checks = ((lat_cols, lat, point.lat, "latitude"), (lon_cols, lon, point.lon, "longitude"))
    for cols, used, got, axis in checks:
        for col in cols:
            if col == used[0]:
                continue
            v = parse_angle(row[col])
            if v and v[1] != used[1] and abs(v[0] - got) > MISMATCH:
                log.warning(
                    "point %s: %s %s differs from %s in the same row",
                    point.label,
                    axis,
                    row[used[0]],
                    row[col],
                )


def find_boundaries(blocks: list[Block]) -> list[Boundary]:
    return [b for b in (read_boundary(blk) for blk in blocks) if b is not None]

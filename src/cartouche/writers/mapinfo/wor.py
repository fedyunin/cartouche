"""A MapInfo workspace (.WOR) per object: open it to get every sheet ready to print.

The workspace imports the MIF files into MapInfo tables (only the first time: ``Import``
without ``Overwrite`` keeps a table that already exists, with the user's edits), opens
one Map window per sheet with the pictures under the vector layer, and one classic
Layout window per sheet holding that map in a frame at the project scale. Boundary and
corner points, being in degrees, get their own Map window with the points labelled.

Statements follow the MapBasic Reference and the form MapInfo itself writes them in.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from cartouche.writers.mapinfo.geo import COORDSYS as EARTH
from cartouche.writers.mapinfo.mif import COORDSYS as SHEET
from cartouche.writers.mapinfo.mif import ENCODING, _encodable, _esc, metres_per_point

CM_PER_PT = 2.54 / 72
FRAME_MARGIN_CM = 1.0  # empty paper around a sheet's frame
WINDOW_MAX_CM = 24.0  # Map window size on screen (does not change the printed scale)


@dataclass
class SheetEntry:
    basename: str  # the sheet's MIF without extension, e.g. "medeu_1_tables"
    title: str  # window title, e.g. "МЕДЕУ: tables"
    width_pt: float
    height_pt: float
    rasters: list[str] = field(default_factory=list)  # raster .tab file names


@dataclass
class BoundaryEntry:
    basename: str  # e.g. "medeu": medeu_boundary.mif + medeu_points.mif
    title: str


def alias(name: str) -> str:
    """A MapInfo table name: letters, digits and underscores, starting with a letter."""
    a = re.sub(r"\W", "_", name, flags=re.ASCII)
    return a if a[:1].isalpha() else f"t_{a}"


def _q(s: str) -> str:
    return f'"{_esc(_encodable(s))}"'


def _import(lines: list[str], mif: str) -> str:
    tab = f"{mif}.tab"
    lines.append(f'Import "{mif}.mif" Type "MIF" Into "{tab}"')
    lines.append(f'Open Table "{tab}" As {alias(mif)} Interactive')
    return alias(mif)


def _window_size(w_cm: float, h_cm: float) -> tuple[float, float]:
    f = WINDOW_MAX_CM / max(w_cm, h_cm, 1e-6)
    return w_cm * f, h_cm * f


def workspace(
    sheets: list[SheetEntry], boundaries: list[BoundaryEntry], scale: float = 10_000
) -> str:
    """The workspace text (to be written in the MIF charset)."""
    k = metres_per_point(scale)
    out = ["!Workspace", "!Version 600", "!Charset WindowsCyrillic"]
    for n, s in enumerate(sheets):
        layers = [_import(out, s.basename)]
        for tab in s.rasters:
            name = tab.removesuffix(".tab")
            out.append(f'Open Table "{tab}" As {alias(name)} Interactive')
            layers.append(alias(name))
        frame_w = s.width_pt * CM_PER_PT + 2 * FRAME_MARGIN_CM
        frame_h = s.height_pt * CM_PER_PT + 2 * FRAME_MARGIN_CM
        win_w, win_h = _window_size(frame_w, frame_h)
        cx, cy = s.width_pt * k / 2, -s.height_pt * k / 2
        out += [
            f"Map From {', '.join(layers)}",
            f'  Position ({0.5 + n:.2f},{0.5 + n:.2f}) Units "cm"',
            f'  Width {win_w:.3f} Units "cm" Height {win_h:.3f} Units "cm"',
            f"Set Window FrontWindow() Title {_q(s.title)}",
            "Set Map",
            f"  {SHEET}",
            f"  Center ({cx:.3f},{cy:.3f})",
            f'  Zoom {frame_w / 100 * scale:.3f} Units "m"',
            "  Preserve Zoom Display Scale",
            '  Distance Units "m" Area Units "sq m" XY Units "m"',
        ]
    for b in boundaries:
        points = _import(out, f"{b.basename}_points")
        boundary = _import(out, f"{b.basename}_boundary")
        out += [
            f"Map From {points}, {boundary}",
            '  Position (1,1) Units "cm"',
            '  Width 16 Units "cm" Height 12 Units "cm"',
            f"Set Window FrontWindow() Title {_q(b.title)}",
            "Set Map",
            f"  {EARTH}",
            "  Zoom Entire",
            '  Distance Units "m" Area Units "hectare" XY Units "degree"',
            "Set Map Layer 1 Label Position Above Right With num Auto On Overlap On",
        ]
    for s in sheets:  # layouts last, so the map windows exist
        frame_w = s.width_pt * CM_PER_PT + 2 * FRAME_MARGIN_CM
        frame_h = s.height_pt * CM_PER_PT + 2 * FRAME_MARGIN_CM
        orient = "Landscape" if frame_w > frame_h else "Portrait"
        x0 = y0 = FRAME_MARGIN_CM
        out += [
            "Layout",
            '  Position (1,1) Units "cm"',
            '  Width 24 Units "cm" Height 16 Units "cm"',
            f"Set Window FrontWindow() Title {_q(s.title + ' 1:' + format(scale, 'g'))}",
            f"Set Window FrontWindow() Printer Default Orientation {orient}",
            'Set CoordSys Layout Units "cm"',
            f"Create Frame ({x0:.3f},{y0:.3f}) ({x0 + frame_w:.3f},{y0 + frame_h:.3f})",
            "  Pen (1,1,0) Brush (1,0,16777215)",
            f"  Title {_q(s.title)} FillFrame On",
            "Set Layout Extents To Fit Pagebreaks On Frame Contents On Zoom To Fit",
        ]
    return "\n".join(out) + "\n"


def write_workspace(
    path: Path,
    sheets: list[SheetEntry],
    boundaries: list[BoundaryEntry],
    scale: float = 10_000,
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(workspace(sheets, boundaries, scale), encoding=ENCODING, newline="\r\n")
    return path

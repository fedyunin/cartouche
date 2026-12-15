"""Write a sheet as MapInfo Interchange Format (MIF/MID) plus raster TAB files.

Coordinates: NonEarth metres. At the default 1:10 000 frame scale one sheet point is
2.54 / 72 * 100 = 3.5278 m, so the sheet prints at its original size.
"""

from __future__ import annotations

from pathlib import Path

from cartouche.model import Line, Picture, Sheet, Text
from cartouche.names import slug

COORDSYS = 'CoordSys NonEarth Units "m" Bounds (-100000, -100000) (100000, 100000)'
ENCODING = "cp1251"


def metres_per_point(scale: float) -> float:
    return 0.0254 / 72 * scale


def _esc(s: str) -> str:
    return s.replace('"', '""')


def _pen(width_pt: float) -> int:
    # MapInfo pen widths 11..2047 are in tenths of a point, offset by 10
    return max(11, round(10 + width_pt * 10))


def _font_style(t: Text) -> int:
    return (1 if t.bold else 0) | (2 if t.italic else 0)


def _encodable(s: str) -> str:
    return s.encode(ENCODING, errors="replace").decode(ENCODING)


def write_sheet(
    sheet: Sheet,
    outdir: Path,
    basename: str,
    scale: float = 10_000,
    font: str | None = None,
    line_width: float | None = None,
) -> list[Path]:
    """Write ``<basename>.mif/.mid`` and one PNG + TAB per picture. Returns written paths."""
    outdir.mkdir(parents=True, exist_ok=True)
    k = metres_per_point(scale)

    def X(x: float) -> float:
        return x * k

    def Y(y: float) -> float:
        return -y * k

    mif_path, mid_path = outdir / f"{basename}.mif", outdir / f"{basename}.mid"
    written = [mif_path, mid_path]
    with (
        open(mif_path, "w", encoding=ENCODING, errors="replace", newline="\r\n") as mif,
        open(mid_path, "w", encoding=ENCODING, errors="replace", newline="\r\n") as mid,
    ):
        mif.write(
            f'Version 300\nCharset "WindowsCyrillic"\nDelimiter ","\n{COORDSYS}\n'
            "Columns 1\n  Kind Char(10)\nData\n"
        )
        for it in sheet.items:
            if isinstance(it, Line):
                mif.write(
                    f"Line {X(it.x0):.3f} {Y(it.top):.3f} {X(it.x1):.3f} {Y(it.bottom):.3f}\n"
                    f"    Pen ({_pen(line_width or it.width)},2,0)\n"
                )
                mid.write('"line"\n')
            elif isinstance(it, Text):
                top = it.bottom - it.size
                mif.write(
                    f'Text\n    "{_esc(_encodable(it.text))}"\n'
                    f"    {X(it.x0):.3f} {Y(it.bottom):.3f} {X(it.x1):.3f} {Y(top):.3f}\n"
                    f'    Font ("{font or it.font}",{_font_style(it)},0,0)\n'
                    "    Justify Left\n"
                )
                mid.write('"text"\n')

    pics = [i for i in sheet.items if isinstance(i, Picture)]
    for n, pic in enumerate(pics, 1):
        name = f"{basename}_img{n:02d}"
        png = outdir / f"{name}.png"
        pic.image.save(png)
        w, h = pic.image.size
        x0, x1, y0, y1 = X(pic.x0), X(pic.x1), Y(pic.top), Y(pic.bottom)
        tab = outdir / f"{name}.tab"
        tab.write_text(
            "!table\n!version 300\n!charset WindowsCyrillic\n\n"
            "Definition Table\n"
            f'  File "{png.name}"\n'
            '  Type "RASTER"\n'
            f'  ({x0:.3f},{y0:.3f}) (0,0) Label "Pt 1",\n'
            f'  ({x1:.3f},{y0:.3f}) ({w},0) Label "Pt 2",\n'
            f'  ({x0:.3f},{y1:.3f}) (0,{h}) Label "Pt 3"\n'
            f"  {COORDSYS}\n"
            '  Units "m"\n',
            encoding=ENCODING,
            newline="\r\n",
        )
        written += [png, tab]
    return written


def sheet_basename(object_title: str, index: int, sheet_name: str) -> str:
    return f"{slug(object_title)}_{index}_{sheet_name}"

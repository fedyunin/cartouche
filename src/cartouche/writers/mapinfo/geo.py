"""Boundary and corner-point layers as MIF/MID in WGS 84 (longitude/latitude)."""

from __future__ import annotations

from pathlib import Path

from cartouche.geo import Boundary
from cartouche.writers.mapinfo.mif import ENCODING, _encodable, _esc

COORDSYS = "CoordSys Earth Projection 1, 104"  # longitude/latitude, WGS 84
RED = 16711680


def _header(columns: list[str]) -> str:
    cols = "".join(f"  {c}\n" for c in columns)
    return (
        "Version 300\n"
        'Charset "WindowsCyrillic"\n'
        'Delimiter ","\n'
        f"{COORDSYS}\n"
        f"Columns {len(columns)}\n{cols}"
        "Data\n\n"
    )


def _write(path: Path, mif: str, mid: str) -> list[Path]:
    path.with_suffix(".mif").write_text(mif, encoding=ENCODING, newline="\r\n")
    path.with_suffix(".mid").write_text(mid, encoding=ENCODING, newline="\r\n")
    return [path.with_suffix(".mif"), path.with_suffix(".mid")]


def write_boundary(boundary: Boundary, outdir: Path, basename: str) -> list[Path]:
    """Write ``<basename>_boundary`` (one region) and ``<basename>_points`` layers."""
    outdir.mkdir(parents=True, exist_ok=True)
    name = _esc(_encodable(boundary.title))
    ring = boundary.ring

    mif = _header(["name Char(254)", "points Integer", "area_ha Float", "perimeter_m Float"])
    mif += f"Region 1\n  {len(ring) + 1}\n"
    mif += "".join(f"{p.lon:.8f} {p.lat:.8f}\n" for p in ring + ring[:1])
    mif += f"    Pen (2,2,{RED})\n    Brush (1,0,16777215)\n"
    mid = f'"{name}",{len(ring)},{boundary.area_m2 / 1e4:.4f},{boundary.perimeter_m:.1f}\n'
    files = _write(outdir / f"{basename}_boundary", mif, mid)

    mif = _header(["label Char(16)", "lat Float", "lon Float"])
    mid = ""
    for p in boundary.points:
        mif += f"Point {p.lon:.8f} {p.lat:.8f}\n    Symbol (34,{RED},8)\n"
        mid += f'"{_esc(_encodable(p.label))}",{p.lat:.8f},{p.lon:.8f}\n'
    return files + _write(outdir / f"{basename}_points", mif, mid)

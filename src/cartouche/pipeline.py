"""End-to-end conversion: document → objects → sheets → files."""

from __future__ import annotations

import logging
import tempfile
from dataclasses import dataclass, field, replace
from pathlib import Path

from cartouche.extract import read_pdf
from cartouche.geo import find_boundaries
from cartouche.layout import LayoutOptions, build_objects
from cartouche.model import DocObject
from cartouche.names import slug
from cartouche.writers.mapinfo.mif import sheet_basename, write_sheet

log = logging.getLogger(__name__)

DOCUMENT_SUFFIXES = {".docx", ".doc", ".odt", ".rtf"}


@dataclass
class ConvertOptions:
    layout: LayoutOptions = field(default_factory=LayoutOptions)
    targets: tuple[str, ...] = ("mapinfo",)
    scale: float = 10_000
    font: str | None = None  # force a font family in the output
    line_width: float | None = None  # force table line width, pt
    preview: bool = False
    boundaries: bool = True  # boundary + corner-point layers from coordinate tables
    soffice: str | None = None


@dataclass
class Result:
    objects: list[DocObject]
    files: list[Path]


def ensure_pdf(src: Path, workdir: Path, soffice: str | None = None) -> Path:
    if src.suffix.lower() == ".pdf":
        return src
    if src.suffix.lower() not in DOCUMENT_SUFFIXES:
        raise ValueError(f"unsupported input: {src.name} (expected PDF, DOCX or ODT)")
    from cartouche.render.soffice import find_soffice, to_pdf

    exe = find_soffice(soffice)
    if exe is None:
        raise RuntimeError(
            "LibreOffice not found. Export the document to PDF from Word/LibreOffice "
            "and pass the PDF, or install LibreOffice."
        )
    log.info("rendering %s with %s", src.name, exe)
    return to_pdf(src, workdir, exe)


def convert(src: Path, outdir: Path, opts: ConvertOptions | None = None) -> Result:
    opts = opts or ConvertOptions()
    src, outdir = Path(src), Path(outdir)
    with tempfile.TemporaryDirectory(prefix="cartouche-") as tmp:
        pdf = ensure_pdf(src, Path(tmp), opts.soffice)
        items, breaks = read_pdf(pdf)
    objects = build_objects(items, opts.layout, default_title=src.stem, breaks=breaks)
    files: list[Path] = []
    used: set[str] = set()
    for obj in objects:
        folder = slug(obj.title)
        while folder in used:
            folder += "_"
        used.add(folder)
        objdir = outdir / folder
        for n, sheet in enumerate(obj.sheets, 1):
            base = sheet_basename(obj.title, n, sheet.name)
            if "mapinfo" in opts.targets:
                files += write_sheet(
                    sheet,
                    objdir,
                    base,
                    scale=opts.scale,
                    font=opts.font,
                    line_width=opts.line_width,
                )
            if "qgis" in opts.targets:
                from cartouche.writers.qgis.qpt import write_sheet as write_qpt

                files += write_qpt(sheet, objdir, base, font=opts.font)
            if opts.preview:
                from cartouche.preview import render_png

                objdir.mkdir(parents=True, exist_ok=True)
                files.append(render_png(sheet, objdir / f"{base}_preview.png"))
        if opts.boundaries:
            files += _write_boundaries(obj, objdir, opts.targets)
    return Result(objects, files)


def _write_boundaries(obj: DocObject, objdir: Path, targets: tuple[str, ...]) -> list[Path]:
    """Boundary and corner-point layers for each coordinates table of the object."""
    found = find_boundaries(obj.blocks)
    obj.boundaries = [replace(b, title=obj.title) for b in found]
    files: list[Path] = []
    for k, boundary in enumerate(obj.boundaries, 1):
        base = slug(obj.title) + (f"_{k}" if len(found) > 1 else "")
        if "mapinfo" in targets:
            from cartouche.writers.mapinfo.geo import write_boundary

            files += write_boundary(boundary, objdir, base)
        if "qgis" in targets:
            from cartouche.writers.qgis.gpkg import write_gpkg

            files.append(write_gpkg(boundary, objdir / f"{base}_boundary.gpkg"))
    return files

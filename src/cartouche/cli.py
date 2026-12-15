"""Command-line interface."""

from __future__ import annotations

import argparse
import logging
import sys
from collections import Counter
from pathlib import Path

from cartouche import __version__


def _cmd_inspect(args: argparse.Namespace) -> int:
    import pdfplumber

    with pdfplumber.open(args.pdf) as pdf:
        print(f"{args.pdf}: {len(pdf.pages)} pages")
        fonts: Counter[tuple[str, float]] = Counter()
        for i, page in enumerate(pdf.pages, 1):
            for c in page.chars:
                fonts[(c["fontname"].split("+")[-1], round(c["size"], 1))] += 1
            first = (page.extract_text() or "").strip().split("\n")[0][:60]
            print(
                f"  p{i:<3} {page.width:.0f}x{page.height:.0f}pt  lines={len(page.lines):<4} "
                f"rects={len(page.rects):<3} images={len(page.images):<2} {first}"
            )
        print("fonts:")
        for (name, size), n in fonts.most_common():
            print(f"  {name} {size}pt: {n} chars")
    return 0


def _cmd_convert(args: argparse.Namespace) -> int:
    from cartouche.layout import LayoutOptions
    from cartouche.pipeline import ConvertOptions, convert

    layout = LayoutOptions(split_by=args.split_by, header_start=args.header_start)
    opts = ConvertOptions(
        layout=layout,
        targets=tuple(args.target or ["mapinfo"]),
        scale=args.scale,
        font=args.font,
        preview=args.preview,
        soffice=args.soffice,
    )
    result = convert(args.input, args.output, opts)
    for obj in result.objects:
        kinds = Counter(b.kind for b in obj.blocks)
        sizes = ", ".join(
            f"{s.name} {s.width * 2.54 / 72:.1f}x{s.height * 2.54 / 72:.1f} cm" for s in obj.sheets
        )
        print(f"{obj.title}: {dict(kinds)}; {sizes}")
    print(f"{len(result.files)} files written to {args.output}")
    return 0


def _cmd_doctor(_: argparse.Namespace) -> int:
    from cartouche.render.soffice import find_soffice

    soffice = find_soffice()
    print(f"cartouche {__version__}, Python {sys.version.split()[0]}, {sys.platform}")
    print(f"LibreOffice: {soffice or 'not found (only needed for .docx/.odt input)'}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="cartouche",
        description="Vector map tables and text from Word/PDF documents for MapInfo and QGIS.",
    )
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("convert", help="convert a PDF (or DOCX/ODT) into GIS map elements")
    sp.add_argument("input", type=Path, help="PDF exported from Word/LibreOffice, or DOCX/ODT")
    sp.add_argument("-o", "--output", type=Path, default=Path("out"), help="output folder")
    sp.add_argument(
        "-t", "--target", action="append", choices=["mapinfo"], help="output format (repeatable)"
    )
    sp.add_argument(
        "--split-by", metavar="REGEX", help="object title rule; group 1 names the object folder"
    )
    sp.add_argument(
        "--header-start", metavar="REGEX", help="line where an object's content ends (title page)"
    )
    sp.add_argument("--scale", type=float, default=10_000, help="map frame scale (default 10000)")
    sp.add_argument("--font", help="force this font family in the output")
    sp.add_argument("--preview", action="store_true", help="also render PNG previews")
    sp.add_argument("--soffice", help="path to LibreOffice soffice (for DOCX/ODT input)")
    sp.set_defaults(func=_cmd_convert)

    sp = sub.add_parser("inspect", help="summarize a PDF: pages, table lines, images, fonts")
    sp.add_argument("pdf", type=Path)
    sp.set_defaults(func=_cmd_inspect)

    sp = sub.add_parser("doctor", help="check the environment")
    sp.set_defaults(func=_cmd_doctor)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    logging.getLogger("cartouche").setLevel(logging.INFO)
    try:
        return args.func(args)
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

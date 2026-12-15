"""Command-line interface."""

from __future__ import annotations

import argparse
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

    sp = sub.add_parser("inspect", help="summarize a PDF: pages, table lines, images, fonts")
    sp.add_argument("pdf", type=Path)
    sp.set_defaults(func=_cmd_inspect)

    sp = sub.add_parser("doctor", help="check the environment")
    sp.set_defaults(func=_cmd_doctor)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())

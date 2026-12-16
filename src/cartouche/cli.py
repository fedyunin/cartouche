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


def _options(args: argparse.Namespace):
    """Options from the project config, then the command line on top."""
    from cartouche.config import find_config, load_config
    from cartouche.pipeline import ConvertOptions

    path = None if args.no_config else (args.config or find_config(args.input))
    if path is not None:
        print(f"config: {path}")
        opts = load_config(path)
    else:
        opts = ConvertOptions()
    lay = opts.layout
    if args.split_by is not None:
        lay.split_by = args.split_by or None
    if args.header_start is not None:
        lay.header_start = args.header_start or None
    if args.target:
        opts.targets = tuple(args.target)
    for name in ("scale", "font", "soffice", "line_width"):
        if getattr(args, name) is not None:
            setattr(opts, name, getattr(args, name))
    if args.preview:
        opts.preview = True
    if args.drop_table_numbers:
        lay.cleanup.caption_numbers = "drop"
    if args.no_boundaries:
        opts.boundaries = False
    if args.no_workspace:
        opts.workspace = False
    return opts


def _cmd_convert(args: argparse.Namespace) -> int:
    from cartouche.pipeline import convert

    result = convert(args.input, args.output, _options(args))
    for obj in result.objects:
        kinds = Counter(b.kind for b in obj.blocks)
        sizes = ", ".join(
            f"{s.name} {s.width * 2.54 / 72:.1f}x{s.height * 2.54 / 72:.1f} cm" for s in obj.sheets
        )
        print(f"{obj.title}: {dict(kinds)}; {sizes}")
        for b in obj.boundaries:
            print(
                f"  boundary: {len(b.ring)} points, {b.area_m2 / 1e4:.4f} ha, "
                f"perimeter {b.perimeter_m:.1f} m"
            )
    print(f"{len(result.files)} files written to {args.output}")
    return 0


def _cmd_init(args: argparse.Namespace) -> int:
    from cartouche.config import CONFIG_NAME, TEMPLATE

    path = args.path / CONFIG_NAME if args.path.is_dir() else args.path
    if path.exists() and not args.force:
        print(f"error: {path} already exists (use --force to overwrite)", file=sys.stderr)
        return 1
    path.write_text(TEMPLATE, encoding="utf-8")
    print(f"wrote {path}")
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
        "-t",
        "--target",
        action="append",
        choices=["mapinfo", "qgis"],
        help="output format (repeatable): mapinfo, qgis",
    )
    sp.add_argument(
        "--split-by", metavar="REGEX", help="object title rule; group 1 names the object folder"
    )
    sp.add_argument(
        "--header-start", metavar="REGEX", help="line where an object's content ends (title page)"
    )
    sp.add_argument("--scale", type=float, help="map frame scale (default 10000)")
    sp.add_argument("--font", help="force this font family in the output")
    sp.add_argument("--line-width", type=float, help="force table line width, pt")
    sp.add_argument(
        "--drop-table-numbers",
        action="store_true",
        help='remove "Таблица N." from table captions',
    )
    sp.add_argument(
        "--no-boundaries",
        action="store_true",
        help="do not write boundary/point layers from coordinate tables",
    )
    sp.add_argument(
        "--no-workspace", action="store_true", help="do not write the MapInfo workspace (.WOR)"
    )
    sp.add_argument("--preview", action="store_true", help="also render PNG previews")
    sp.add_argument("--soffice", help="path to LibreOffice soffice (for DOCX/ODT input)")
    cfg = sp.add_mutually_exclusive_group()
    cfg.add_argument(
        "-c",
        "--config",
        type=Path,
        help="project settings (default: cartouche.toml next to the input or in this folder)",
    )
    cfg.add_argument("--no-config", action="store_true", help="ignore cartouche.toml")
    sp.set_defaults(func=_cmd_convert)

    sp = sub.add_parser("init", help="write a cartouche.toml template with all settings")
    sp.add_argument("path", type=Path, nargs="?", default=Path("."), help="folder or file")
    sp.add_argument("--force", action="store_true", help="overwrite an existing file")
    sp.set_defaults(func=_cmd_init)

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

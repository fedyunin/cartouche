"""Project configuration: ``cartouche.toml``.

One file per project keeps the split rule, style and cleanup rules, so a whole set of
documents converts the same way. Command-line options override the file.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

from cartouche.cleanup import CAPTION_NUMBERS
from cartouche.pipeline import ConvertOptions

CONFIG_NAME = "cartouche.toml"
TARGETS = ("mapinfo", "qgis")

TEMPLATE = """\
# Cartouche project settings. Values left empty use the defaults.
# Regular expressions use Python syntax; write them in single quotes.

[split]
# Line that starts a new object (output folder). Group 1 names the object.
title = ''            # e.g. 'ПИТОМНИК «(.+?)»'
# Line where an object's content ends, e.g. the next title page.
end = ''              # e.g. 'РАБОЧИЙ ПРОЕКТ'

[detect]
# Bold line that starts a scheme (caption + picture + notes).
scheme_caption = '^(Схема|Scheme)\\s'
# Line marking the second part of a table, attached to the right of the first part.
continuation = '^\\s*(продолжение таблицы|окончание таблицы|table continued|continued)\\b'

[style]
scale = 10000         # map frame scale: 1:10000 prints the sheet at its original size
font = ''             # force one font family, e.g. 'Arial'; empty keeps the document's fonts
line_width = 0        # force table line width, pt; 0 keeps the document's widths

[layout]
block_gap = 15        # vertical gap, pt, that separates blocks in the document
sheet_gap = 22        # gap, pt, between tables on a sheet
scheme_columns = 0    # schemes per row; 0 = auto (2 in a row, 2x2, then 3 columns)

[cleanup]
strip_leading_punctuation = true   # ". Почвенная легенда" -> "Почвенная легенда"
caption_numbers = 'keep'           # 'drop': "Таблица 8. Легенда" -> "Легенда"
# Lines matching any of these are removed.
drop = []
# Replacements applied to every line, in order.
# replace = [ { find = '\\s+га$', with = ', га' } ]
replace = []

[geo]
# From a table of corner-point coordinates (latitude/longitude columns, decimal degrees
# or degrees-minutes-seconds) write boundary and point layers in WGS 84:
# MIF for MapInfo, GeoPackage for QGIS.
boundaries = true

[output]
targets = ['mapinfo']  # 'mapinfo', 'qgis' (layout template .qpt, QGIS 3.40+)
workspace = true      # MapInfo: a .WOR per object with map windows and layouts
preview = false       # also write PNG previews
soffice = ''          # path to LibreOffice, only for DOCX/ODT input
"""


def _regex(v: Any, key: str) -> str:
    if not isinstance(v, str):
        raise ValueError(f"{key}: expected a string")
    try:
        re.compile(v)
    except re.error as exc:
        raise ValueError(f"{key}: bad regular expression {v!r}: {exc}") from None
    return v


def _str(v: Any, key: str) -> str:
    if not isinstance(v, str):
        raise ValueError(f"{key}: expected a string")
    return v


def _num(v: Any, key: str) -> float:
    if isinstance(v, bool) or not isinstance(v, int | float):
        raise ValueError(f"{key}: expected a number")
    if v < 0:
        raise ValueError(f"{key}: must not be negative")
    return float(v)


def _int(v: Any, key: str) -> int:
    if isinstance(v, bool) or not isinstance(v, int) or v < 0:
        raise ValueError(f"{key}: expected a whole number >= 0")
    return v


def _bool(v: Any, key: str) -> bool:
    if not isinstance(v, bool):
        raise ValueError(f"{key}: expected true or false")
    return v


def _regex_list(v: Any, key: str) -> list[str]:
    if not isinstance(v, list):
        raise ValueError(f"{key}: expected a list of strings")
    return [_regex(x, f"{key}[{n}]") for n, x in enumerate(v)]


def _replace_list(v: Any, key: str) -> list[tuple[str, str]]:
    if not isinstance(v, list):
        raise ValueError(f"{key}: expected a list of {{ find = ..., with = ... }}")
    out = []
    for n, x in enumerate(v):
        k = f"{key}[{n}]"
        if not isinstance(x, dict) or set(x) - {"find", "with"} or "find" not in x:
            raise ValueError(f"{k}: expected {{ find = '...', with = '...' }}")
        out.append((_regex(x["find"], f"{k}.find"), _str(x.get("with", ""), f"{k}.with")))
    return out


def _choice(options: tuple[str, ...]):
    def check(v: Any, key: str) -> str:
        if v not in options:
            raise ValueError(f"{key}: expected one of {', '.join(options)}")
        return v

    return check


def _targets(v: Any, key: str) -> tuple[str, ...]:
    if isinstance(v, str):
        v = [v]
    if not isinstance(v, list) or not v:
        raise ValueError(f"{key}: expected a list of formats")
    return tuple(_choice(TARGETS)(x, key) for x in v)


# (section, key) -> (where, attribute, parser); empty strings / zero mean "default"
_KEYS = {
    ("split", "title"): ("layout", "split_by", _regex),
    ("split", "end"): ("layout", "header_start", _regex),
    ("detect", "scheme_caption"): ("layout", "scheme_caption", _regex),
    ("detect", "continuation"): ("layout", "continuation", _regex),
    ("layout", "block_gap"): ("layout", "block_gap", _num),
    ("layout", "sheet_gap"): ("layout", "sheet_gap", _num),
    ("layout", "scheme_columns"): ("layout", "scheme_columns", _int),
    ("style", "scale"): ("opts", "scale", _num),
    ("style", "font"): ("opts", "font", _str),
    ("style", "line_width"): ("opts", "line_width", _num),
    ("cleanup", "strip_leading_punctuation"): ("cleanup", "strip_leading_punctuation", _bool),
    ("cleanup", "caption_numbers"): ("cleanup", "caption_numbers", _choice(CAPTION_NUMBERS)),
    ("cleanup", "drop"): ("cleanup", "drop", _regex_list),
    ("cleanup", "replace"): ("cleanup", "replace", _replace_list),
    ("geo", "boundaries"): ("opts", "boundaries", _bool),
    ("output", "targets"): ("opts", "targets", _targets),
    ("output", "workspace"): ("opts", "workspace", _bool),
    ("output", "preview"): ("opts", "preview", _bool),
    ("output", "soffice"): ("opts", "soffice", _str),
}
_OPTIONAL = {"split_by", "header_start", "font", "soffice", "line_width"}  # "" / 0 → None


def parse_config(data: dict[str, Any], opts: ConvertOptions | None = None) -> ConvertOptions:
    opts = opts or ConvertOptions()
    targets = {"opts": opts, "layout": opts.layout, "cleanup": opts.layout.cleanup}
    for section, values in data.items():
        if not isinstance(values, dict):
            raise ValueError(f"[{section}]: unknown setting")
        for key, raw in values.items():
            spec = _KEYS.get((section, key))
            if spec is None:
                raise ValueError(f"{section}.{key}: unknown setting")
            where, attr, parse = spec
            value = parse(raw, f"{section}.{key}")
            if attr in _OPTIONAL and not value:
                value = None
            if attr == "scale" and not value:
                raise ValueError(f"{section}.{key}: must be greater than 0")
            setattr(targets[where], attr, value)
    return opts


def load_config(path: Path, opts: ConvertOptions | None = None) -> ConvertOptions:
    path = Path(path)
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"{path}: {exc}") from None
    try:
        return parse_config(data, opts)
    except ValueError as exc:
        raise ValueError(f"{path}: {exc}") from None


def find_config(src: Path) -> Path | None:
    """``cartouche.toml`` next to the input document, else in the current folder."""
    for folder in (Path(src).resolve().parent, Path.cwd()):
        p = folder / CONFIG_NAME
        if p.is_file():
            return p
    return None

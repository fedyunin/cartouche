"""Map PDF font names to the family names GIS software expects."""

from __future__ import annotations

import re

# PDF base font (style suffix stripped) -> family installed on Windows
_KNOWN = {
    "timesnewroman": "Times New Roman",
    "timesnewromanps": "Times New Roman",
    "times": "Times New Roman",
    "liberationserif": "Times New Roman",
    "arial": "Arial",
    "arialmt": "Arial",
    "helvetica": "Arial",
    "liberationsans": "Arial",
    "arimo": "Arial",
    "tinos": "Times New Roman",
    "carlito": "Calibri",
    "calibri": "Calibri",
    "caladea": "Cambria",
    "cambria": "Cambria",
    "couriernew": "Courier New",
    "liberationmono": "Courier New",
    "cousine": "Courier New",
    "dejavusans": "DejaVu Sans",
}

_STYLE = re.compile(r"[-,]?(Bold|Italic|Oblique|Regular|Book|Medium|Semibold|Light)+", re.I)


def parse_font(pdf_name: str) -> tuple[str, bool, bool]:
    """Return (family, bold, italic) for a PDF font name like ``AAAAAA+TimesNewRomanPS-BoldMT``."""
    name = pdf_name.split("+", 1)[-1]
    lower = name.lower()
    bold = "bold" in lower or "black" in lower or "heavy" in lower
    italic = "italic" in lower or "oblique" in lower
    base = name.split("-", 1)[0].split(",", 1)[0]
    base = _STYLE.sub("", base)
    base = re.sub(r"(PSMT|MT|PS)$", "", base)
    family = _KNOWN.get(base.lower())
    if family is None:
        family = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", base) or name
    return family, bold, italic

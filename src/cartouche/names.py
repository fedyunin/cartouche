"""Safe ASCII file names (MapInfo 15 dislikes non-ASCII paths)."""

from __future__ import annotations

import re

_CYR = "абвгдеёжзийклмнопрстуфхцчшщъыьэюяәғқңөұүһі"
_LAT = "a b v g d e e zh z i y k l m n o p r s t u f h ts ch sh sch - y - e yu ya a g k n o u u h i"
_TR = {c: ("" if t == "-" else t) for c, t in zip(_CYR, _LAT.split(), strict=True)}


def slug(text: str, max_len: int = 40) -> str:
    s = "".join(_TR.get(c, c) for c in text.lower())
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s[:max_len].rstrip("_") or "object"

"""Internal geometry model.

All coordinates are in PDF points with the y axis pointing down (like PDF/pdfplumber
``top``/``bottom``). Writers convert to their own units and orientation.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Union

if TYPE_CHECKING:
    from PIL.Image import Image as PILImage

    from cartouche.geo import Boundary


@dataclass(frozen=True)
class Line:
    x0: float
    top: float
    x1: float
    bottom: float
    width: float = 0.5  # stroke width, pt

    @property
    def horizontal(self) -> bool:
        return abs(self.bottom - self.top) < 0.1

    @property
    def vertical(self) -> bool:
        return abs(self.x1 - self.x0) < 0.1

    def moved(self, dx: float, dy: float) -> Line:
        return replace(
            self, x0=self.x0 + dx, x1=self.x1 + dx, top=self.top + dy, bottom=self.bottom + dy
        )


@dataclass(frozen=True)
class Text:
    """One line of text (a phrase): words on the same baseline with the same font."""

    text: str
    x0: float
    top: float
    x1: float
    bottom: float
    size: float
    font: str  # family name, e.g. "Times New Roman"
    bold: bool = False
    italic: bool = False

    def moved(self, dx: float, dy: float) -> Text:
        return replace(
            self, x0=self.x0 + dx, x1=self.x1 + dx, top=self.top + dy, bottom=self.bottom + dy
        )


@dataclass(frozen=True, eq=False)
class Picture:
    x0: float
    top: float
    x1: float
    bottom: float
    image: PILImage = field(repr=False)

    def moved(self, dx: float, dy: float) -> Picture:
        return replace(
            self, x0=self.x0 + dx, x1=self.x1 + dx, top=self.top + dy, bottom=self.bottom + dy
        )


Item = Union[Line, Text, Picture]  # noqa: UP007


@dataclass
class Block:
    kind: str  # "table" | "text" | "scheme"
    items: list[Item]
    title: str = ""

    @property
    def x0(self) -> float:
        return min(i.x0 for i in self.items)

    @property
    def x1(self) -> float:
        return max(i.x1 for i in self.items)

    @property
    def top(self) -> float:
        return min(i.top for i in self.items)

    @property
    def bottom(self) -> float:
        return max(i.bottom for i in self.items)

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def height(self) -> float:
        return self.bottom - self.top


@dataclass
class Sheet:
    """A laid-out sheet: items with coordinates starting at (0, 0)."""

    name: str
    items: list[Item]
    blocks: list[Block] = field(default_factory=list)  # the blocks as placed on the sheet

    @property
    def width(self) -> float:
        return max((i.x1 for i in self.items), default=0.0)

    @property
    def height(self) -> float:
        return max((i.bottom for i in self.items), default=0.0)


@dataclass
class DocObject:
    """A part of the document (e.g. one nursery) that gets its own output folder."""

    title: str
    blocks: list[Block]
    sheets: list[Sheet] = field(default_factory=list)
    boundaries: list[Boundary] = field(default_factory=list)  # corner-point tables

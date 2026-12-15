"""Clean up Word leftovers in the extracted text.

Only captions are touched by the built-in rules (text above a table, scheme captions, free
text blocks): inside table cells a leading ", га" is a wrapped header, not junk.
User rules (``replace``, ``drop``) apply to every text line.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace

from cartouche.model import Block, Item, Line, Text

# ". Почвенная легенда": a caption whose number was deleted by hand
LEADING_PUNCT = re.compile(r"^\s*[.,;:]+\s*(?=[«\"(]?[A-ZА-ЯЁӘҒҚҢӨҰҮҺІ])")
# "Таблица 8. ", "Table 2.1 – "
TABLE_NUMBER = re.compile(r"^\s*(Таблица|Кесте|Table)\s*№?\s*\d+(?:[.\-]\d+)*\s*[.:\-–—]?\s*")

CAPTION_NUMBERS = ("keep", "drop")


@dataclass
class CleanupOptions:
    strip_leading_punctuation: bool = True
    caption_numbers: str = "keep"  # keep | drop ("Таблица 8. Легенда" → "Легенда")
    replace: list[tuple[str, str]] = field(default_factory=list)  # (regex, replacement)
    drop: list[str] = field(default_factory=list)  # regexes: remove matching lines


def _retext(t: Text, new: str) -> Text:
    """Change the text keeping the phrase centred where it was."""
    if new == t.text:
        return t
    width = (t.x1 - t.x0) * len(new) / max(len(t.text), 1)
    mid = (t.x0 + t.x1) / 2
    return replace(t, text=new, x0=mid - width / 2, x1=mid + width / 2)


def _clean_caption(text: str, opts: CleanupOptions) -> str:
    if opts.caption_numbers == "drop":
        stripped = TABLE_NUMBER.sub("", text)
        if stripped.strip():
            text = stripped
    if opts.strip_leading_punctuation:
        text = LEADING_PUNCT.sub("", text)
    return text


def _captions(block: Block) -> set[int]:
    """ids of the block's caption lines."""
    texts = [i for i in block.items if isinstance(i, Text)]
    if block.kind == "text":
        return {id(t) for t in texts}
    if block.kind == "scheme":
        return {id(t) for t in texts if t.text == block.title}
    hl = [i.top for i in block.items if isinstance(i, Line) and i.horizontal]
    if not hl:
        return set()
    first = min(hl)
    return {id(t) for t in texts if t.bottom <= first + 0.5}


def clean_block(block: Block, opts: CleanupOptions) -> Block:
    caps = _captions(block)
    subs = [(re.compile(p), r) for p, r in opts.replace]
    drops = [re.compile(p) for p in opts.drop]
    items: list[Item] = []
    title = block.title
    for it in block.items:
        if isinstance(it, Text):
            text = it.text
            if id(it) in caps:
                text = _clean_caption(text, opts)
            for rx, repl in subs:
                text = rx.sub(repl, text)
            if not text.strip() or any(rx.search(text) for rx in drops):
                continue
            if it.text == block.title:
                title = text
            it = _retext(it, text)
        items.append(it)
    return Block(block.kind, items, title=title)

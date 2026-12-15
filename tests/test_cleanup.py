import pytest

from cartouche.cleanup import CleanupOptions, clean_block
from cartouche.model import Block, Line, Text


def _t(text, top, x0=100.0, bold=False):
    return Text(text, x0, top, x0 + 6 * len(text), top + 12, 12, "Times New Roman", bold)


def _table(caption, cell=", га"):
    return Block(
        "table",
        [
            _t(caption, 0),
            Line(50, 20, 400, 20),
            Line(50, 40, 400, 40),
            Line(50, 20, 50, 40),
            _t(cell, 24),
        ],
    )


def _texts(block):
    return [i.text for i in block.items if isinstance(i, Text)]


@pytest.mark.parametrize(
    "caption, expected",
    [
        (". Почвенная легенда", "Почвенная легенда"),
        (", Почвенная легенда", "Почвенная легенда"),
        ("Почвенная легенда", "Почвенная легенда"),
        (". «Кавычки»", "«Кавычки»"),
        (".5 га", ".5 га"),  # a number, not a leftover
        (", га", ", га"),  # lowercase: a wrapped header
    ],
)
def test_leading_punctuation(caption, expected):
    assert _texts(clean_block(_table(caption), CleanupOptions()))[0] == expected


def test_cells_are_not_touched():
    out = clean_block(_table(". Легенда", cell=". Итого"), CleanupOptions())
    assert _texts(out) == ["Легенда", ". Итого"]


def test_caption_stays_centred():
    before = _table(". Почвенная легенда").items[0]
    after = clean_block(_table(". Почвенная легенда"), CleanupOptions()).items[0]
    assert after.x1 - after.x0 < before.x1 - before.x0
    assert after.x0 + after.x1 == pytest.approx(before.x0 + before.x1)


@pytest.mark.parametrize(
    "caption, expected",
    [
        ("Таблица 8. Почвенная легенда", "Почвенная легенда"),
        ("Таблица 2.1 – Показатели", "Показатели"),
        ("Table 3: Areas", "Areas"),
        ("Таблица 8", "Таблица 8"),  # nothing left after the number: keep
    ],
)
def test_drop_table_numbers(caption, expected):
    opts = CleanupOptions(caption_numbers="drop")
    assert _texts(clean_block(_table(caption), opts))[0] == expected


def test_keep_table_numbers_by_default():
    assert _texts(clean_block(_table("Таблица 8. Легенда"), CleanupOptions()))[0] == (
        "Таблица 8. Легенда"
    )


def test_user_rules_apply_everywhere():
    opts = CleanupOptions(replace=[(r"^, га$", "га")], drop=[r"^Легенда$"])
    assert _texts(clean_block(_table("Легенда"), opts)) == ["га"]


def test_scheme_title_follows_its_caption():
    cap = _t(". Схема посадки", 0, bold=True)
    block = Block("scheme", [cap, _t(". Примечание", 20)], title=cap.text)
    out = clean_block(block, CleanupOptions())
    assert out.title == "Схема посадки"
    assert _texts(out) == ["Схема посадки", ". Примечание"]


def test_block_can_become_empty():
    block = Block("text", [_t("мусор", 0)])
    assert clean_block(block, CleanupOptions(drop=["мусор"])).items == []

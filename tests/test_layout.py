from itertools import pairwise

from cartouche.model import Picture, Text


def _text(items, value):
    return next(i for i in items if isinstance(i, Text) and i.text == value)


def test_objects_are_split_by_title(sample_objects):
    assert list(sample_objects) == ["АЛЬФА", "БЕТА"]


def test_title_pages_are_excluded(sample_objects):
    for obj in sample_objects.values():
        for sheet in obj.sheets:
            assert not any(
                isinstance(i, Text) and ("РАБОЧИЙ ПРОЕКТ" in i.text or "УЧАСТОК" in i.text)
                for i in sheet.items
            )


def test_blocks(sample_objects):
    kinds = [b.kind for b in sample_objects["АЛЬФА"].blocks]
    assert kinds == ["table", "table", "scheme"]
    assert [b.kind for b in sample_objects["БЕТА"].blocks] == ["table"]


def test_continuation_is_attached_row_by_row(sample_objects):
    table = sample_objects["АЛЬФА"].blocks[0]
    items = table.items
    assert not any(isinstance(i, Text) and "продолжение" in i.text for i in items)
    # field numbers of both parts sit on one row, to the right of each other
    one, four = _text(items, "1"), _text(items, "4")
    assert abs(one.bottom - four.bottom) < 1
    assert four.x0 > _text(items, "3").x1
    # values land in the right rows of the left part
    school, val = _text(items, "Школьное отделение"), _text(items, "0,50")
    assert abs(school.bottom - val.bottom) < 1


def test_scheme_block(sample_objects):
    scheme = sample_objects["АЛЬФА"].blocks[-1]
    assert scheme.title == "Схема посадки сосны"
    assert sum(isinstance(i, Picture) for i in scheme.items) == 1
    notes = sorted(
        (i for i in scheme.items if isinstance(i, Text) and "Показатель" in i.text),
        key=lambda t: t.top,
    )
    assert len(notes) == 29
    # notes ran over two page breaks; the page gaps are closed
    pitches = [b.top - a.top for a, b in pairwise(notes)]
    assert max(pitches) - min(pitches) < 2


def test_sheets_start_at_origin(sample_objects):
    for obj in sample_objects.values():
        for sheet in obj.sheets:
            assert min(i.x0 for i in sheet.items) >= -0.01
            assert min(i.top for i in sheet.items) >= -0.01
    assert [s.name for s in sample_objects["АЛЬФА"].sheets] == ["tables", "schemes"]

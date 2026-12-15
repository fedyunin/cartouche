from cartouche.extract import read_pages
from cartouche.model import Line, Picture, Text
from tests.conftest import SAMPLE


def texts(items):
    return [i for i in items if isinstance(i, Text)]


def test_pages_and_fonts():
    pages = read_pages(SAMPLE)
    assert len(pages) == 8
    first = texts(pages[0].items)
    assert any(t.text == "РАБОЧИЙ ПРОЕКТ" and t.bold for t in first)
    assert {t.font for t in first} == {"Times New Roman"}


def test_picture_is_extracted_at_native_size():
    pages = read_pages(SAMPLE)
    pics = [i for p in pages for i in p.items if isinstance(i, Picture)]
    assert len(pics) == 1
    assert pics[0].image.size == (800, 450)


def test_cells_are_not_glued_together(sample_items):
    items, _ = sample_items
    row = [t.text for t in texts(items) if abs(t.top - _top_of(items, "43.133000")) < 1]
    assert row == ["33", "43.133000", "76.633000"]


def _top_of(items, text):
    return next(t.top for t in texts(items) if t.text == text)


def test_table_split_by_page_break_is_seamless(sample_items):
    items, _ = sample_items
    y32, y33 = _top_of(items, "43.132000"), _top_of(items, "43.133000")
    y31 = _top_of(items, "43.131000")
    # row 33 starts the next page, but the row pitch stays the same
    assert abs((y33 - y32) - (y32 - y31)) < 1.0
    # and the duplicated border at the seam was dropped
    hl = [i for i in items if isinstance(i, Line) and i.horizontal and y32 < i.top < y33]
    assert len(hl) == 1

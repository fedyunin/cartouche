import pytest

from cartouche.grid import Cell, table_grid
from cartouche.model import Text


def _tables(obj):
    return [table_grid(b) for b in obj.blocks if b.kind == "table"]


def test_merged_header_and_continuation(sample_objects):
    grid = _tables(sample_objects["АЛЬФА"])[0]
    assert (grid.n_rows, grid.n_cols) == (7, 8)  # continuation attached on the right
    spans = {(c.row, c.col): (c.row_span, c.col_span) for c in grid.cells}
    assert spans[(0, 0)] == (2, 1)  # "Наименование" over two rows
    assert spans[(0, 2)] == (1, 3)  # "Посевное отделение" over three columns
    assert spans[(0, 5)] == (1, 3)
    cells = {(c.row, c.col): c.content for c in grid.cells}
    assert cells[(0, 0)] == "Наименование"
    assert cells[(1, 5)] == "4"
    assert [t.text for t in grid.outside] == ["Распределение территории участка"]


def test_every_grid_cell_is_covered_once(sample_objects):
    for obj in sample_objects.values():
        for grid in _tables(obj):
            covered = [
                (r, k)
                for c in grid.cells
                for r in range(c.row, c.row + c.row_span)
                for k in range(c.col, c.col + c.col_span)
            ]
            assert sorted(covered) == [
                (r, k) for r in range(grid.n_rows) for k in range(grid.n_cols)
            ]


def test_long_table_split_by_pages(sample_objects):
    grid = _tables(sample_objects["АЛЬФА"])[1]
    assert (grid.n_rows, grid.n_cols) == (61, 3)
    assert not any(c.row_span > 1 or c.col_span > 1 for c in grid.cells)


def _cell(*lines, size=10.0, x0=105.4):
    """A cell of a 100 pt wide column at x=100 with the given text lines."""
    texts = [
        Text(s, x0, 20 + 12 * n, x0 + w, 30 + 12 * n, size, "Times New Roman")
        for n, (s, w) in enumerate(lines)
    ]
    return Cell(0, 0, texts=texts)


@pytest.mark.parametrize(
    "lines, expected",
    [
        ((("Наименовани", 88), ("е", 5)), "Наименование"),  # broken mid-word
        ((("Количеств", 85), ("о полей,", 40)), "Количество полей,"),
        ((("Сосна обыкно-", 80), ("венная", 35)), "Сосна обыкновенная"),  # hyphenated
        ((("Подготовка", 88), ("почвы", 30)), "Подготовка\nпочвы"),  # ambiguous: keep
        ((("Саженцы", 45), ("лиственных пород", 90)), "Саженцы лиственных пород"),  # soft
        ((("Google", 35), ("(широта, долгота)", 85)), "Google\n(широта, долгота)"),  # hard
        ((("Площадь", 45), (", га", 18)), "Площадь, га"),
        ((("10-10-20-", 50), ("10-40", 30)), "10-10-20-10-40"),
        ((("0,0", 15), ("2", 5)), "0,02"),
        ((("выращи", 40), ("-вания", 35)), "выращивания"),
    ],
)
def test_paragraph(lines, expected):
    assert _cell(*lines).paragraph(100) == expected


def test_paragraph_keeps_breaks_that_would_not_fit():
    cell = _cell(("10-10-20-10-20-", 85), ("10-20-10-10-40", 80))
    assert cell.paragraph(100) == "10-10-20-10-20-10-20-10-10-40"
    assert "\n" in cell.paragraph(100, fit=90) or " " in cell.paragraph(100, fit=90)

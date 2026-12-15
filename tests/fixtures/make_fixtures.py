"""Generate the synthetic test document and its PDF.

The document reproduces the quirks of real project reports, with made-up content:
objects split by title pages, tables with merged cells, a table broken by a page break,
a "table continued" part, and a scheme with a caption, a picture and notes that run onto
the next page.

Regenerate (needs python-docx and LibreOffice):

    pip install python-docx
    python tests/fixtures/make_fixtures.py

Both sample.docx and sample.pdf are committed, so the tests don't need LibreOffice.
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt
from PIL import Image, ImageDraw

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parents[1] / "src"))

from cartouche.render.soffice import find_soffice, to_pdf  # noqa: E402


def para(doc, text, bold=False, size=12, center=True):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.LEFT
    r = p.add_run(text)
    r.bold = bold
    r.font.size = Pt(size)
    return p


def title_page(doc, name):
    para(doc, "РАБОЧИЙ ПРОЕКТ", bold=True, size=16)
    para(doc, "ОРГАНИЗАЦИОННО-ХОЗЯЙСТВЕННОГО ПЛАНА УЧАСТКА", bold=True, size=14)
    para(doc, f"УЧАСТОК «{name}»", bold=True, size=14)


def fill(table, rows):
    for r, values in enumerate(rows):
        for c, v in enumerate(values):
            if v is not None:
                table.cell(r, c).text = v


def distribution_tables(doc):
    para(doc, "Распределение территории участка")
    left = doc.add_table(rows=7, cols=5, style="Table Grid")
    left.cell(0, 0).merge(left.cell(1, 0))
    left.cell(0, 1).merge(left.cell(1, 1))
    left.cell(0, 2).merge(left.cell(0, 4))
    fill(
        left,
        [
            ["Наименование", "Площадь, га", "Посевное отделение, га / № полей", None, None],
            [None, None, "1", "2", "3"],
            ["Проектная площадь", "4,25", "", "", ""],
            ["в том числе:", "", "", "", ""],
            [
                "посевное отделение (три поля по 0,02 га, с длинным пояснением)",
                "0,06",
                "0,02",
                "0,02",
                "0,02",
            ],
            ["Школьное отделение", "1,40", "", "", ""],
            ["Дороги", "0,12", "", "", ""],
        ],
    )
    doc.add_page_break()
    para(doc, "продолжение таблицы", center=False)
    right = doc.add_table(rows=7, cols=3, style="Table Grid")
    right.cell(0, 0).merge(right.cell(0, 2))
    fill(
        right,
        [
            ["Школьное отделение, га / № полей", None, None],
            ["4", "5", "6"],
            ["", "", ""],
            ["", "", ""],
            ["", "", ""],
            ["0,50", "0,60", "0,30"],
            ["", "", ""],
        ],
    )


def long_table(doc):
    para(doc, "Координаты угловых точек внешних границ участка")
    t = doc.add_table(rows=1, cols=3, style="Table Grid")
    fill(t, [["№ точки", "Широта (N)", "Долгота (E)"]])
    for n in range(1, 61):
        cells = t.add_row().cells
        cells[0].text = str(n)
        cells[1].text = f"{43.1 + n / 1000:.6f}"
        cells[2].text = f"{76.6 + n / 1000:.6f}"


def picture() -> io.BytesIO:
    img = Image.new("RGB", (800, 450), "white")
    d = ImageDraw.Draw(img)
    for x in range(100, 800, 150):
        d.rectangle((x, 100, x + 60, 400), fill=(60, 140, 60))
    d.line((50, 420, 750, 420), fill="black", width=4)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    buf.seek(0)
    return buf


def scheme(doc):
    para(doc, "Схема посадки сосны", bold=True)
    para(doc, "(рядовая)")
    doc.add_picture(picture(), width=Cm(14))
    para(doc, "Основные показатели схемы посадки:", center=False)
    for n in range(1, 30):
        para(doc, f"{n}. Показатель номер {n} – значение;", center=False)


def build(path: Path):
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(11)
    sec = doc.sections[0]
    sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = sec.page_height, sec.page_width

    title_page(doc, "АЛЬФА")
    distribution_tables(doc)
    doc.add_page_break()
    long_table(doc)
    doc.add_page_break()
    scheme(doc)

    doc.add_page_break()
    title_page(doc, "БЕТА")
    para(doc, "Площадь участка")
    t = doc.add_table(rows=3, cols=2, style="Table Grid")
    fill(t, [["Показатель", "Значение"], ["Площадь, га", "1,97"], ["Цитата", '"в кавычках"']])
    doc.save(path)


def main():
    docx = HERE / "sample.docx"
    build(docx)
    soffice = find_soffice()
    if soffice is None:
        sys.exit("LibreOffice not found")
    print(to_pdf(docx, HERE, soffice))


if __name__ == "__main__":
    main()

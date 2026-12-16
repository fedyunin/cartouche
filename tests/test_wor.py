import re

import pytest

from cartouche.cli import main
from cartouche.writers.mapinfo.wor import (
    CM_PER_PT,
    FRAME_MARGIN_CM,
    BoundaryEntry,
    SheetEntry,
    alias,
    workspace,
)

from .conftest import SAMPLE

SPLIT = ["--split-by", "УЧАСТОК «(.+?)»", "--header-start", "РАБОЧИЙ ПРОЕКТ", "--no-config"]


def _sample_wor(tmp_path, *extra) -> str:
    out = tmp_path / "out"
    assert main(["convert", str(SAMPLE), "-o", str(out), *SPLIT, *extra]) == 0
    return (out / "alfa" / "alfa.wor").read_bytes().decode("cp1251")


def test_alias():
    assert alias("medeu_1_tables") == "medeu_1_tables"
    assert alias("1_tables") == "t_1_tables"
    assert alias("a-b c") == "a_b_c"


def test_header_and_line_endings(tmp_path):
    text = _sample_wor(tmp_path)
    assert text.startswith("!Workspace\r\n!Version 600\r\n!Charset WindowsCyrillic\r\n")
    assert "\n" not in text.replace("\r\n", "")


def test_tables_are_opened_before_use(tmp_path):
    text = _sample_wor(tmp_path)
    opened: set[str] = set()
    titles: set[str] = set()
    out = tmp_path / "out" / "alfa"
    for line in text.splitlines():
        if m := re.match(r'Import "([^"]+)" Type "MIF" Into "([^"]+)"$', line):
            assert (out / m.group(1)).is_file()  # relative to the workspace
        if m := re.match(r'Open Table "([^"]+)" As (\w+) Interactive$', line):
            assert (out / m.group(1)).is_file() or m.group(1).endswith(".tab")
            opened.add(m.group(2))
        if m := re.match(r"Map From (.+)$", line):
            assert set(m.group(1).split(", ")) <= opened
        if m := re.match(r'Set Window FrontWindow\(\) Title "(.+)"$', line):
            titles.add(m.group(1))
        if m := re.match(r'  Title "(.+)" FillFrame On$', line):
            assert m.group(1) in titles  # a frame shows an existing map window
    assert "Overwrite" not in text  # never replace tables the user has edited
    assert text.count("Layout\r\n") == 2  # tables and schemes
    assert "Map From alfa_points, alfa_boundary" in text
    assert "Set Map Layer 1 Label Position Above Right With num Auto On Overlap On" in text


def test_frame_prints_at_the_scale():
    sheet = SheetEntry("s_1_tables", "S: tables", width_pt=720, height_pt=360)
    text = workspace([sheet], [], scale=25_000)
    frame_w = 720 * CM_PER_PT + 2 * FRAME_MARGIN_CM  # 27.4 cm
    zoom = float(re.search(r'Zoom ([\d.]+) Units "m"', text).group(1))
    assert zoom == pytest.approx(frame_w / 100 * 25_000, abs=0.01)  # 1 cm on paper = 250 m
    k = 0.0254 / 72 * 25_000
    cx, cy = map(float, re.search(r"Center \(([-\d.]+),([-\d.]+)\)", text).groups())
    assert (cx, cy) == pytest.approx((360 * k, -180 * k), abs=0.001)  # the sheet's middle
    x0, y0, x1, y1 = map(
        float, re.search(r"Create Frame \(([\d.]+),([\d.]+)\) \(([\d.]+),([\d.]+)\)", text).groups()
    )
    assert x1 - x0 == pytest.approx(frame_w, abs=0.001)
    assert y1 - y0 == pytest.approx(360 * CM_PER_PT + 2 * FRAME_MARGIN_CM, abs=0.001)
    assert "Orientation Landscape" in text
    assert 'Title "S: tables 1:25000"' in text


def test_rasters_are_under_the_sheet_layer():
    sheet = SheetEntry("s_2_schemes", "S: schemes", 100, 100, ["s_2_schemes_img01.tab"])
    text = workspace([sheet], [BoundaryEntry("s", "S: boundary")])
    assert "Map From s_2_schemes, s_2_schemes_img01\n" in text
    assert 'Open Table "s_2_schemes_img01.tab" As s_2_schemes_img01 Interactive' in text
    assert "CoordSys Earth Projection 1, 104\n  Zoom Entire" in text


def test_cli_targets_and_switch(tmp_path):
    out = tmp_path / "q"
    assert main(["convert", str(SAMPLE), "-o", str(out), "-t", "qgis", *SPLIT]) == 0
    assert not list(out.rglob("*.wor"))
    out = tmp_path / "n"
    assert main(["convert", str(SAMPLE), "-o", str(out), "--no-workspace", *SPLIT]) == 0
    assert not list(out.rglob("*.wor"))
    assert list(out.rglob("*.mif"))

import re

import pytest

from cartouche.cli import main
from cartouche.writers.mapinfo.mif import COORDSYS, metres_per_point, write_sheet
from tests.conftest import SAMPLE


def test_scale():
    assert metres_per_point(10_000) == pytest.approx(3.5278, abs=1e-4)


@pytest.fixture
def written(sample_objects, tmp_path):
    sheet = sample_objects["БЕТА"].sheets[0]
    write_sheet(sheet, tmp_path, "beta")
    return sheet, tmp_path


def test_mif_format(written):
    sheet, d = written
    raw = (d / "beta.mif").read_bytes()
    assert raw.count(b"\r\n") == raw.count(b"\n"), "CRLF line endings"
    mif = raw.decode("cp1251")
    assert mif.startswith('Version 300\r\nCharset "WindowsCyrillic"\r\n')
    assert COORDSYS in mif
    n_obj = len(re.findall(r"^(Line|Text)\b", mif, re.M))
    mid = (d / "beta.mid").read_bytes().decode("cp1251").split("\r\n")
    assert n_obj == len(sheet.items) == len(mid) - 1


def test_text_is_cyrillic_and_quotes_are_doubled(written):
    _, d = written
    mif = (d / "beta.mif").read_text(encoding="cp1251")
    assert '"Площадь, га"' in mif
    assert '"""в кавычках"""' in mif
    assert 'Font ("Times New Roman",0,0,0)' in mif


def test_y_axis_points_up(written):
    _, d = written
    mif = (d / "beta.mif").read_text(encoding="cp1251")
    ys = [float(m) for m in re.findall(r"^Line [-\d.]+ ([-\d.]+)", mif, re.M)]
    assert ys and max(ys) <= 0.001


def test_raster_tab(sample_objects, tmp_path):
    sheet = sample_objects["АЛЬФА"].sheets[1]
    write_sheet(sheet, tmp_path, "alfa_schemes")
    tab = (tmp_path / "alfa_schemes_img01.tab").read_text(encoding="cp1251")
    assert 'Type "RASTER"' in tab and COORDSYS in tab
    assert "(800,0)" in tab and "(0,450)" in tab
    assert (tmp_path / "alfa_schemes_img01.png").is_file()


def test_cli_convert(tmp_path, capsys):
    code = main(
        [
            "convert",
            str(SAMPLE),
            "-o",
            str(tmp_path),
            "--split-by",
            "УЧАСТОК «(.+?)»",
            "--header-start",
            "РАБОЧИЙ ПРОЕКТ",
        ]
    )
    assert code == 0
    assert (tmp_path / "alfa" / "alfa_1_tables.mif").is_file()
    assert (tmp_path / "alfa" / "alfa_2_schemes.mif").is_file()
    assert (tmp_path / "beta" / "beta_1_tables.mif").is_file()
    assert "АЛЬФА" in capsys.readouterr().out


def test_cli_missing_file(tmp_path, capsys):
    assert main(["convert", str(tmp_path / "nope.pdf"), "-o", str(tmp_path)]) == 1
    assert "error" in capsys.readouterr().err

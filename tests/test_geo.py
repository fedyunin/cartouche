import logging
import sqlite3
import struct

import pytest

from cartouche.cli import main
from cartouche.geo import Boundary, Point, find_boundaries, parse_angle, parse_pair, read_boundary
from cartouche.model import Block, Line, Text
from cartouche.writers.mapinfo.geo import write_boundary
from cartouche.writers.qgis.gpkg import write_gpkg

from .conftest import SAMPLE
from .qgis_env import QGIS, run_qgis

# A real site of ~2.4 ha; area and perimeter measured by QGIS on the WGS 84 ellipsoid.
SITE = [
    (43.168655, 77.035496),
    (43.167713, 77.036998),
    (43.167204, 77.037525),
    (43.167982, 77.038438),
    (43.168796, 77.037355),
    (43.169215, 77.036051),
]
SITE_AREA_M2 = 23_777.6
SITE_PERIMETER_M = 664.6


def _site(title="Участок") -> Boundary:
    return Boundary(title, [Point(str(n), lat, lon) for n, (lat, lon) in enumerate(SITE, 1)])


def _table(rows: list[list[str]], caption: str = "Координаты угловых точек") -> Block:
    """A ruled table block: 90 pt columns, 14 pt rows, one text line per cell."""
    w, h, top = 90.0, 14.0, 30.0
    ncols, nrows = len(rows[0]), len(rows)
    items: list = [Text(caption, 10, 10, 200, 20, 11, "Arial")]
    for r in range(nrows + 1):
        items.append(Line(10, top + r * h, 10 + ncols * w, top + r * h))
    for c in range(ncols + 1):
        items.append(Line(10 + c * w, top, 10 + c * w, top + nrows * h))
    for r, row in enumerate(rows):
        for c, s in enumerate(row):
            if s:
                x, y = 10 + c * w + 4, top + r * h + 2
                items.append(Text(s, x, y, x + 5 * len(s), y + 10, 10, "Arial"))
    return Block("table", items)


@pytest.mark.parametrize(
    "text, value",
    [
        ("43.128121", 43.128121),
        ("43,128121", 43.128121),  # decimal comma
        ("76.612122°", 76.612122),
        ("43° 07' 41.23\"", 43 + 7 / 60 + 41.23 / 3600),
        ("43°07′41,23″", 43 + 7 / 60 + 41.23 / 3600),
        ("43° 07' 41.23\" N", 43 + 7 / 60 + 41.23 / 3600),
        ("43° 07' 41.23\" С", 43 + 7 / 60 + 41.23 / 3600),  # Cyrillic "север"
        ("70° 30' 00\" W", -70.5),
        ("43° 07'", 43 + 7 / 60),
        ("1,05", 1.05),  # just a number: the header decides whether it is a coordinate
    ],
)
def test_parse_angle(text, value):
    assert parse_angle(text)[0] == pytest.approx(value, abs=1e-9)


@pytest.mark.parametrize("text", ["", "abc", "43° 75' 00\"", "1 2 3", "43.1, 76.6", "12"])
def test_parse_angle_rejects(text):
    assert parse_angle(text) is None


def test_parse_pair():
    assert parse_pair("43.128121, 76.612122") == (43.128121, 76.612122)
    assert parse_pair("43.128121 76.612122") == (43.128121, 76.612122)
    assert parse_pair("43,1 76,6") is None  # decimal commas are ambiguous in a pair


def test_area_and_perimeter_match_qgis():
    b = _site()
    assert b.area_m2 == pytest.approx(SITE_AREA_M2, rel=1e-4)
    assert b.perimeter_m == pytest.approx(SITE_PERIMETER_M, abs=0.1)


def test_closing_point_is_not_repeated():
    b = _site()
    closed = Boundary("x", [*b.points, Point("7", *SITE[0])])
    assert len(closed.ring) == 6
    assert closed.area_m2 == pytest.approx(b.area_m2)


def test_table_in_the_sample_document(sample_objects):
    found = find_boundaries(sample_objects["АЛЬФА"].blocks)
    assert len(found) == 1
    pts = found[0].points
    assert len(pts) == 60  # the table runs over a page break
    assert pts[0] == Point("1", 43.101, 76.601)
    assert pts[-1].label == "60"
    assert "Координаты угловых точек" in found[0].title
    assert find_boundaries(sample_objects["БЕТА"].blocks) == []


HEAD = ["№ точки", "Широта (N)", "Долгота (E)", "Широта ГМС", "Долгота ГМС"]


def _dms(v: float) -> str:
    d, rest = int(v), (v - int(v)) * 60
    return f"{d}° {int(rest):02d}' {(rest - int(rest)) * 60:05.2f}\""


def test_decimal_wins_and_dms_is_cross_checked(caplog):
    rows = [HEAD] + [
        [str(n), f"{lat:.6f}", f"{lon:.6f}", _dms(lat), _dms(lon)]
        for n, (lat, lon) in enumerate(SITE, 1)
    ]
    rows[3][4] = "77° 02' 45.00\""  # a typo in point 3's DMS longitude
    with caplog.at_level(logging.WARNING, logger="cartouche.geo"):
        b = read_boundary(_table(rows))
    assert [(p.lat, p.lon) for p in b.points] == SITE
    assert len(caplog.records) == 1
    assert "point 3: longitude" in caplog.text


def test_dms_only_and_hemisphere():
    rows = [["№", "Latitude", "Longitude"]] + [
        [str(n), _dms(lat) + " N", _dms(lon) + " E"] for n, (lat, lon) in enumerate(SITE, 1)
    ]
    b = read_boundary(_table(rows))
    for p, (lat, lon) in zip(b.points, SITE, strict=True):
        assert (p.lat, p.lon) == pytest.approx((lat, lon), abs=1e-5)


def test_google_pair_column():
    rows = [["Точка", "Google (широта, долгота)"]] + [
        [f"т{n}", f"{lat}, {lon}"] for n, (lat, lon) in enumerate(SITE, 1)
    ]
    b = read_boundary(_table(rows))
    assert [p.label for p in b.points] == ["т1", "т2", "т3", "т4", "т5", "т6"]
    assert [(p.lat, p.lon) for p in b.points] == SITE


def test_point_numbers_default_to_row_order():
    rows = [["Широта", "Долгота"]] + [[str(lat), str(lon)] for lat, lon in SITE]
    assert [p.label for p in read_boundary(_table(rows)).points] == ["1", "2", "3", "4", "5", "6"]


@pytest.mark.parametrize(
    "rows",
    [
        [["Наименование", "Площадь, га", "Ширина, м"], ["Поле 1", "43,12", "76,61"]] * 4,
        [HEAD[:3], ["1", "43.1", "76.6"], ["2", "43.2", "76.7"]],  # two points: no polygon
        [["№", "Широта (N)", "Долгота (E)"]] + [["1", "143.1", "76.6"]] * 4,  # out of range
    ],
)
def test_other_tables_are_ignored(rows):
    assert read_boundary(_table(rows)) is None


def test_mapinfo_layers(tmp_path):
    files = write_boundary(_site("МЕДЕУ"), tmp_path, "medeu")
    assert [f.name for f in files] == [
        "medeu_boundary.mif",
        "medeu_boundary.mid",
        "medeu_points.mif",
        "medeu_points.mid",
    ]
    mif = (tmp_path / "medeu_boundary.mif").read_bytes()
    assert b"\r\nCoordSys Earth Projection 1, 104\r\n" in mif
    assert b"Region 1\r\n  7\r\n77.03549600 43.16865500\r\n" in mif  # closed ring, lon lat
    mid = (tmp_path / "medeu_boundary.mid").read_bytes().decode("cp1251")
    assert mid == '"МЕДЕУ",6,2.3778,664.6\r\n'
    points = (tmp_path / "medeu_points.mif").read_text(encoding="cp1251")
    assert points.count("Point ") == 6
    assert (
        (tmp_path / "medeu_points.mid")
        .read_bytes()
        .decode("cp1251")
        .startswith('"1",43.16865500,77.03549600\r\n')
    )


def test_geopackage(tmp_path):
    path = write_gpkg(_site("МЕДЕУ"), tmp_path / "site.gpkg")
    con = sqlite3.connect(path)
    assert con.execute("PRAGMA application_id").fetchone()[0] == 0x47504B47
    contents = con.execute("SELECT table_name, data_type, srs_id FROM gpkg_contents").fetchall()
    assert sorted(contents) == [("boundary", "features", 4326), ("points", "features", 4326)]
    blob, name, area = con.execute("SELECT geom, name, area_ha FROM boundary").fetchone()
    assert (name, area) == ("МЕДЕУ", 2.3778)
    assert blob[:2] == b"GP" and struct.unpack("<i", blob[4:8])[0] == 4326
    wkb = blob[8 + 32 :]  # header with an xy envelope
    order, kind, rings, n = struct.unpack("<BIII", wkb[:13])
    assert (order, kind, rings, n) == (1, 3, 1, 7)
    assert struct.unpack("<2d", wkb[13:29]) == (SITE[0][1], SITE[0][0])
    assert con.execute("SELECT count(*) FROM points").fetchone()[0] == 6
    styles = con.execute("SELECT f_table_name, useAsDefault FROM layer_styles").fetchall()
    assert sorted(styles) == [("boundary", 1), ("points", 1)]
    con.close()
    write_gpkg(_site(), path)  # overwrites
    assert sqlite3.connect(path).execute("SELECT count(*) FROM boundary").fetchone()[0] == 1


def test_cli_writes_layers(tmp_path, capsys):
    out = tmp_path / "out"
    split = ["--split-by", "УЧАСТОК «(.+?)»", "--header-start", "РАБОЧИЙ ПРОЕКТ"]
    args = ["convert", str(SAMPLE), "-o", str(out), "-t", "mapinfo", "-t", "qgis", "--no-config"]
    assert main(args + split) == 0
    assert "boundary: 60 points" in capsys.readouterr().out
    names = {p.name for p in (out / "alfa").iterdir()}
    assert {"alfa_boundary.mif", "alfa_points.mif", "alfa_boundary.gpkg"} <= names
    assert not any("boundary" in p.name for p in (out / "beta").iterdir())

    assert main(args + split + ["--no-boundaries", "-o", str(tmp_path / "none")]) == 0
    assert not list((tmp_path / "none").rglob("*boundary*"))


@pytest.mark.skipif(QGIS is None, reason="QGIS is not installed")
def test_qgis_reads_the_layers(tmp_path):
    site = _site("МЕДЕУ")
    gpkg = write_gpkg(site, tmp_path / "site.gpkg")
    mif = write_boundary(site, tmp_path, "site")
    report = run_qgis("check_gpkg.py", [gpkg, mif[0], mif[2]])
    poly, pts = report[f"{gpkg}|boundary"], report[f"{gpkg}|points"]
    assert poly["valid"] and poly["geometry_valid"] and poly["crs"] == "EPSG:4326"
    assert poly["area_m2"] == pytest.approx(site.area_m2, rel=1e-4)
    assert poly["perimeter_m"] == pytest.approx(site.perimeter_m, abs=0.5)
    assert pts["count"] == 6 and pts["labels"]  # default style with point numbers applied
    for path in (mif[0], mif[2]):
        assert report[str(path)]["valid"] and report[str(path)]["crs"] == "EPSG:4326"
    assert report[str(mif[0])]["first"][0] == "МЕДЕУ"

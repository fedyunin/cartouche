import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from lxml import etree

from cartouche.cli import main
from cartouche.writers.qgis.qpt import LABEL, MANUAL_TABLE, PICTURE, build_layout, write_sheet

from .conftest import SAMPLE


def _sheet(objs, title, name):
    return next(s for s in objs[title].sheets if s.name == name)


def _cells(mf):
    return [
        [{o.get("name"): o.get("value") for o in cell} for cell in row]
        for row in mf.find("contents")
    ]


def test_tables_are_native_manual_tables(sample_objects):
    root = build_layout(_sheet(sample_objects, "АЛЬФА", "tables"), "alfa")
    tables = root.findall(f"LayoutMultiFrame[@type='{MANUAL_TABLE}']")
    assert len(tables) == 2
    rows = _cells(tables[0])
    assert (len(rows), len(rows[0])) == (7, 8)
    assert rows[0][0]["content"] == "Наименование"
    assert rows[0][0]["row_span"] == "2"
    assert rows[0][2]["column_span"] == "3"
    widths = [float(c.get("width")) for c in tables[0].find("columnWidths")]
    assert len(widths) == 8 and all(w > 0 for w in widths)
    # every table has its frame
    frames = {i.get("uuid") for i in root.findall("LayoutItem")}
    assert all(t.find("childFrame").get("uuid") in frames for t in tables)
    # captions are labels
    labels = [i.get("labelText") for i in root.findall(f"LayoutItem[@type='{LABEL}']")]
    assert "Распределение территории участка" in labels


def test_cell_font_follows_the_document(sample_objects):
    root = build_layout(_sheet(sample_objects, "АЛЬФА", "tables"), "alfa")
    cell = _cells(root.find("LayoutMultiFrame"))[0][0]
    style = etree.fromstring(cell["text_format"])
    assert style.get("fontFamily") == "Times New Roman"
    assert float(style.get("fontSize")) > 0
    forced = build_layout(_sheet(sample_objects, "АЛЬФА", "tables"), "alfa", font="Arial")
    cell = _cells(forced.find("LayoutMultiFrame"))[0][0]
    assert etree.fromstring(cell["text_format"]).get("fontFamily") == "Arial"


def test_scheme_picture_is_embedded(sample_objects):
    root = build_layout(_sheet(sample_objects, "АЛЬФА", "schemes"), "alfa")
    pics = root.findall(f"LayoutItem[@type='{PICTURE}']")
    assert len(pics) == 1 and pics[0].get("file").startswith("base64:")
    labels = [i.get("labelText") for i in root.findall(f"LayoutItem[@type='{LABEL}']")]
    assert "Схема посадки сосны" in labels


def test_page_fits_the_sheet(sample_objects):
    sheet = _sheet(sample_objects, "БЕТА", "tables")
    page = build_layout(sheet, "beta").find("PageCollection/LayoutItem")
    w, _, unit = page.get("size").split(",")
    assert unit == "mm"
    assert float(w) == pytest.approx(sheet.width * 25.4 / 72 + 20, abs=0.01)


def test_cli_writes_qpt(tmp_path):
    out = tmp_path / "out"
    args = ["convert", str(SAMPLE), "-o", str(out), "-t", "qgis", "--split-by", "УЧАСТОК «(.+?)»"]
    assert main([*args, "--header-start", "РАБОЧИЙ ПРОЕКТ"]) == 0
    assert sorted(p.name for p in out.rglob("*.qpt")) == [
        "alfa_1_tables.qpt",
        "alfa_2_schemes.qpt",
        "beta_1_tables.qpt",
    ]
    assert not list(out.rglob("*.mif"))


# --- the real thing: load the templates in QGIS, when it is installed --------------------


def _qgis_python() -> tuple[list[str], dict[str, str]] | None:
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONWARNINGS="ignore")
    exe = os.environ.get("CARTOUCHE_QGIS_PYTHON")
    if exe:
        return [exe], env
    if sys.platform == "darwin":
        apps = sorted(Path("/Applications").glob("QGIS*.app"))
        for app in reversed(apps):
            res = app / "Contents" / "Resources"
            exe = next(iter(sorted((app / "Contents" / "MacOS").glob("python3.*"))), None)
            if exe and res.is_dir():
                lib = next(iter(sorted(res.glob("python3.*"))), None)
                if lib is None:
                    continue
                env |= {
                    "PYTHONHOME": str(res),
                    "PYTHONPATH": os.pathsep.join(
                        [
                            str(lib),
                            str(lib / "lib-dynload"),
                            str(lib / "site-packages"),
                            str(res / "python"),
                        ]
                    ),
                    "QGIS_PREFIX_PATH": str(app / "Contents" / "MacOS"),
                }
                return [str(exe)], env
    exe = shutil.which("python3")
    if exe and subprocess.run([exe, "-c", "import qgis.core"], capture_output=True).returncode == 0:
        return [exe], env
    return None


QGIS = _qgis_python()


@pytest.mark.skipif(QGIS is None, reason="QGIS is not installed")
def test_qgis_reads_the_templates(sample_objects, tmp_path):
    paths = []
    for title, obj in sample_objects.items():
        for sheet in obj.sheets:
            paths += write_sheet(sheet, tmp_path, f"{title}_{sheet.name}")
    cmd, env = QGIS
    script = Path(__file__).parent / "qgis" / "check_qpt.py"
    run = subprocess.run(
        [*cmd, str(script), *map(str, paths)], capture_output=True, text=True, env=env, timeout=300
    )
    assert run.returncode == 0, run.stderr[-2000:]
    report = json.loads(run.stdout.strip().splitlines()[-1])
    assert all(r["ok"] for r in report.values())
    tables = report[str(tmp_path / "АЛЬФА_tables.qpt")]["tables"]
    assert [(t["rows"], t["cols"]) for t in tables] == [(7, 8), (61, 3)]
    assert [0, 0, 2, 1] in tables[0]["spans"] and [0, 2, 1, 3] in tables[0]["spans"]
    assert tables[0]["cells"][0][0] == "Наименование"
    schemes = report[str(tmp_path / "АЛЬФА_schemes.qpt")]
    assert schemes["pictures_missing"] == [False]
    assert "Схема посадки сосны" in schemes["labels"]

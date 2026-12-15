"""Load .qpt files in QGIS and report what QGIS read back (run with QGIS's Python).

Used by tests/test_qpt.py when QGIS is installed; prints JSON.
"""

import json
import sys

from qgis.core import (
    QgsApplication,
    QgsLayoutItemLabel,
    QgsLayoutItemManualTable,
    QgsLayoutItemPicture,
    QgsPrintLayout,
    QgsProject,
    QgsReadWriteContext,
)
from qgis.PyQt.QtXml import QDomDocument

app = QgsApplication([], False)
app.initQgis()
result = {}
for path in sys.argv[1:]:
    layout = QgsPrintLayout(QgsProject.instance())
    doc = QDomDocument()
    with open(path, encoding="utf-8") as f:
        doc.setContent(f.read())
    _, ok = layout.loadFromTemplate(doc, QgsReadWriteContext())
    tables = []
    for mf in layout.multiFrames():
        if isinstance(mf, QgsLayoutItemManualTable):
            rows = mf.tableContents()
            tables.append(
                {
                    "rows": len(rows),
                    "cols": len(rows[0]) if rows else 0,
                    "cells": [[c.content() for c in row] for row in rows],
                    "spans": [
                        [r, k, c.rowSpan(), c.columnSpan()]
                        for r, row in enumerate(rows)
                        for k, c in enumerate(row)
                        if c.rowSpan() > 1 or c.columnSpan() > 1
                    ],
                    "frame_mm": [mf.frame(0).rect().width(), mf.frame(0).rect().height()],
                }
            )
    items = layout.items()
    result[path] = {
        "ok": ok,
        "tables": tables,
        "labels": [i.text() for i in items if isinstance(i, QgsLayoutItemLabel)],
        "pictures_missing": [
            i.isMissingImage() for i in items if isinstance(i, QgsLayoutItemPicture)
        ],
    }
print(json.dumps(result, ensure_ascii=False))
app.exitQgis()

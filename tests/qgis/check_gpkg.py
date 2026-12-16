"""Open boundary layers (GeoPackage, MIF) in QGIS and report what QGIS read back.

Run with QGIS's Python; used by tests/test_geo.py when QGIS is installed; prints JSON.
For a GeoPackage both layers are read; area and perimeter are measured on the WGS 84
ellipsoid by QGIS itself.
"""

import json
import sys

from qgis.core import QgsApplication, QgsDistanceArea, QgsProject, QgsVectorLayer

app = QgsApplication([], False)
app.initQgis()


def layer_report(uri: str) -> dict:
    lyr = QgsVectorLayer(uri, "layer", "ogr")
    r = {"valid": lyr.isValid()}
    if not lyr.isValid():
        return r
    feats = list(lyr.getFeatures())
    r |= {
        "crs": lyr.crs().authid(),
        "count": len(feats),
        "fields": [f.name() for f in lyr.fields()],
        "labels": lyr.labelsEnabled(),
        "geometry_valid": all(f.geometry().isGeosValid() for f in feats),
        "first": [str(a) for a in feats[0].attributes()] if feats else [],
    }
    if feats and lyr.geometryType() == 2:  # polygon
        da = QgsDistanceArea()
        da.setSourceCrs(lyr.crs(), QgsProject.instance().transformContext())
        da.setEllipsoid("WGS84")
        r["area_m2"] = da.measureArea(feats[0].geometry())
        r["perimeter_m"] = da.measurePerimeter(feats[0].geometry())
    return r


result = {}
for path in sys.argv[1:]:
    if path.endswith(".gpkg"):
        for name in ("boundary", "points"):
            result[f"{path}|{name}"] = layer_report(f"{path}|layername={name}")
    else:
        result[path] = layer_report(path)
print(json.dumps(result, ensure_ascii=False))
app.exitQgis()

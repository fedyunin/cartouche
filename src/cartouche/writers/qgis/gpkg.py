"""Boundary and corner points as a GeoPackage (EPSG:4326), written with sqlite3 alone.

Layers: ``boundary`` (one polygon with name, area and perimeter) and ``points`` (corner
points with their numbers). Each layer carries a default style in ``layer_styles``,
which QGIS applies when the layer is added: red outline, red markers labelled with the
point numbers.
"""

from __future__ import annotations

import sqlite3
import struct
from pathlib import Path

from cartouche.geo import Boundary

SRS_ID = 4326
WGS84_WKT = (
    'GEOGCS["WGS 84",DATUM["WGS_1984",SPHEROID["WGS 84",6378137,298.257223563,'
    'AUTHORITY["EPSG","7030"]],AUTHORITY["EPSG","6326"]],PRIMEM["Greenwich",0,'
    'AUTHORITY["EPSG","8901"]],UNIT["degree",0.0174532925199433,'
    'AUTHORITY["EPSG","9122"]],AXIS["Latitude",NORTH],AXIS["Longitude",EAST],'
    'AUTHORITY["EPSG","4326"]]'
)
APPLICATION_ID = 0x47504B47  # "GPKG"
USER_VERSION = 10200  # GeoPackage 1.2

_SCHEMA = """
CREATE TABLE gpkg_spatial_ref_sys (
  srs_name TEXT NOT NULL, srs_id INTEGER PRIMARY KEY, organization TEXT NOT NULL,
  organization_coordsys_id INTEGER NOT NULL, definition TEXT NOT NULL, description TEXT);
CREATE TABLE gpkg_contents (
  table_name TEXT NOT NULL PRIMARY KEY, data_type TEXT NOT NULL, identifier TEXT UNIQUE,
  description TEXT DEFAULT '',
  last_change DATETIME NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  min_x DOUBLE, min_y DOUBLE, max_x DOUBLE, max_y DOUBLE, srs_id INTEGER,
  CONSTRAINT fk_gc_r_srs_id FOREIGN KEY (srs_id) REFERENCES gpkg_spatial_ref_sys(srs_id));
CREATE TABLE gpkg_geometry_columns (
  table_name TEXT NOT NULL, column_name TEXT NOT NULL, geometry_type_name TEXT NOT NULL,
  srs_id INTEGER NOT NULL, z TINYINT NOT NULL, m TINYINT NOT NULL,
  CONSTRAINT pk_geom_cols PRIMARY KEY (table_name, column_name),
  CONSTRAINT fk_gc_tn FOREIGN KEY (table_name) REFERENCES gpkg_contents(table_name),
  CONSTRAINT fk_gc_srs FOREIGN KEY (srs_id) REFERENCES gpkg_spatial_ref_sys(srs_id));
CREATE TABLE layer_styles (
  id INTEGER PRIMARY KEY AUTOINCREMENT, f_table_catalog TEXT(256),
  f_table_schema TEXT(256), f_table_name TEXT(256), f_geometry_column TEXT(256),
  styleName TEXT(30), styleQML TEXT, styleSLD TEXT, useAsDefault BOOLEAN,
  description TEXT, owner TEXT(30), ui TEXT(30),
  update_time DATETIME DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')));
CREATE TABLE boundary (
  fid INTEGER PRIMARY KEY AUTOINCREMENT, geom POLYGON,
  name TEXT, points INTEGER, area_ha REAL, perimeter_m REAL);
CREATE TABLE points (
  fid INTEGER PRIMARY KEY AUTOINCREMENT, geom POINT,
  label TEXT, lat REAL, lon REAL);
"""

_SRS = [
    ("Undefined cartesian SRS", -1, "NONE", -1, "undefined", "undefined cartesian"),
    ("Undefined geographic SRS", 0, "NONE", 0, "undefined", "undefined geographic"),
    ("WGS 84 geodetic", SRS_ID, "EPSG", 4326, WGS84_WKT, "longitude/latitude, WGS 84"),
]

_BOUNDARY_QML = """<qgis version="3.40.0" styleCategories="Symbology">
 <renderer-v2 type="singleSymbol" symbollevels="0" enableorderby="0" forceraster="0">
  <symbols>
   <symbol type="fill" name="0" alpha="1" clip_to_extent="1" force_rhr="0">
    <layer class="SimpleLine" enabled="1" locked="0" pass="0">
     <Option type="Map">
      <Option type="QString" name="line_color" value="220,30,30,255"/>
      <Option type="QString" name="line_width" value="0.6"/>
      <Option type="QString" name="line_width_unit" value="MM"/>
      <Option type="QString" name="line_style" value="solid"/>
      <Option type="QString" name="joinstyle" value="miter"/>
     </Option>
    </layer>
   </symbol>
  </symbols>
 </renderer-v2>
</qgis>
"""

_POINTS_QML = """<qgis version="3.40.0" styleCategories="Symbology|Labeling">
 <renderer-v2 type="singleSymbol" symbollevels="0" enableorderby="0" forceraster="0">
  <symbols>
   <symbol type="marker" name="0" alpha="1" clip_to_extent="1" force_rhr="0">
    <layer class="SimpleMarker" enabled="1" locked="0" pass="0">
     <Option type="Map">
      <Option type="QString" name="name" value="circle"/>
      <Option type="QString" name="color" value="220,30,30,255"/>
      <Option type="QString" name="outline_color" value="255,255,255,255"/>
      <Option type="QString" name="outline_width" value="0.3"/>
      <Option type="QString" name="outline_width_unit" value="MM"/>
      <Option type="QString" name="size" value="2.2"/>
      <Option type="QString" name="size_unit" value="MM"/>
     </Option>
    </layer>
   </symbol>
  </symbols>
 </renderer-v2>
 <labeling type="simple">
  <settings calloutType="simple">
   <text-style fieldName="label" isExpression="0" fontFamily="Arial" fontSize="9"
     fontSizeUnit="Point" fontWeight="700" textColor="0,0,0,255" textOpacity="1">
    <text-buffer bufferDraw="1" bufferSize="0.8" bufferSizeUnits="MM"
      bufferColor="255,255,255,255" bufferOpacity="1" bufferJoinStyle="128"/>
   </text-style>
   <placement placement="0" dist="1" distUnits="MM" quadOffset="2"/>
   <rendering obstacle="1" drawLabels="1" scaleVisibility="0"/>
  </settings>
 </labeling>
</qgis>
"""


def _blob(wkb: bytes, xs: list[float], ys: list[float]) -> bytes:
    """GeoPackage geometry: header with an xy envelope, then little-endian WKB."""
    flags = (1 << 1) | 1  # envelope [minx, maxx, miny, maxy]; little endian
    header = b"GP" + struct.pack("<BBi4d", 0, flags, SRS_ID, min(xs), max(xs), min(ys), max(ys))
    return header + wkb


def _polygon(boundary: Boundary) -> bytes:
    ring = boundary.ring
    coords = [(p.lon, p.lat) for p in ring + ring[:1]]
    wkb = struct.pack("<BIII", 1, 3, 1, len(coords))
    wkb += b"".join(struct.pack("<2d", x, y) for x, y in coords)
    return _blob(wkb, [x for x, _ in coords], [y for _, y in coords])


def _point(lon: float, lat: float) -> bytes:
    return _blob(struct.pack("<BI2d", 1, 1, lon, lat), [lon], [lat])


def write_gpkg(boundary: Boundary, path: Path) -> Path:
    """Write ``path`` (replaced if it exists) with the ``boundary`` and ``points`` layers."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    lons = [p.lon for p in boundary.points]
    lats = [p.lat for p in boundary.points]
    extent = (min(lons), min(lats), max(lons), max(lats))
    con = sqlite3.connect(path)
    try:
        with con:
            con.execute(f"PRAGMA application_id = {APPLICATION_ID}")
            con.execute(f"PRAGMA user_version = {USER_VERSION}")
            con.executescript(_SCHEMA)
            con.executemany("INSERT INTO gpkg_spatial_ref_sys VALUES (?,?,?,?,?,?)", _SRS)
            for table, kind, desc in (
                ("boundary", "POLYGON", "Boundary from the corner-point table"),
                ("points", "POINT", "Corner points"),
            ):
                con.execute(
                    "INSERT INTO gpkg_contents (table_name, data_type, identifier, "
                    "description, min_x, min_y, max_x, max_y, srs_id) "
                    "VALUES (?, 'features', ?, ?, ?, ?, ?, ?, ?)",
                    (table, table, desc, *extent, SRS_ID),
                )
                con.execute(
                    "INSERT INTO gpkg_geometry_columns VALUES (?, 'geom', ?, ?, 0, 0)",
                    (table, kind, SRS_ID),
                )
            con.execute(
                "INSERT INTO boundary (geom, name, points, area_ha, perimeter_m) "
                "VALUES (?,?,?,?,?)",
                (
                    _polygon(boundary),
                    boundary.title,
                    len(boundary.ring),
                    round(boundary.area_m2 / 1e4, 4),
                    round(boundary.perimeter_m, 1),
                ),
            )
            con.executemany(
                "INSERT INTO points (geom, label, lat, lon) VALUES (?,?,?,?)",
                [(_point(p.lon, p.lat), p.label, p.lat, p.lon) for p in boundary.points],
            )
            con.executemany(
                "INSERT INTO layer_styles (f_table_catalog, f_table_schema, f_table_name, "
                "f_geometry_column, styleName, styleQML, styleSLD, useAsDefault, "
                "description, owner, ui) VALUES ('', '', ?, 'geom', ?, ?, '', 1, ?, '', '')",
                [
                    ("boundary", "boundary", _BOUNDARY_QML, "Cartouche default"),
                    ("points", "points", _POINTS_QML, "Cartouche default"),
                ],
            )
    finally:
        con.close()
    return path

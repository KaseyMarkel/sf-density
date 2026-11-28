"""Builds the data embedded in site/sf-density-map.html and patches it into the page.

Payload = base64( deflate_raw(grid) + deflate_raw(table) ), with len(deflate_raw(grid)) stored as GLEN.
  grid : uint16 little-endian, NX*NY = 282*289 cells of 50 m, row-major from the SW corner
         (row 0 = southernmost). Value = 1-based index into the block table, 0 = no land block.
         Each cell gets the block covering most of it (10 m sample points, point-in-polygon).
  table: column-major, n = number of land blocks (AREALAND > 0), sorted by GEOID:
         uint8 tract_index[n] (into TRACTS), uint8 bg_digit[n], uint16 housing_units[n],
         uint16 population[n], uint16 land_area_in_100m2[n], uint8 zip_index_plus1[n] (0 = none)
Projection: x = (lon + 122.515) * 88058 m, y = (lat - 37.705) * 110996 m.
ZIP = 2020 ZCTA containing the block's interior point (TIGERweb PUMA_TAD_TAZ_UGA_ZCTA layer 11).
"""
import base64, os, re, struct, zlib, requests
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
import numpy as np
from matplotlib.path import Path

TW = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb"
LON0, LAT0, MX, MY, CELL, NX, NY, SS = -122.515, 37.705, 88058, 110996, 50, 282, 289, 10
X = lambda lon: (lon - LON0) * MX
Y = lambda lat: (lat - LAT0) * MY

def get(url, **p):
    p.setdefault("f", "json"); return requests.get(url, params=p, timeout=300).json()

blocks, off = [], 0
while True:
    j = get(f"{TW}/Tracts_Blocks/MapServer/12/query", where="STATE='06' AND COUNTY='075'",
            outFields="GEOID,HU100,POP100,AREALAND,INTPTLAT,INTPTLON", returnGeometry="true", outSR=4326,
            geometryPrecision=6, maxAllowableOffset=0.00002, orderByFields="OBJECTID", resultOffset=off, resultRecordCount=2000)
    blocks += j["features"]; off += len(j["features"])
    if len(j["features"]) < 2000 and not j.get("exceededTransferLimit"): break
blocks = sorted((b for b in blocks if b["attributes"]["AREALAND"] > 0), key=lambda b: b["attributes"]["GEOID"])

zctas = get(f"{TW}/PUMA_TAD_TAZ_UGA_ZCTA/MapServer/11/query", geometry="-122.52,37.70,-122.35,37.84",
            geometryType="esriGeometryEnvelope", inSR=4326, spatialRel="esriSpatialRelIntersects",
            outFields="ZCTA5", returnGeometry="true", outSR=4326)["features"]
def path(rings):   # even-odd over all rings
    verts, codes = [], []
    for r in rings:
        verts += [(X(p[0]), Y(p[1])) for p in r]; codes += [Path.MOVETO] + [Path.LINETO] * (len(r) - 1)
    return Path(verts, codes)
zpaths = [(z["attributes"]["ZCTA5"], path(z["geometry"]["rings"])) for z in zctas]

best = np.zeros(NX * NY, np.uint16); bestc = np.zeros(NX * NY, np.int32); counts = {}
for bi, b in enumerate(blocks):
    p = path(b["geometry"]["rings"]); (x0, y0), (x1, y1) = p.vertices.min(0), p.vertices.max(0)
    gx, gy = np.meshgrid(np.arange(np.floor(x0 / SS) * SS + SS / 2, x1, SS), np.arange(np.floor(y0 / SS) * SS + SS / 2, y1, SS))
    pts = np.c_[gx.ravel(), gy.ravel()]
    pts = pts[p.contains_points(pts)]
    cx, cy = (pts[:, 0] // CELL).astype(int), (pts[:, 1] // CELL).astype(int)
    ok = (cx >= 0) & (cy >= 0) & (cx < NX) & (cy < NY)
    for ci in (cy[ok] * NX + cx[ok]):
        k = (ci, bi); counts[k] = counts.get(k, 0) + 1
        if counts[k] > bestc[ci]: bestc[ci] = counts[k]; best[ci] = bi + 1

tracts = sorted({b["attributes"]["GEOID"][5:11] for b in blocks})
zips, zip_of = [], []
for b in blocks:
    a = b["attributes"]; pt = (X(float(a["INTPTLON"])), Y(float(a["INTPTLAT"])))
    z = next((zc for zc, zp in zpaths if zp.contains_point(pt)), "")
    zip_of.append(z)
zips = sorted(set(z for z in zip_of if z))
n = len(blocks); A = [b["attributes"] for b in blocks]
table = (bytes(tracts.index(a["GEOID"][5:11]) for a in A) + bytes(int(a["GEOID"][11]) for a in A)
         + struct.pack(f"<{n}H", *(a["HU100"] for a in A)) + struct.pack(f"<{n}H", *(a["POP100"] for a in A))
         + struct.pack(f"<{n}H", *(min(65535, int(a["AREALAND"] / 100 + 0.5)) for a in A))
         + bytes(zips.index(z) + 1 if z else 0 for z in zip_of))
deflate = lambda b: (lambda c: c.compress(b) + c.flush())(zlib.compressobj(9, zlib.DEFLATED, -15))
g, t = deflate(best.tobytes()), deflate(table)
b64 = base64.b64encode(g + t).decode()
open(os.path.join(ROOT, "data/derived/sf_map_payload.b64"), "w").write(b64)
# Patch the payload and its lookup lists into the map page.
html_fn = os.path.join(ROOT, "site/sf-density-map.html")
html = open(html_fn).read()
html = re.sub(r'const DATA = "[^"]*";', lambda m: f'const DATA = "{b64}";', html)
html = re.sub(r"const GLEN = \d+;", f"const GLEN = {len(g)};", html)
html = re.sub(r'const TRACTS = "[^"]*"', f'const TRACTS = "{",".join(tracts)}"', html)
html = re.sub(r'const ZIPS = "[^"]*"', f'const ZIPS = "{",".join(zips)}"', html)
open(html_fn, "w").write(html)
print("blocks", n, "homes", sum(a["HU100"] for a in A), "people", sum(a["POP100"] for a in A), "GLEN", len(g))

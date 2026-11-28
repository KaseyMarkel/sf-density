"""US: every 2020 Census block (8.1M, incl. DC and Puerto Rico) at its interior point, 100 m lattice,
squares of 1, 2, 3, 5 and 10 km. Land = sum of the blocks' AREALAND inside the square.

Projections are equal-area Albers: CONUS EPSG:5070, Alaska EPSG:3338, Hawaii ESRI:102007, Puerto Rico
a local Albers. Run us_fetch.py first (or let this call it). Writes data/raw/us_top.json.
"""
import os, json, time
import numpy as np, requests
from pyproj import Transformer
from windows import window_tops
import us_fetch

HERE = os.path.dirname(os.path.abspath(__file__))
TW = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb"
SIZES = [10, 20, 30, 50, 100]
CRS = {0: "EPSG:5070", 1: "EPSG:3338", 2: "ESRI:102007",
       3: "+proj=aea +lat_0=17 +lon_0=-66.5 +lat_1=17.5 +lat_2=18.5 +ellps=GRS80 +units=m"}
REGION = {"02": 1, "15": 2, "72": 3}


def place_label(lat, lon, cache):
    k = f"{lat:.5f},{lon:.5f}"
    if k in cache:
        return cache[k]
    def q(svc, layer, fields):
        for t in range(5):
            try:
                r = requests.get(f"{TW}/{svc}/MapServer/{layer}/query", params=dict(geometry=f"{lon},{lat}",
                    geometryType="esriGeometryPoint", inSR=4326, spatialRel="esriSpatialRelIntersects",
                    outFields=fields, returnGeometry="false", f="json"), timeout=60).json()
                return r["features"][0]["attributes"] if r.get("features") else None
            except Exception:
                time.sleep(3)
    pl = q("Places_CouSub_ConCity_SubMCD", 4, "NAME") or q("Places_CouSub_ConCity_SubMCD", 5, "NAME")
    cs = q("Places_CouSub_ConCity_SubMCD", 1, "NAME")
    co = q("State_County", 1, "NAME,STATE")
    cache[k] = "|".join([pl["NAME"] if pl else "", cs["NAME"] if cs else "", co["NAME"] if co else "", co["STATE"] if co else ""])
    return cache[k]


if __name__ == "__main__":
    d = us_fetch.load()
    st = np.array([g[:2] for g in d["geoid"]])
    key = np.array([REGION.get(s, 0) for s in st])
    x = np.zeros(len(key)); y = np.zeros(len(key))
    for k, crs in CRS.items():
        sel = key == k
        x[sel], y[sel] = Transformer.from_crs(4326, crs, always_xy=True).transform(d["lon"][sel], d["lat"][sel])
    print("blocks", len(x), "homes", d["hu"].sum(), "people", d["pop"].sum())
    res = window_tops(key, x, y, dict(homes=d["hu"], people=d["pop"], land=d["land"]), SIZES, keep=60)
    back = {k: Transformer.from_crs(crs, 4326, always_xy=True).transform for k, crs in CRS.items()}
    cache_fn = os.path.join(us_fetch.CACHE, "us_labels.json")
    cache = json.load(open(cache_fn)) if os.path.exists(cache_fn) else {}
    out = {"country": "US", "note": "Homes = housing units (incl. vacant). People = residents.", "rows": []}
    for metric in res:
        for s, w in res[metric].items():
            for i in range(len(w["v"])):
                k = int(w["key"][i])
                lon, lat = back[k]((w["ax"][i] + s / 2) * 100, (w["ay"][i] + s / 2) * 100)
                out["rows"].append(dict(metric=metric, km=s // 10, rank=i + 1, homes=round(float(w["homes"][i])),
                    people=round(float(w["people"][i])), land_km2=round(float(w["land"][i]) / 1e6, 3),
                    lat=round(lat, 5), lon=round(lon, 5), where=place_label(lat, lon, cache)))
            json.dump(cache, open(cache_fn, "w"))
    json.dump(out, open(os.path.join(HERE, "..", "data", "raw", "us_top.json"), "w"), indent=0)
    print("wrote us_top.json", len(out["rows"]))

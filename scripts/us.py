"""US: every 2020 Census block (8.1M, incl. DC and Puerto Rico) at its interior point, 100 m lattice,
squares of 1, 2, 3, 5 and 10 km. Land = sum of the blocks' AREALAND inside the square.

Projections are equal-area Albers: CONUS EPSG:5070, Alaska EPSG:3338, Hawaii ESRI:102007, Puerto Rico
a local Albers. Run us_fetch.py first (or let this call it). Writes data/raw/us_top.json (top 100 for the
whole US, scope "US", and for California alone, scope "CA") and data/raw/us_places.json (every place's best
square of each size, using the 2020 block assignment files: incorporated place or CDP, else, in the 12 states
with town/township governments, the county subdivision).
"""
import os, json, time, glob, concurrent.futures as cf
import numpy as np, requests
from pyproj import Transformer
from windows import window_tops, place_best
import us_fetch

HERE = os.path.dirname(os.path.abspath(__file__))
TW = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb"
SIZES = [10, 20, 30, 50, 100]
CRS = {0: "EPSG:5070", 1: "EPSG:3338", 2: "ESRI:102007",
       3: "+proj=aea +lat_0=17 +lon_0=-66.5 +lat_1=17.5 +lat_2=18.5 +ellps=GRS80 +units=m"}
REGION = {"02": 1, "15": 2, "72": 3}
KEEP = 100
BAF = os.path.join(us_fetch.CACHE, "baf")  # BlockAssign_ST*_INCPLACE_CDP / _MCD txt + 2020 gazetteers (see README)


def block_places(geoid):
    """Place id per block: state+PLACEFP (int) for places/CDPs; 10**10 + state+county+cousub for MCDs."""
    m = {}
    for fn in sorted(glob.glob(os.path.join(BAF, "mcd_*.txt"))):
        for l in open(fn).read().splitlines()[1:]:
            b, c, cs = l.split("|")
            if cs and cs != "99999" and not cs.startswith("0000"):
                m[b] = 10**10 + int(b[:2] + c + cs)
    for fn in sorted(glob.glob(os.path.join(BAF, "place_*.txt"))):
        for l in open(fn).read().splitlines()[1:]:
            b, p = l.split("|")
            if p and p != "99999":
                m[b] = int(b[:2] + p)
    names = {}
    for fn, off in (("2020_Gaz_place_national.txt", 0), ("2020_Gaz_cousubs_national.txt", 10**10)):
        for l in open(os.path.join(BAF, fn), encoding="latin-1").read().splitlines()[1:]:
            c = l.split("\t")
            names[off + int(c[1])] = (c[3], c[0])
    return np.array([m.get(g, -1) for g in geoid]), names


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
    back = {k: Transformer.from_crs(crs, 4326, always_xy=True).transform for k, crs in CRS.items()}
    vals = dict(homes=d["hu"], people=d["pop"], land=d["land"])
    cache_fn = os.path.join(us_fetch.CACHE, "us_labels.json")
    cache = json.load(open(cache_fn)) if os.path.exists(cache_fn) else {}
    out = {"country": "US", "note": "Homes = housing units (incl. vacant). People = residents.", "rows": []}
    ca = st == "06"
    import sys
    only_places = sys.argv[1:] == ["places"]   # `python us.py places`: redo only the per-place stage
    for scope, sel in ([] if only_places else [("US", slice(None)), ("CA", ca)]):
        res = window_tops(key[sel], x[sel], y[sel], {k: v[sel] for k, v in vals.items()}, SIZES, keep=KEEP)
        rows = []
        for metric in res:
            for s, w in res[metric].items():
                for i in range(len(w["v"])):
                    k = int(w["key"][i])
                    lon, lat = back[k]((w["ax"][i] + s / 2) * 100, (w["ay"][i] + s / 2) * 100)
                    rows.append(dict(scope=scope, metric=metric, km=s // 10, rank=i + 1, homes=round(float(w["homes"][i])),
                        people=round(float(w["people"][i])), land_km2=round(float(w["land"][i]) / 1e6, 3),
                        lat=round(lat, 5), lon=round(lon, 5)))
        with cf.ThreadPoolExecutor(8) as ex:
            labs = list(ex.map(lambda r: place_label(r["lat"], r["lon"], cache), rows))
        for r, lab in zip(rows, labs):
            r["where"] = lab
        out["rows"] += rows
        json.dump(cache, open(cache_fn, "w"))
        print(scope, len(rows), flush=True)
    if not only_places:
        json.dump(out, open(os.path.join(HERE, "..", "data", "raw", "us_top.json"), "w"), indent=0)
        print("wrote us_top.json", len(out["rows"]))

    pid, names = block_places(d["geoid"])
    print("blocks with a place", (pid >= 0).mean(), flush=True)
    pb = place_best(key, x, y, vals, pid, SIZES)
    places = {}
    for metric in pb:
        for s, res in pb[metric].items():
            for p, w in res.items():
                k = int(w["key"])
                lon, lat = back[k]((w["ax"] + s / 2) * 100, (w["ay"] + s / 2) * 100)
                nm, usps = names.get(p, (str(p), ""))
                e = places.setdefault(str(p), dict(name=nm, state=usps, best={}))
                e["best"][f"{metric}_{s // 10}km"] = dict(homes=round(float(w["homes"])), people=round(float(w["people"])),
                    land_km2=round(float(w["land"]) / 1e6, 3), lat=round(lat, 5), lon=round(lon, 5))
    json.dump(dict(rule="own residents/homes only", places=places), open(os.path.join(HERE, "..", "data", "raw", "us_places.json"), "w"))
    print("wrote us_places.json", len(places))

"""Download every 2020 Census block (all states, DC, PR) from TIGERweb: interior point, housing units,
population, land and water area. Cached to data/cache/us_blocks.npz (~8.2M rows). Re-run is a no-op."""
import os, sys, json, time, concurrent.futures as cf
import numpy as np, requests

URL = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/Tracts_Blocks/MapServer/12/query"
FIELDS = "GEOID,INTPTLAT,INTPTLON,HU100,POP100,AREALAND,AREAWATER"
STATES = ["01","02","04","05","06","08","09","10","11","12","13","15","16","17","18","19","20","21","22","23","24","25",
          "26","27","28","29","30","31","32","33","34","35","36","37","38","39","40","41","42","44","45","46","47","48",
          "49","50","51","53","54","55","56","72"]
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "..", "data", "cache")
PAGE = 100000

def get(params, tries=6):
    for t in range(tries):
        try:
            r = requests.get(URL, params=params, timeout=600); r.raise_for_status(); j = r.json()
            if "error" in j: raise RuntimeError(j["error"])
            return j
        except Exception as e:
            print("  retry", t, e, file=sys.stderr); time.sleep(5 * (t + 1))
    raise RuntimeError("giving up")

def fetch_state(st):
    fn = os.path.join(CACHE, f"us_blocks_{st}.npz")
    if os.path.exists(fn): return fn
    n = get(dict(where=f"STATE='{st}'", returnCountOnly="true", f="json"))["count"]
    rows = []
    for off in range(0, n, PAGE):
        j = get(dict(where=f"STATE='{st}'", outFields=FIELDS, returnGeometry="false", orderByFields="OBJECTID",
                     resultOffset=off, resultRecordCount=PAGE, f="json"))
        rows += [f["attributes"] for f in j["features"]]
    assert len(rows) == n, (st, len(rows), n)
    np.savez_compressed(fn, geoid=np.array([a["GEOID"] for a in rows]),
        lat=np.array([float(a["INTPTLAT"]) for a in rows]), lon=np.array([float(a["INTPTLON"]) for a in rows]),
        hu=np.array([a["HU100"] for a in rows], float), pop=np.array([a["POP100"] for a in rows], float),
        land=np.array([a["AREALAND"] for a in rows], float), water=np.array([a["AREAWATER"] for a in rows], float))
    print(st, n, flush=True)
    return fn

def load():
    fns = [fetch_state(s) for s in STATES]
    parts = [dict(np.load(f)) for f in fns]
    return {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}

if __name__ == "__main__":
    os.makedirs(CACHE, exist_ok=True)
    with cf.ThreadPoolExecutor(4) as ex:
        list(ex.map(fetch_state, STATES))
    d = load()
    print("blocks", len(d["hu"]), "housing units", int(d["hu"].sum()), "people", int(d["pop"].sum()))

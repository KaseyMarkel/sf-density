"""England & Wales, Spain and France: densest squares on the same 100 m lattice as the US.

Run: python europe.py uk|spain|france      (downloads are cached in data/cache/)
Writes data/raw/{uk,spain,france}_top.json (format in build_tables.py).
"""
import io, os, sys, json, time, zipfile
import numpy as np, requests
from pyproj import Transformer
from windows import window_tops, place_best

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "..", "data", "cache")
RAW = os.path.join(HERE, "..", "data", "raw")
SIZES = [10, 20, 30, 50, 100]  # 1, 2, 3, 5, 10 km at 100 m cells
KEEP = 100
LONDON = set("""Barking and Dagenham|Barnet|Bexley|Brent|Bromley|Camden|City of London|Croydon|Ealing|Enfield|Greenwich|
Hackney|Hammersmith and Fulham|Haringey|Harrow|Havering|Hillingdon|Hounslow|Islington|Kensington and Chelsea|
Kingston upon Thames|Lambeth|Lewisham|Merton|Newham|Redbridge|Richmond upon Thames|Southwark|Sutton|Tower Hamlets|
Waltham Forest|Wandsworth|Westminster""".replace("\n", "").split("|"))


def dump_places(country, key, x, y, vals, place, names, to_wgs84):
    """Each place's best square of each size (see windows.place_best) -> data/raw/<country>_places.json."""
    pb = place_best(key, x, y, vals, place, SIZES)
    places = {}
    for metric in pb:
        for s, res in pb[metric].items():
            for p, w in res.items():
                lon, lat = to_wgs84[int(w["key"])]((w["ax"] + s / 2) * 100, (w["ay"] + s / 2) * 100)
                e = places.setdefault(str(p), dict(name=names[p], best={}))
                e["best"][f"{metric}_{s // 10}km"] = dict(homes=round(float(w["homes"])), people=round(float(w["people"])),
                    land_km2=round(float(w["land"]) / 1e6, 3) if "land" in w else None, lat=round(lat, 5), lon=round(lon, 5))
    fn = os.path.join(RAW, f"{country.lower()}_places.json")
    json.dump(dict(rule="own residents/homes only", places=places), open(fn, "w"), ensure_ascii=False)
    print("wrote", fn, len(places))


def cached(name, url):
    fn = os.path.join(CACHE, name)
    if not os.path.exists(fn):
        os.makedirs(CACHE, exist_ok=True)
        r = requests.get(url, timeout=1800); r.raise_for_status()
        open(fn, "wb").write(r.content)
    return fn


def dump(country, res, to_wgs84, label, extra_note):
    """res from window_tops; to_wgs84[key](x, y) -> (lon, lat); label(key, x, y) -> str."""
    out = {"country": country, "note": extra_note, "rows": []}
    for metric in res:
        for s, d in res[metric].items():
            for i in range(len(d["v"])):
                k = int(d["key"][i]); x = (d["ax"][i] + s / 2) * 100; y = (d["ay"][i] + s / 2) * 100
                lon, lat = to_wgs84[k](x, y)
                out["rows"].append(dict(metric=metric, km=s // 10, rank=i + 1, homes=round(float(d["homes"][i])),
                    people=round(float(d["people"][i])),
                    land_km2=round(float(d["land"][i]) / 1e6, 3) if "land" in d else None,
                    lat=round(lat, 5), lon=round(lon, 5), where=label(k, x, y)))
    fn = os.path.join(RAW, f"{country.lower()}_top.json")
    json.dump(out, open(fn, "w"), ensure_ascii=False, indent=0)
    print("wrote", fn, len(out["rows"]))


def nearest(xy, x, y):
    return int(np.argmin((xy[:, 0] - x) ** 2 + (xy[:, 1] - y) ** 2))


def uk():
    """Census 2021 (England & Wales): TS001 usual residents and TS041 households by output area,
    placed at the ONS output-area centroid (British National Grid). Land = generalised clipped OA area."""
    def table(code):
        z = zipfile.ZipFile(cached(f"uk_{code}.zip", f"https://www.nomisweb.co.uk/output/census/2021/census2021-{code}.zip"))
        txt = z.read(f"census2021-{code}-oa.csv").decode()
        return {r.split(",")[2].strip('"'): float(r.split(",")[3]) for r in txt.splitlines()[1:] if r}
    pop, hh = table("ts001"), table("ts041")
    fn = os.path.join(CACHE, "uk_oa.json")
    if not os.path.exists(fn):
        svc = ("https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/"
               "OA_2021_EW_BGC_V2_RUC/FeatureServer/0/query")
        rows = []
        for off in range(0, 190000, 2000):
            for t in range(5):
                try:
                    f = requests.get(svc, params=dict(where="1=1", outFields="OA21CD,LSOA21NM,BNG_E,BNG_N,Shape__Area",
                        returnGeometry="false", orderByFields="FID", resultOffset=off, resultRecordCount=2000, f="json"),
                        timeout=120).json()["features"]
                    break
                except Exception as e:
                    print("retry", e); time.sleep(5)
            rows += [x["attributes"] for x in f]
        json.dump(rows, open(fn, "w"))
    rows = json.load(open(fn))
    assert len(rows) == len(pop) == len(hh), (len(rows), len(pop), len(hh))
    x = np.array([a["BNG_E"] for a in rows], float); y = np.array([a["BNG_N"] for a in rows], float)
    vals = dict(homes=np.array([hh[a["OA21CD"]] for a in rows]), people=np.array([pop[a["OA21CD"]] for a in rows]),
                land=np.array([a["Shape__Area"] for a in rows], float))
    print("UK OAs", len(rows), "people", vals["people"].sum(), "households", vals["homes"].sum())
    res = window_tops(np.zeros(len(x), int), x, y, vals, SIZES, keep=KEEP)
    lad = [a["LSOA21NM"].rsplit(" ", 1)[0] for a in rows]; xy = np.c_[x, y]
    tr = Transformer.from_crs(27700, 4326, always_xy=True)
    dump("UK", res, {0: tr.transform}, lambda k, X, Y: lad[nearest(xy, X, Y)],
         "Homes = households (occupied homes). People = usual residents.")
    lad = [("London" if n in LONDON else n) for n in lad]
    lad_names = sorted(set(lad)); lad_id = {n: i for i, n in enumerate(lad_names)}
    dump_places("UK", np.zeros(len(x), int), x, y, vals, np.array([lad_id[n] for n in lad]), lad_names, {0: tr.transform})


def spain():
    """Census 2021: INE indicators by census section (t1_1 people, t18_1 all dwellings = t19_1 main
    + t19_2 other), placed at each section's area centroid. Projected to ETRS89-LAEA (EPSG:3035, equal-area);
    the Canaries to UTM 28N (EPSG:32628). Land = section polygon area."""
    import shapefile
    ind = {}
    lines = open(cached("es_ind.csv", "https://www.ine.es/censos2021/C2021_Indicadores.csv"), encoding="utf-8").read().splitlines()
    h = lines[0].split(",")
    i18, i1 = h.index("t18_1"), h.index("t1_1")
    for l in lines[1:]:
        c = l.split(",")
        if len(c) > i18:
            f = lambda v: float(v) if v not in ("", ".") else 0.0
            ind[c[1] + c[2] + c[3] + c[4]] = (f(c[i18]), f(c[i1]))
    z = zipfile.ZipFile(cached("es_secc.zip", "https://www.ine.es/censos2021/Cartografia_secc.zip"))
    base = next(n for n in z.namelist() if n.endswith(".shp"))[:-4]
    sf = shapefile.Reader(shp=io.BytesIO(z.read(base + ".shp")), dbf=io.BytesIO(z.read(base + ".dbf")))
    to = {0: Transformer.from_crs(25830, 3035, always_xy=True), 1: Transformer.from_crs(25830, 32628, always_xy=True)}
    K, X, Y, HU, POP, LAND, meta = [], [], [], [], [], [], []
    missing = 0
    for sr in sf.iterShapeRecords():
        r = sr.record; cusec = r["CUSEC"]
        if cusec not in ind:
            missing += 1; continue
        k = 1 if r["CPRO"] in ("35", "38") else 0
        p = np.array(sr.shape.points)
        px, py = to[k].transform(p[:, 0], p[:, 1])
        parts = list(sr.shape.parts) + [len(p)]
        A = cx = cy = 0.0
        for a, b in zip(parts[:-1], parts[1:]):  # signed shoelace over all rings (holes cancel)
            xx, yy = px[a:b], py[a:b]
            cr = xx[:-1] * yy[1:] - xx[1:] * yy[:-1]
            A += cr.sum() / 2; cx += ((xx[:-1] + xx[1:]) * cr).sum(); cy += ((yy[:-1] + yy[1:]) * cr).sum()
        cx /= 6 * A; cy /= 6 * A
        dw, pop = ind[cusec]
        K.append(k); X.append(cx); Y.append(cy); HU.append(dw); POP.append(pop); LAND.append(abs(A))
        meta.append((r["NMUN"], r["CDIS"]))
    print("Spain sections", len(K), "missing indicators", missing, "people", sum(POP), "dwellings", sum(HU))
    K, X, Y = np.array(K), np.array(X), np.array(Y)
    res = window_tops(K, X, Y, dict(homes=np.array(HU), people=np.array(POP), land=np.array(LAND)), SIZES, keep=KEEP)
    back = {0: Transformer.from_crs(3035, 4326, always_xy=True).transform,
            1: Transformer.from_crs(32628, 4326, always_xy=True).transform}
    def label(k, x, y):
        sel = np.nonzero(K == k)[0]
        j = sel[nearest(np.c_[X[sel], Y[sel]], x, y)]
        return f"{meta[j][0]}|{meta[j][1]}"
    dump("Spain", res, back, label, "Homes = all dwellings (incl. empty and second homes). People = residents.")
    mun_names = sorted(set(m[0] for m in meta)); mun_id = {n: i for i, n in enumerate(mun_names)}
    dump_places("Spain", K, X, Y, dict(homes=np.array(HU), people=np.array(POP), land=np.array(LAND)),
                np.array([mun_id[m[0]] for m in meta]), mun_names, back)


def france():
    """INSEE Filosofi 2021, 200 m grid (metropolitan France, EPSG:3035). people = ind (individuals in
    fiscal households), homes = men (fiscal households = occupied main residences). Each 200 m cell is
    split evenly over its four 100 m sub-cells. No land area (the grid lists inhabited cells only)."""
    import pandas as pd
    fn = cached("fr_filosofi_2021.parquet", "https://static.data.gouv.fr/resources/revenus-pauvrete-et-niveau-de-vie-donnees-"
                "carroyees-dispositif-fichier-localise-social-et-fiscal-filosofi/20260309-120901/carreaux-200m-met-3035-2021.parquet")
    d = pd.read_parquet(fn, columns=["idcar_200m", "ind", "men"])
    nm = d["idcar_200m"].str.extract(r"N(\d+)E(\d+)").astype(float)
    n0, e0 = nm[0].to_numpy(), nm[1].to_numpy()
    print("France cells", len(d), "people", d["ind"].sum(), "households", d["men"].sum())
    xs, ys = [], []
    for dx in (50, 150):
        for dy in (50, 150):
            xs.append(e0 + dx); ys.append(n0 + dy)
    x, y = np.concatenate(xs), np.concatenate(ys)
    vals = dict(homes=np.tile(d["men"].to_numpy() / 4, 4), people=np.tile(d["ind"].to_numpy() / 4, 4))
    res = window_tops(np.zeros(len(x), int), x, y, vals, SIZES, keep=KEEP)
    tr = Transformer.from_crs(3035, 4326, always_xy=True)
    labels_fn = os.path.join(CACHE, "fr_labels.json")
    labels = json.load(open(labels_fn)) if os.path.exists(labels_fn) else {}
    def label(k, x, y):
        lon, lat = tr.transform(x, y)
        key = f"{lat:.4f},{lon:.4f}"
        if key not in labels:
            u = "https://geo.api.gouv.fr/communes"
            for typ in ("arrondissement-municipal", None):
                p = dict(lat=lat, lon=lon, fields="nom")
                if typ: p["type"] = typ
                j = requests.get(u, params=p, timeout=60).json()
                if j: labels[key] = j[0]["nom"]; break
            else:
                labels[key] = ""
            json.dump(labels, open(labels_fn, "w"), ensure_ascii=False)
            time.sleep(0.05)
        return labels[key]
    dump("France", res, {0: tr.transform}, label,
         "Filosofi 2021. Homes = fiscal households (occupied main homes). People = individuals in fiscal households "
         "(excludes people in institutions and some students).")


if __name__ == "__main__":
    {"uk": uk, "spain": spain, "france": france}[sys.argv[1]]()

"""Merge data/raw/{us,uk,spain,france}_top.json and *_places.json into the website tables and the spreadsheet.

Raw row: {metric, km, rank, homes, people, land_km2, lat, lon, where}. `where` is country-specific:
  US      "place|county subdivision|county|state FIPS"   (TIGERweb names at the square's centre)
  UK      local authority of the nearest output area
  Spain   "municipality|district code"
  France  commune or municipal arrondissement (geo.api.gouv.fr)
US rows carry scope "US" (whole country) or "CA" (California's own top 100).
Places files: each place's best square of each size counting only its own residents/homes
(windows.place_best), used for the summary by city
(US, England & Wales, Spain). France has no place file, so its cities come from its top-100 lists.
Writes data/derived/tables.json (site) and data/derived/densest_squares.xlsx.
"""
import os, json
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "..", "data", "raw")
OUT = os.path.join(HERE, "..", "data", "derived")
SIZES = [1, 2, 3, 5, 10]
TOP = 100
SCOPES = [("US", "US"), ("CA", "California"), ("UK", "England & Wales"), ("Spain", "Spain"), ("France", "France")]
US_CITY = {"San Francisco": ("San Francisco city", "CA"), "New York": ("New York city", "NY"), "Chicago": ("Chicago city", "IL"),
           "Boston": ("Boston city", "MA"), "Philadelphia": ("Philadelphia city", "PA"), "Washington DC": ("Washington city", "DC"),
           "Los Angeles": ("Los Angeles city", "CA"), "Seattle": ("Seattle city", "WA"), "Miami": ("Miami city", "FL")}
ES_CITY = {"Barcelona": "Barcelona", "L'Hospitalet de Llobregat": "Hospitalet de Llobregat, L'", "Madrid": "Madrid", "Valencia": "València"}
US_RANKED = 40   # US places shown in the "US cities ranked" view: union of the top 40 by each measure and size
ST = {"36": "NY", "06": "CA", "17": "IL", "12": "FL", "42": "PA", "34": "NJ", "53": "WA", "11": "DC", "25": "MA",
      "15": "HI", "08": "CO", "24": "MD", "27": "MN", "41": "OR", "48": "TX", "51": "VA", "72": "PR", "55": "WI",
      "13": "GA", "22": "LA", "32": "NV", "09": "CT", "26": "MI", "39": "OH", "04": "AZ"}
LONDON = set("""Barking and Dagenham|Barnet|Bexley|Brent|Bromley|Camden|City of London|Croydon|Ealing|Enfield|Greenwich|
Hackney|Hammersmith and Fulham|Haringey|Harrow|Havering|Hillingdon|Hounslow|Islington|Kensington and Chelsea|
Kingston upon Thames|Lambeth|Lewisham|Merton|Newham|Redbridge|Richmond upon Thames|Southwark|Sutton|Tower Hamlets|
Waltham Forest|Wandsworth|Westminster""".replace("\n", "").split("|"))
BCN = {"01": "Ciutat Vella", "02": "Eixample", "03": "Sants-Montjuïc", "04": "Les Corts", "05": "Sarrià-Sant Gervasi",
       "06": "Gràcia", "07": "Horta-Guinardó", "08": "Nou Barris", "09": "Sant Andreu", "10": "Sant Martí"}
MAD = {"01": "Centro", "02": "Arganzuela", "03": "Retiro", "04": "Salamanca", "05": "Chamartín", "06": "Tetuán",
       "07": "Chamberí", "08": "Fuencarral-El Pardo", "09": "Moncloa-Aravaca", "10": "Latina", "11": "Carabanchel",
       "12": "Usera", "13": "Puente de Vallecas", "14": "Moratalaz", "15": "Ciudad Lineal", "16": "Hortaleza",
       "17": "Villaverde", "18": "Villa de Vallecas", "19": "Vicálvaro", "20": "San Blas-Canillejas", "21": "Barajas"}
ES_NAMES = {"Hospitalet de Llobregat, L'": "L'Hospitalet de Llobregat", "València": "Valencia"}
# San Francisco neighbourhood label points (same list as the map)
SF_NB = [("Tenderloin", 37.7840, -122.4141), ("Nob Hill", 37.7925, -122.4161), ("Chinatown", 37.7968, -122.4082),
         ("North Beach", 37.8010, -122.4105), ("Financial District", 37.7912, -122.3972), ("SoMa", 37.7770, -122.4040),
         ("Mission Bay", 37.7705, -122.3912), ("Potrero Hill", 37.7595, -122.4010), ("Mission", 37.7599, -122.4160),
         ("Castro", 37.7615, -122.4350), ("Noe Valley", 37.7502, -122.4337), ("Haight", 37.7699, -122.4469),
         ("Western Addition", 37.7800, -122.4330), ("Pacific Heights", 37.7925, -122.4382), ("Marina", 37.8030, -122.4368),
         ("Polk Gulch", 37.7905, -122.4205), ("Civic Center", 37.7793, -122.4176), ("Hayes Valley", 37.7759, -122.4245),
         ("Russian Hill", 37.8011, -122.4194), ("Japantown", 37.7854, -122.4295), ("Duboce Triangle", 37.7685, -122.4330)]
HOMES_KIND = {"US": "housing units (incl. vacant)", "Spain": "dwellings (incl. empty and second homes)",
              "UK": "households (occupied homes)", "France": "fiscal households (occupied homes)"}
CITIES = [("San Francisco", "US"), ("New York", "US"), ("Chicago", "US"), ("Boston", "US"), ("Philadelphia", "US"),
          ("Washington DC", "US"), ("Los Angeles", "US"), ("Seattle", "US"), ("Miami", "US"),
          ("London", "UK"), ("Paris", "France"), ("Lyon", "France"), ("Marseille", "France"),
          ("Barcelona", "Spain"), ("L'Hospitalet de Llobregat", "Spain"), ("Madrid", "Spain"), ("Valencia", "Spain")]


def us_where(lab):
    place, cousub, county, st = lab.split("|")
    if place == "New York city":
        return f"{cousub.replace(' borough', '')}, New York City", "New York"
    if county == "District of Columbia":
        return "Washington, DC", "Washington DC"
    city = place
    for suf in (" city", " town", " CDP", " village", " borough", " municipality", " zona urbana", " comunidad"):
        city = city.replace(suf, "")
    city = city or cousub.replace(" township", " Twp")
    if city == "San Francisco":
        return "San Francisco", city
    return f"{city}, {ST.get(st, st)}", city


def sf_nb(lat, lon):
    return min(SF_NB, key=lambda n: (n[1] - lat) ** 2 + ((n[2] - lon) * 0.79) ** 2)[0]


def us_place_name(name, st):
    if name == "New York city": return "New York City"
    if name == "Washington city": return "Washington, DC"
    kind = ""
    for suf in (" city and borough", " city", " town", " CDP", " village", " borough", " township", " municipality",
                " zona urbana", " comunidad", " charter township"):
        if name.endswith(suf):
            name, kind = name[: -len(suf)], suf.strip(); break
    return f"{name}, {st}" + (" (unincorporated)" if kind in ("CDP", "zona urbana", "comunidad") else "")


def load_places(c):
    return json.load(open(os.path.join(RAW, f"{c}_places.json")))["places"]


def load():
    recs = []
    for c in ("us", "uk", "spain", "france"):
        d = json.load(open(os.path.join(RAW, f"{c}_top.json")))
        for r in d["rows"]:
            r = dict(r, country=d["country"], scope=r.get("scope", d["country"]))
            w = r["where"]
            if r["country"] == "US":
                r["where"], r["city"] = us_where(w)
            elif r["country"] == "UK":
                r["where"], r["city"] = (f"{w}, London", "London") if w in LONDON else (w, w)
            elif r["country"] == "Spain":
                mun, dist = w.split("|"); mun = ES_NAMES.get(mun, mun)
                names = {"Barcelona": BCN, "Madrid": MAD}.get(mun)
                r["where"], r["city"] = (f"{mun} ({names.get(dist, dist)})" if names else mun), mun
            else:
                if " Arrondissement" in w:
                    c0, arr = w.replace(" Arrondissement", "").split(" ", 1)
                    r["where"], r["city"] = f"{c0} ({arr})", c0
                else:
                    r["where"], r["city"] = w, w
            r["nb"] = sf_nb(r["lat"], r["lon"]) if r["city"] == "San Francisco" else ""
            recs.append(r)
    return recs


def best_val(e, metric, s):
    b = e["best"].get(f"{metric}_{s}km") if e else None
    return b


def main():
    recs = load()
    tables = {}
    for scope, _ in SCOPES:
        tables[scope] = {}
        for metric in ("homes", "people"):
            for s in SIZES:
                rows = sorted([r for r in recs if r["scope"] == scope and r["km"] == s and r["metric"] == metric],
                              key=lambda r: -r[metric])[:TOP]
                assert len(rows) == TOP, (scope, metric, s, len(rows))
                tables[scope][f"{metric}_{s}km"] = [dict(country=r["country"], where=r["where"], city=r["city"], nb=r["nb"],
                    homes=r["homes"], people=r["people"], land_km2=r["land_km2"], lat=r["lat"], lon=r["lon"]) for r in rows]
    usp, ukp, esp = load_places("us"), load_places("uk"), load_places("spain")
    us_by = {(e["name"], e["state"]): e for e in usp.values()}
    es_by = {e["name"]: e for e in esp.values()}
    london = [e for e in ukp.values() if e["name"] == "London"]

    def cell(entries, metric, s, fallback_city=None, ctry=None):
        if entries is None:  # France: best square in its top-100 list
            vals = [r for r in recs if r["city"] == fallback_city and r["country"] == ctry and r["km"] == s and r["metric"] == metric]
            b = max(vals, key=lambda r: r[metric]) if vals else None
        else:
            bs = [e["best"][f"{metric}_{s}km"] for e in entries if f"{metric}_{s}km" in e["best"]]
            b = max(bs, key=lambda r: r[metric]) if bs else None
        if not b: return None, None
        return round(b[metric] / s / s), (round(b["land_km2"] / s / s, 3) if b.get("land_km2") is not None else None)

    summary = []
    for city, ctry in CITIES:
        if ctry == "US": ents = [us_by[US_CITY[city]]]
        elif ctry == "UK": ents = london
        elif ctry == "Spain": ents = [es_by[ES_CITY[city]]]
        else: ents = None
        row = dict(city=city, country=ctry)
        for metric in ("homes", "people"):
            for s in SIZES:
                row[f"{metric}_{s}km"], row[f"{metric}_{s}km_land"] = cell(ents, metric, s, city, ctry)
        summary.append(row)

    # US places ranked: every place in the top US_RANKED for any measure and size
    keep = set()
    for metric in ("homes", "people"):
        for s in SIZES:
            k = f"{metric}_{s}km"
            ranked = sorted((p for p in usp if k in usp[p]["best"]), key=lambda p: -usp[p]["best"][k][metric])
            keep |= set(ranked[:US_RANKED])
    us_ranked = []
    for p in keep:
        e = usp[p]
        row = dict(city=us_place_name(e["name"], e["state"]), country="US", sf=e["name"] == "San Francisco city")
        for metric in ("homes", "people"):
            for s in SIZES:
                b = e["best"].get(f"{metric}_{s}km")
                row[f"{metric}_{s}km"] = round(b[metric] / s / s) if b else None
        us_ranked.append(row)
    us_ranked.sort(key=lambda r: -(r["people_1km"] or 0))
    combined = {k: sorted([r for sc in ("US", "UK", "Spain", "France") for r in tables[sc][k]],
                          key=lambda r: -r[k.split("_")[0]])[:TOP] for k in tables["US"]}
    meta = dict(homes_kind=HOMES_KIND, sizes=SIZES, top=TOP, scopes=SCOPES, us_ranked_top=US_RANKED)
    json.dump(dict(tables=tables, summary=summary, us_ranked=us_ranked, meta=meta), open(os.path.join(OUT, "tables.json"), "w"),
              ensure_ascii=False, separators=(",", ":"))

    # spreadsheet
    wb = Workbook(); wb.remove(wb.active)
    sf_fill = PatternFill("solid", fgColor="FFF2CC"); hdr = PatternFill("solid", fgColor="F3F3F3")
    ws = wb.create_sheet("Summary by city")
    ws.append(["City", "Country"] + [f"Homes/km² {s}×{s} km" for s in SIZES] + [f"People/km² {s}×{s} km" for s in SIZES])
    for row in summary:
        ws.append([row["city"], row["country"]] + [row[f"{m}_{s}km"] for m in ("homes", "people") for s in SIZES])
        if row["city"] == "San Francisco":
            for c in ws[ws.max_row]: c.fill = sf_fill
    for c in ws[1]: c.fill = hdr; c.font = Font(bold=True)
    ws.column_dimensions["A"].width = 26
    ws = wb.create_sheet("US cities ranked")
    ws.append(["Place", "Note"] + [f"Homes/km² {s}×{s} km" for s in SIZES] + [f"People/km² {s}×{s} km" for s in SIZES])
    for row in us_ranked:
        ws.append([row["city"], None] + [row[f"{m}_{s}km"] for m in ("homes", "people") for s in SIZES])
        if row["sf"]:
            for c in ws[ws.max_row]: c.fill = sf_fill
    ws.cell(1, 2).value = "Each place's best square counting only its own residents/homes"
    for c in ws[1]: c.fill = hdr; c.font = Font(bold=True)
    ws.column_dimensions["A"].width = 40
    lists = [("All countries", combined)] + [(label, tables[sc]) for sc, label in SCOPES]
    for metric, label in (("homes", "Homes"), ("people", "People")):
        for s in SIZES:
            ws = wb.create_sheet(f"{label} {s}x{s} km")
            ws.append(["List", "Rank", "Country", "Where", "SF neighbourhood", "Homes", "Homes/km²", "People", "People/km²",
                       "Land share of square", "Homes counted as", "Centre lat", "Centre lon"])
            for lname, tb in lists:
              for i, r in enumerate(tb[f"{metric}_{s}km"], 1):
                ws.append([lname, i, r["country"], r["where"], r["nb"] or None, r["homes"], round(r["homes"] / s / s), r["people"],
                           round(r["people"] / s / s), (round(r["land_km2"] / s / s, 3) if r["land_km2"] is not None else None),
                           HOMES_KIND[r["country"]], r["lat"], r["lon"]])
                if r["city"] == "San Francisco":
                    for c in ws[ws.max_row]: c.fill = sf_fill
            for c in ws[1]: c.fill = hdr; c.font = Font(bold=True)
            ws.column_dimensions["A"].width = 16; ws.column_dimensions["D"].width = 34; ws.column_dimensions["K"].width = 34
            ws.freeze_panes = "A2"
    wb.save(os.path.join(OUT, "densest_squares.xlsx"))

    for metric in ("homes", "people"):
        for s in SIZES:
            t = combined[f"{metric}_{s}km"]
            sf = [i + 1 for i, r in enumerate(t) if r["city"] == "San Francisco"]
            us_non_ny = next(((i + 1, r["where"], round(r[metric] / s / s)) for i, r in enumerate(t)
                              if r["country"] == "US" and r["city"] != "New York"), None)
            print(f"{metric:6} {s:2}km  #1 {t[0]['where']} {round(t[0][metric]/s/s)}  SF ranks {sf[:5]}  best US non-NYC {us_non_ny}")
    for row in summary:
        print(row["city"], [row[f"people_{s}km"] for s in SIZES], [row[f"homes_{s}km"] for s in SIZES])
    for metric in ("people", "homes"):
        for s in SIZES:
            k = f"{metric}_{s}km"
            rk = sorted([r for r in us_ranked if r[k]], key=lambda r: -r[k])
            sf = next(i for i, r in enumerate(rk) if r["sf"])
            print(k, "US places at or above SF:", [(r["city"], r[k]) for r in rk[:sf + 1]])


if __name__ == "__main__":
    main()

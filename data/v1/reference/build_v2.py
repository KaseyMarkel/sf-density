import json
from pyproj import Transformer
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

SIZES = [1, 2, 3, 5, 10]
ST = {"36": "NY", "06": "CA", "17": "IL", "12": "FL", "42": "PA", "34": "NJ", "53": "WA", "11": "DC", "25": "MA",
      "15": "HI", "08": "CO", "24": "MD", "27": "MN", "41": "OR", "48": "TX", "51": "VA", "72": "PR", "55": "WI",
      "13": "GA", "22": "LA", "32": "NV"}
SF_LABELS = {
    (37.7869, -122.41372): "Tenderloin / Lower Nob Hill",
    (37.79644, -122.41245): "Chinatown / Nob Hill",
    (37.78641, -122.41593): "Tenderloin / Nob Hill / Polk Gulch",
    (37.78849, -122.41909): "Tenderloin, Nob Hill, Chinatown, Polk Gulch, Civic Center",
    (37.75816, -122.43062): "Castro / Noe Valley / Mission Dolores",
}
LONDON = set("""Barking and Dagenham|Barnet|Bexley|Brent|Bromley|Camden|City of London|Croydon|Ealing|Enfield|Greenwich|Hackney|
Hammersmith and Fulham|Haringey|Harrow|Havering|Hillingdon|Hounslow|Islington|Kensington and Chelsea|Kingston upon Thames|
Lambeth|Lewisham|Merton|Newham|Redbridge|Richmond upon Thames|Southwark|Sutton|Tower Hamlets|Waltham Forest|Wandsworth|
Westminster""".replace("\n", "").split("|"))
BCN = {"01": "Ciutat Vella", "02": "Eixample", "03": "Sants-Montjuïc", "04": "Les Corts", "05": "Sarrià-Sant Gervasi",
       "06": "Gràcia", "07": "Horta-Guinardó", "08": "Nou Barris", "09": "Sant Andreu", "10": "Sant Martí"}
MAD = {"01": "Centro", "02": "Arganzuela", "03": "Retiro", "04": "Salamanca", "05": "Chamartín", "06": "Tetuán",
       "07": "Chamberí", "08": "Fuencarral-El Pardo", "09": "Moncloa-Aravaca", "10": "Latina", "11": "Carabanchel",
       "12": "Usera", "13": "Puente de Vallecas", "14": "Moratalaz", "15": "Ciudad Lineal", "16": "Hortaleza",
       "17": "Villaverde", "18": "Villa de Vallecas", "19": "Vicálvaro", "20": "San Blas-Canillejas", "21": "Barajas"}
HOMES_KIND = {"US": "housing units (incl. vacant)", "Spain": "dwellings (incl. empty/second homes)",
              "UK": "households (occupied homes)", "France": "households (occupied homes)"}

recs = []  # dict(country, where, city, homes, people, lat, lon, size, metric)

def add(country, where, city, homes, people, lat, lon, size, metric, nb=""):
    recs.append(dict(country=country, where=where, city=city, homes=homes, people=people, lat=lat, lon=lon,
                     size=size, metric=metric, nb=nb))

# ---- US
def us_where(place, cousub, county, st):
    s = ST.get(st, st)
    if place == "New York city":
        b = cousub.replace(" borough", "")
        return f"{b}, New York City", "New York"
    if county == "District of Columbia":
        return "Washington, DC", "Washington DC"
    city = place.replace(" city", "").replace(" town", "").replace(" CDP", "").replace(" village", "").replace(" borough", "") \
        if place else cousub.replace(" township", " Twp")
    return f"{city}, {s}", city

for fn, sizes in (("raw.json", (1, 2, 3)), ("raw_us_big.json", (5, 10))):
    d = json.load(open(fn))
    for key, lines in d.items():
        metric = "homes" if key.startswith("hu") else "people"
        size = int(key[2:]) if key.startswith("hu") else int(key[3:])
        if fn == "raw.json":
            size = {"10": 1, "20": 2, "30": 3}[key[-2:]]
        for ln in lines:
            main, other, lat, lon, place, cousub, county, st = ln.split("~")
            main, other, lat, lon = int(main), int(other), float(lat), float(lon)
            homes, people = (main, other) if metric == "homes" else (other, main)
            where, city = us_where(place, cousub, county, st)
            nb = SF_LABELS.get((lat, lon), "") if county == "San Francisco County" else ""
            add("US", where, city, homes, people, lat, lon, size, metric, nb)

# ---- UK (BNG)
tuk = Transformer.from_crs(27700, 4326, always_xy=True)
for key, lines in json.load(open("raw_uk.json")).items():
    metric = "homes" if key.startswith("hu") else "people"
    size = int(key[2:] if metric == "homes" else key[3:])
    for ln in lines:
        main, other, e, n, lad = ln.split("~")
        main, other = int(main), int(other)
        lon, lat = tuk.transform(float(e), float(n))
        homes, people = (main, other) if metric == "homes" else (other, main)
        if lad in LONDON:
            where, city = f"{lad}, London", "London"
        else:
            where, city = lad, lad
        add("UK", where, city, homes, people, lat, lon, size, metric)

# ---- Spain (ETRS89 UTM 30N)
tes = Transformer.from_crs(25830, 4326, always_xy=True)
for key, lines in json.load(open("raw_es.json")).items():
    metric = "homes" if key.startswith("hu") else "people"
    size = int(key[2:] if metric == "homes" else key[3:])
    for ln in lines:
        main, other, x, y, _k, lab = ln.split("~")
        main, other = int(main), int(other)
        lon, lat = tes.transform(float(x), float(y))
        homes, people = (main, other) if metric == "homes" else (other, main)
        mun, dist = lab.split("|")
        if mun == "Barcelona":
            where = f"Barcelona ({BCN.get(dist, dist)})"
        elif mun == "Madrid":
            where = f"Madrid ({MAD.get(dist, dist)})"
        else:
            where = mun
        add("Spain", where, mun, homes, people, lat, lon, size, metric)

# ---- France (LAEA 3035), 2010 data
tfr = Transformer.from_crs(3035, 4326, always_xy=True)
frl = json.load(open("fr_labels.json"))
for key, lines in json.load(open("raw_fr.json")).items():
    metric = "homes" if key.startswith("hu") else "people"
    size = int(key[2:] if metric == "homes" else key[3:])
    for ln in lines:
        main, other, x, y = ln.split("~")
        main, other = int(main), int(other)
        lon, lat = tfr.transform(float(x), float(y))
        lab = frl.get(f"{round(lat, 4)},{round(lon, 4)}", "")
        homes, people = (main, other) if metric == "homes" else (other, main)
        if " Arrondissement" in lab:
            c, arr = lab.replace(" Arrondissement", "").split(" ", 1)
            where, city = f"{c} ({arr})", c
        else:
            where, city = lab, lab
        add("France", where, city, homes, people, lat, lon, size, metric)

# ---- workbook
wb = Workbook()
wb.remove(wb.active)
sf_fill = PatternFill("solid", fgColor="FFF2CC")
hdr_fill = PatternFill("solid", fgColor="F3F3F3")

def style(ws, widths, numcols):
    for c in ws[1]:
        c.fill = hdr_fill
    for col in numcols:
        for c in ws[col][1:]:
            c.number_format = "#,##0"
    ws.freeze_panes = "A2"
    for col, w in widths.items():
        ws.column_dimensions[col].width = w

# Summary first
CITIES = [("San Francisco", "US"), ("New York", "US"), ("Chicago", "US"), ("Boston", "US"), ("Philadelphia", "US"),
          ("Washington DC", "US"), ("Los Angeles", "US"), ("Seattle", "US"), ("Miami", "US"),
          ("London", "UK"), ("Paris", "France"), ("Lyon", "France"), ("Marseille", "France"),
          ("Barcelona", "Spain"), ("L'Hospitalet de Llobregat", "Spain"), ("Madrid", "Spain"), ("València", "Spain")]
alias = {"Hospitalet de Llobregat, L'": "L'Hospitalet de Llobregat"}
for r in recs:
    r["city"] = alias.get(r["city"], r["city"])
ws = wb.create_sheet("Summary by city")
ws.append(["City", "Country"] + [f"Homes/km² {s}×{s}" for s in SIZES] + [f"People/km² {s}×{s}" for s in SIZES])
for city, ctry in CITIES:
    row = [city, ctry]
    for metric in ("homes", "people"):
        for s in SIZES:
            vals = [r[metric] for r in recs if r["city"] == city and r["country"] == ctry and r["size"] == s and r["metric"] == metric]
            row.append(round(max(vals) / (s * s)) if vals else None)
    ws.append(row)
    if city == "San Francisco":
        for c in ws[ws.max_row]:
            c.fill = sf_fill
style(ws, {"A": 26, "B": 9, **{c: 13 for c in "CDEFGHIJKL"}}, "CDEFGHIJKL")
ws.append([])
ws.append(["Each number is the city's densest square of that size (best non-overlapping square whose center is in the city). Blank = that city has no square in the lists the tables are built from (see Method)."])
ws.append(["Homes are counted differently by country: US housing units and Spanish dwellings include vacant and second homes; UK and French figures count occupied homes (households) only. People/km² is the like-for-like comparison."])

for metric, label in (("homes", "Homes"), ("people", "People")):
    for s in SIZES:
        ws = wb.create_sheet(f"{label} {s}x{s} km")
        ws.append(["Rank", "Country", "Where", "SF neighborhood", "Homes", "Homes / km²", "People", "People / km²",
                   "People per home", "Homes counted as", "Center (lat, lon)", "Map"])
        rows = sorted([r for r in recs if r["size"] == s and r["metric"] == metric], key=lambda r: -r[metric])[:50]
        zoom = {1: 15, 2: 14, 3: 14, 5: 13, 10: 12}[s]
        for i, r in enumerate(rows, 1):
            ws.append([i, r["country"], r["where"], r["nb"] or None, r["homes"], round(r["homes"] / s / s), r["people"],
                       round(r["people"] / s / s), round(r["people"] / r["homes"], 2) if r["homes"] else None,
                       HOMES_KIND[r["country"]], f"{r['lat']:.5f}, {r['lon']:.5f}",
                       f'=HYPERLINK("https://www.google.com/maps/@{r["lat"]:.5f},{r["lon"]:.5f},{zoom}z","map")'])
            if r["city"] == "San Francisco" and r["country"] == "US":
                for c in ws[ws.max_row]:
                    c.fill = sf_fill
        for c in ws["I"][1:]:
            c.number_format = "0.00"
        style(ws, {"A": 6, "B": 8, "C": 34, "D": 26, "E": 11, "F": 12, "G": 11, "H": 12, "I": 10, "J": 30, "K": 20, "L": 7},
              "EFGH")

ws = wb.create_sheet("Method")
notes = [
    "How these were computed",
    "Squares slide across each country in 100 m steps. Each list is greedy and non-overlapping: take the best square, drop every square overlapping it, repeat. 'Where' is the area at the square's center.",
    "Each small area counts entirely at one point (its interior point or centroid). Each list mixes all four countries; its rank is within that mix.",
    "US — 2020 Census (TIGERweb). 1–3 km squares: census blocks, leaving out blocks under 1,000 homes/km² and 2,000 people/km² (an undercount of at most 1,000 homes per km² of square, far less in practice). 5 and 10 km squares: census block groups. Homes = housing units, vacant ones included.",
    "UK — England & Wales only, 2021 Census (Nomis tables TS001 usual residents and TS041 households) by output area (~130 households each), placed at the ONS output-area centroid. Homes = households, i.e. occupied homes only. Scotland and Northern Ireland are not included.",
    "Spain — 2021 Census (INE indicators by census section, ~1,500 people each), placed at each section's area centroid from INE's section boundaries. Homes = all dwellings (t18_1), including empty and second homes. Canary Islands coordinates are in mainland UTM zone 30, which inflates their areas a few percent.",
    "France — mainland only, and older data: INSEE 2010 200 m grid of fiscal households (via the data.gouv.fr CSV copy). People = individuals in fiscal households; homes = fiscal households, apportioned from INSEE's grouped rectangles to each 200 m cell by population. INSEE's newer 2019 and 2021 grids come as .7z or .parquet files I couldn't open in this setup, so Paris figures reflect 2010.",
    "Comparability: people per km² is the cleanest cross-country measure. Homes are counted differently: US and Spain include vacant and second homes; UK and France count occupied homes only, so they look a little less dense by that measure (vacancy is often 5–15% in city cores).",
    "Lists below each country's cut-off were not kept: for the UK, Spain and France, only each country's top 10 plus any square dense enough to make the combined top 50 were retained. That is why some cities are blank on the summary tab at some sizes.",
    "Built by Kasey Markel and Claude Opus 5.5",
]
for n in notes:
    ws.append([n])
ws["A1"].font = Font(bold=True)
ws.column_dimensions["A"].width = 150
for r in ws.iter_rows(min_row=2):
    r[0].alignment = Alignment(wrap_text=True)

wb.save("us_eu_densest_squares_v2.xlsx")

# quick printout
for metric in ("homes", "people"):
    for s in SIZES:
        rows = sorted([r for r in recs if r["size"] == s and r["metric"] == metric], key=lambda r: -r[metric])[:50]
        sf = [i + 1 for i, r in enumerate(rows) if r["city"] == "San Francisco"]
        top = [(r["country"], r["where"], round(r[metric] / s / s)) for r in rows[:5]]
        cnt = {}
        for r in rows:
            cnt[r["country"]] = cnt.get(r["country"], 0) + 1
        print(metric, s, "SF ranks", sf, cnt)
        print("   ", top)

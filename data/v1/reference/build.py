import json
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

raw = json.load(open("raw.json"))
ST = {"36": "NY", "06": "CA", "17": "IL", "12": "FL", "42": "PA", "34": "NJ", "53": "WA",
      "11": "DC", "25": "MA", "15": "HI", "08": "CO"}
SF_LABELS = {  # hand labels for SF squares (by center lat, lon)
    (37.7869, -122.41372): "Tenderloin / Lower Nob Hill",
    (37.79644, -122.41245): "Chinatown / Nob Hill",
    (37.78641, -122.41593): "Tenderloin / Nob Hill / Polk Gulch",
    (37.78849, -122.41909): "Tenderloin, Nob Hill, Chinatown, Polk Gulch, Civic Center",
    (37.75816, -122.43062): "Castro / Noe Valley / Mission Dolores",
}

def where(place, cousub, county, st):
    s = ST.get(st, st)
    if place == "New York city":
        return f"{cousub.replace(' borough', '')}, New York, {s}"
    city = place.replace(" city", "").replace(" town", "").replace(" CDP", "") if place else cousub.replace(" township", " Twp")
    if county == "District of Columbia":
        return "Washington, DC"
    return f"{city}, {s}"

wb = Workbook()
wb.remove(wb.active)
hl = PatternFill("solid", fgColor="FFF2CC")
hdr_fill = PatternFill("solid", fgColor="F3F3F3")
specs = [("hu10", "Housing 1x1 km", "hu", 1), ("hu20", "Housing 2x2 km", "hu", 4), ("hu30", "Housing 3x3 km", "hu", 9),
         ("pop10", "Population 1x1 km", "pop", 1), ("pop20", "Population 2x2 km", "pop", 4), ("pop30", "Population 3x3 km", "pop", 9)]
for key, name, metric, area in specs:
    ws = wb.create_sheet(name)
    ws.append(["Rank", "Where", "SF neighborhood", "Housing units", "Housing units / km²",
               "Population", "People / km²", "Center (lat, lon)", "Map"])
    for i, line in enumerate(raw[key], 1):
        main, other, lat, lon, place, cousub, county, st = line.split("~")
        main, other, lat, lon = int(main), int(other), float(lat), float(lon)
        hu, pop = (main, other) if metric == "hu" else (other, main)
        sf = county == "San Francisco County"
        ws.append([i, where(place, cousub, county, st), SF_LABELS.get((lat, lon), "") if sf else "",
                   hu, round(hu / area), pop, round(pop / area), f"{lat:.5f}, {lon:.5f}",
                   f'=HYPERLINK("https://www.google.com/maps/@{lat},{lon},{15 - (area > 1) - (area > 4)}z","map")'])
        if sf:
            for c in ws[ws.max_row]:
                c.fill = hl
    for c in ws[1]:
        c.fill = hdr_fill
    for col in "DEFG":
        for c in ws[col][1:]:
            c.number_format = "#,##0"
    ws.freeze_panes = "A2"
    for col, w in zip("ABCDEFGHI", [6, 22, 30, 14, 18, 12, 14, 20, 8]):
        ws.column_dimensions[col].width = w

ws = wb.create_sheet("Method")
notes = [
    "How these were computed",
    "Data: 2020 Decennial Census, every census block (HU100 = housing units, POP100 = population, interior point), from the Census Bureau's TIGERweb service.",
    "Each block counts entirely at its interior point. Squares are axis-aligned in an equal-area (Albers) projection and slid across the country in 100 m steps.",
    "Ranking is greedy and non-overlapping: take the best square, drop every square that overlaps it, take the next best, and so on. Otherwise the top 50 would be shifted copies of one spot.",
    "Housing and population are ranked separately. Each tab is sorted by its own metric, and the other metric is shown for the same square.",
    "Blocks under 1,000 housing units/km² AND under 2,000 people/km² were left out to keep the download manageable (1.78M of ~8M blocks kept). That can understate a square by at most 1,000 housing units per km² of square, and in practice by far less, since top squares are made almost entirely of dense blocks.",
    "Covers all 50 states, DC and Puerto Rico. Highlighted rows are in San Francisco.",
    "'Where' is the city, or the borough for New York City, at the square's center. SF neighborhood labels were added by hand from the coordinates.",
    "Built by Kasey Markel and Claude Opus 5.5",
]
for n in notes:
    ws.append([n])
ws["A1"].font = Font(bold=True)
ws.column_dimensions["A"].width = 140
for r in ws.iter_rows(min_row=2):
    r[0].alignment = Alignment(wrap_text=True)
wb.save("us_densest_squares_v1.xlsx")
print("ok")

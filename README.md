# sf-density

How dense is San Francisco, really? This repo holds the code and data behind
[kaseymarkel.com/page/sf-density](https://kaseymarkel.com/page/sf-density/):

1. **An interactive San Francisco density map** (`site/sf-density-map.html`): 2020 Census homes and
   people per km² of land, at census-block, 100 m, 250 m, block-group, 500 m, tract, 1 km and ZIP-code
   resolution. One self-contained HTML file with the data embedded (about 85 KB).
2. **The densest squares in four countries**: the 100 densest non-overlapping 1, 2, 3, 5 and 10 km squares,
   by homes and by people, for the US, California (its own list), England & Wales, Spain and France
3. **Each city's densest square** of each size, for every US place (and English/Welsh local authorities and
   Spanish municipalities), counting only the city's own residents and homes
   (`data/derived/tables.json`, `data/derived/densest_squares.xlsx`).

## Reproduce

```bash
python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
cd scripts
python sf_map.py          # SF map data → data/derived/sf_map_payload.b64, patched into site/sf-density-map.html
python us_fetch.py        # all 8.17M US census blocks from TIGERweb (cached in data/cache/, ~10–30 min)
python us.py              # → data/raw/us_top.json, us_places.json  (`python us.py places` redoes only the city stage)
python europe.py uk       # → data/raw/uk_top.json
python europe.py spain    # → data/raw/spain_top.json
python europe.py france   # → data/raw/france_top.json
python build_tables.py    # → data/derived/tables.json and densest_squares.xlsx
```

`us.py` also needs the 2020 block assignment files and gazetteers in `data/cache/baf/`:
`place_SS.txt` / `mcd_SS.txt` = the `*_INCPLACE_CDP.txt` / `*_MCD.txt` member of
`https://www2.census.gov/geo/docs/maps-data/data/baf2020/BlockAssign_STSS_AB.zip`, plus
`2020_Gaz_place_national.txt` and `2020_Gaz_cousubs_national.txt` from the 2020 Gazetteer.

Downloads are cached in `data/cache/` (git-ignored, ~600 MB). The US run needs about 6 GB of RAM.
Sanity checks the scripts print: US blocks sum to 142,096,895 housing units and 334,735,155 people
(2020 Census incl. Puerto Rico); SF blocks sum to 406,628 housing units and 873,965 people.

## Method

**Densest squares** (`scripts/windows.py`). Each small census area counts in full at one point (its
interior point or centroid). Points are projected to an equal-area projection and binned on a 100 m
lattice. Squares of 1, 2, 3, 5 and 10 km slide across the lattice in 100 m steps. For each size and
measure, the list is greedy and non-overlapping: take the densest square, drop every square that overlaps
it, repeat. The implementation uses tiled 2-D prefix sums and is exact. It gives the same answer as
running the greedy over every possible square, which `windows.py`'s docstring explains and a brute-force
test confirms. Density = count ÷ the square's full area (water included). Each square's **land share** is
listed so you can see when water pulls a square down.

| Country | Data | Unit | Homes | People | Projection |
|---|---|---|---|---|---|
| US | 2020 Census (TIGERweb), all 8.17M blocks incl. DC and PR | block (interior point) | housing units, **incl. vacant** | residents | Albers equal-area (EPSG:5070; AK 3338; HI ESRI:102007; PR local) |
| England & Wales | Census 2021, Nomis TS001 + TS041 | output area (~130 households), ONS centroid | households (**occupied** homes) | usual residents | British National Grid |
| Spain | INE Census 2021 indicators by census section | section (~1,500 people), area centroid | all dwellings `t18_1`, **incl. empty and second homes** | residents `t1_1` | ETRS89-LAEA (EPSG:3035); Canaries UTM 28N |
| France | INSEE Filosofi 2021, 200 m grid | 200 m cell, split over four 100 m cells | fiscal households (**occupied** homes) | people in fiscal households | ETRS89-LAEA (EPSG:3035) |

Caveats:

- **Homes aren't counted the same way everywhere.** The US and Spain count every dwelling; England & Wales
  and France count occupied homes only. People per km² is the cleaner comparison across countries.
- **France slightly undercounts people.** Filosofi covers people in ordinary fiscal households: 94% of
  Paris's census population (1.97M of 2.10M). People in institutions, student halls and the like are left out.
- Scotland and Northern Ireland are not included (different census years and geographies).
- Land share comes from US block land area, UK output-area polygons (clipped to the coastline) and Spanish
  section polygons. The French grid lists inhabited cells only, so it has no land figure.
- The street layer on the SF map is Esri's World Transportation and gray-canvas label tiles (Esri, HERE,
  Garmin, OpenStreetMap contributors), with adjustable opacity.
- "Where" is the area at the square's centre: the place/borough (US), local authority (UK), municipality and
  district (Spain), or commune/arrondissement (France).
- **Cities** (`windows.place_best`): every square position is checked, counting only the city's own
  blocks/areas, divided by the full square area, so a small town beside Manhattan isn't credited with Manhattan.
  US cities = 2020 incorporated places and CDPs; blocks outside any place fall back to the town/township in the
  12 states where those are general-purpose governments (e.g. Weehawken, NJ). London = all 33 boroughs.
  French cities use the best square centred in the city from France's top-100 list (the grid has no communes).

**SF map** (`scripts/sf_map.py`). Block polygons from TIGERweb are rasterised onto a 50 m grid; each cell
takes the block covering most of it (sampled at 10 m). Grid views spread each block's homes and people
evenly over its cells and divide by land in each square. ZIP codes are 2020 ZCTAs, matched by block interior point.

## History

The first version was computed in browser JavaScript during a Claude chat session, using the 2010 French
grid and US blocks above a density cut-off. This repo re-ran everything end to end. Changes: all US blocks at every
size (block groups no longer stand in for 5 and 10 km), equal-area projections for Spain, Filosofi 2021 for
France (Paris figures fell: the 2010 grid's apportioning had inflated them), and a land share for each square.
The original outputs are kept in `data/v1/` for comparison.

By Kasey Markel and Claude Opus 5.5.

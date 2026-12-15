# Drainage Report Clusters, Blighted Lot Clusters, and Downhill Flow Tracing

> **Status: built**. Run `.venv/bin/python map.py` to rebuild `map.html` and `data/lot_flow.csv`.

Supports **Priority 1: Green Floodwater Infrastructure** in *Land Reuse Principles – Draft 1*:

> Find high flood risk areas (FEMA flood zones and clusters of drainage 311 reports). Shortly uphill of high flood risk areas, place retention basins …

## What it does

1. **Drainage report clusters**: blue shading where drainage 311 complaints are concentrated.
2. **Blighted lot clusters**: gray shading where blighted lots are concentrated.
3. **Downhill flow tracing**: for every blighted lot, follows the path surface water takes downhill for up to **500 m**. Lots whose path enters a flood risk area (a drainage report cluster or a FEMA flood zone), and lots already inside one, are candidates for a retention basin, bioswale, or rain garden.
4. **Drainage area test**: measures the land that drains into each lot, weighted by how much of the rain on it runs off (the **effective drainage area**). Candidates are suggested for **bioretention** if that is at least **2 times** the lot's own area, or if they are inside a FEMA flood zone. The rest are open to other uses.
   Each bioretention lot gets one of three types:

   | Lot | Type |
   | --- | --- |
   | Inside a FEMA flood zone, any size | **Floodplain restoration** |
   | Elsewhere, 2 acres or more | **Retention or detention pond** |
   | Elsewhere, under 2 acres | **Rain garden or bioswale** |
5. **Schools, houses of worship, parks, and community gardens**: pin markers from OpenStreetMap, for Priority 2 (community amenities) and Priority 3 (infill housing).

Flood risk areas are both drainage report clusters and FEMA special flood hazard areas (the 100-year floodplain), treated the same way. A trace stops at the first flood risk area it enters, and the popup names which kind it was.

Park and housing suggestions are described in [park_housing_plan.md](park_housing_plan.md).

## Decisions

| Decision                           | Choice                                                                                   |
| ---------------------------------- | ---------------------------------------------------------------------------------------- |
| Elevation source                   | USGS 3DEP elevation service, resampled to **5 m** cells                                  |
| Flow library                       | **pysheds**                                                                              |
| Question asked per lot             | **Downhill trace** from the lot, to see whether its water reaches a flood risk area, and its **upstream drainage area**, to see whether enough water reaches it |
| How much runoff bioretention needs | Effective drainage area, the lot included, at least **2 times** the lot's area (`MIN_EFFECTIVE_DRAINAGE_RATIO`). Lots inside a FEMA flood zone are exempt |
| Type of bioretention | By flood zone first, then lot size, with ponds at **2 acres or more** (`MIN_POND_ACRES`). "Inside a FEMA flood zone" goes by the lot's point, as everywhere else |
| Runoff coefficients | Midpoints of the ranges in the **Mississippi DOT** drainage manual, the same as the federal HEC-22 manual's, matched to the city's 2019 land use |
| How far counts as "shortly uphill" | **500 m** of flow path                                                                   |
| What counts as a flood risk area   | **Clusters of drainage 311 complaints** (all complaint types) **and FEMA flood zones** (AE and A) |
| Which lots are analyzed            | **All 3,210 lots** in the blight spreadsheet. Lots with no reuse recommendation are labeled "Undesignated Blighted Lot" on the map |
| Cluster rule (both overlays)       | **DBSCAN: 3+ complaints or lots within 200 m**, shaded 100 m around each clustered point |

## Data

- **Drainage complaints** (`data/JacksonDrainage.csv`): 1,829 addresses and 2,179 complaints. `Total_Complaints` ranges from 1 to 6 per address. 1,594 addresses geocode inside the study area. A few geocode far outside Jackson (one at latitude 31.25) and are dropped.
- **Blighted lots** (`data/jackson-blight-all-wards-all.csv`): 3,210 lots, all with coordinates. It is a *blight* list, not a vacancy list: it includes Board-up (400), Vehicle (639), and Structure Fire (94) cases.
- **Study area**: all blighted lots plus about 1 km of buffer, so traces near the edge don't run off the map. About 23.7 km × 25.6 km, or 5,112 × 4,746 cells at 5 m.

## How the code fits together

| File            | Job                                                                                                      |
| --------------- | -------------------------------------------------------------------------------------------------------- |
| `settings.py`   | Every tunable number                                                                                     |
| `study_area.py` | The study area as one 5 m grid in UTM meters (`GRID_SHAPE`, `GRID_TRANSFORM`), plus projection helpers |
| `points.py`     | Loads CSV points, geocoding addresses through a cached Census lookup, and drops points outside the area |
| `places.py`     | Downloads schools, houses of worship, parks, and community gardens from OpenStreetMap once and caches them as CSVs     |
| `clusters.py`   | DBSCAN clustering and cluster outlines                                                                   |
| `elevation.py`  | Downloads and caches the 5 m elevation grid                                                              |
| `flow.py`       | Flow directions, the downhill trace for each lot, and the land that drains into it                       |
| `runoff.py`     | Runoff coefficients by land use                                                                          |
| `map.py`        | Runs everything (`analyze`) and builds `map.html`                                                        |
| `export_lots.py` | Writes `data/lot_reuses.csv`, the suggested uses and popup facts as a table                             |

### Settings

```python
STUDY_AREA_LATLON = (-90.34, 32.185, -90.095, 32.41)  # west, south, east, north
PROJECTED_CRS = 'EPSG:26915'  # UTM zone 15N, measured in meters
DEM_CELL_M = 5                # elevation grid resolution
CLUSTER_DISTANCE_M = 200      # DBSCAN neighbor distance
CLUSTER_MIN_COUNT = 3         # complaints or lots within that distance, own included
CLUSTER_OUTLINE_M = 100       # shading drawn around each clustered point
MAX_FLOW_DISTANCE_M = 500     # how far downhill to trace from each lot
MIN_EFFECTIVE_DRAINAGE_RATIO = 2  # effective drainage area / lot area needed for bioretention
MIN_POND_ACRES = 2            # smallest bioretention lot suggested for a pond
```

If `STUDY_AREA_LATLON` or `DEM_CELL_M` changes, delete `data/dem_tiles/`, `data/jackson_dem_5m.tif`, and `data/jackson_flow_direction_5m.tif` so they are rebuilt for the new grid.

### Clusters (`clusters.py`)

Both overlays use the same rule, which is easy to explain to city staff: "3 or more complaints (or blighted lots) within 200 m of each other".

1. **Find cores** (`find_clusters`). A point is a core when the complaints or lots within 200 m, its own included, add up to 3 or more. This uses scikit-learn's `DBSCAN`. Complaints are weighted by `Total_Complaints`; each lot counts as 1. A single address with 3+ complaints can form a cluster by itself, and this is intended.
2. **Chain.** Cores within 200 m of each other join one cluster, and any point within 200 m of a core joins it too. The linking distance was first 100 m, then 150 m. It was raised so that neighboring clusters merge instead of overlapping as separate shapes.
3. **Outline** (`outline_clusters`). Buffer each clustered point by 100 m and merge the circles with shapely, so each shape follows its points. The outline was first 50 m; it was widened because clusters looked too localized.
4. **Map and mask.** `outlines_to_geojson` produces the shaded layers. `outlines_to_mask` rasterizes the drainage report outlines onto the 5 m grid as the target for flow tracing.

### Elevation (`elevation.py`)

One request for the whole city times out on the USGS server (a 504 after 90 s), so `download_dem()` fetches it as a **4 × 4 grid of tiles** from `3DEPElevation/ImageServer/exportImage`. Each tile is requested in UTM on exact 5 m boundaries and cached in `data/dem_tiles/`, so an interrupted download resumes. The tiles are stitched with `numpy.block` into `data/jackson_dem_5m.tif`, georeferenced from the known study area grid. A full download takes about 2–3 minutes.

### Flow (`flow.py`)

Flow directions use standard pysheds conditioning, then the D8 method: water leaves each cell toward its steepest downhill neighbor.

```python
conditioned = grid.resolve_flats(grid.fill_depressions(grid.fill_pits(dem)))
flow_direction = grid.flowdir(conditioned)
```

These take about 30 s and are cached in `data/jackson_flow_direction_5m.tif`, because they depend only on the elevation data.

For each blighted lot:

1. Find the lot's 5 m cell.
2. If the lot is **already inside** a drainage report cluster, record that and don't trace. It is not "uphill" of the flood area, but it is still a bioretention candidate, and it may matter for the constructed-wetlands question.
3. Otherwise, follow the flow directions downhill (`trace_downhill`) until the path enters a drainage report cluster, leaves the map, reaches a sink, or passes 500 m. Distance is measured along the path, so a diagonal step counts 7.1 m and a straight step 5 m.

Tracing all lots takes about a second, so results are recomputed on every run and never go stale when settings change. They are written to `data/lot_flow.csv`:

| Column                                       | Meaning                                                                                       |
| -------------------------------------------- | --------------------------------------------------------------------------------------------- |
| `parcel`, `address`, `latitude`, `longitude` | Lot identity, copied from the blight file                                                     |
| `inside`                                     | The flood risk areas the lot itself sits in: "drainage report cluster", "FEMA flood zone", or both (blank if none) |
| `drains_into`                                | The flood risk areas the downhill path first enters within 500 m (blank if none, or if the lot is inside one) |
| `flow_distance_m`                            | Path length to the first flood risk area cell (blank if none)                                  |
| `elevation_drop_m`                           | Lot elevation minus elevation where the path enters the area (from the raw elevation data)     |
| `drainage_area_m2`                           | Land whose surface water flows onto the parcel, the parcel included                            |
| `drainage_ratio`                             | That area divided by the parcel's area                                                         |
| `effective_drainage_area_m2`                 | The same land, weighted by its runoff coefficients                                             |
| `effective_drainage_ratio`                   | The effective area divided by the parcel's area, which the bioretention test uses              |

**Drainage area** (`drainage_areas`). The trace starts from a point, but the drainage area is for the whole parcel. pysheds counts the cells that drain through every cell. All the water reaching a parcel also leaves it, so adding up that count at the cells where water leaves gives the land draining in. Water that leaves and comes back within 500 m is counted once. A plain ratio of 1 means only rain falling on the lot itself.

### Lot table (`export_lots.py`)

`.venv/bin/python export_lots.py` writes `data/lot_reuses.csv`: what the popups say, with each fact in its own column for sorting and totaling. It uses the same `map.analyze` results as the map, so the two agree as long as both are rerun after a change. There is one row per blight case, so a parcel with two cases has two rows. To count parcels, remove duplicates by `parcel`; to find them, use `blight_cases_on_parcel`. A blank cell means the fact doesn't apply or isn't on record. Units are in the column names.

| Columns | Meaning |
| --- | --- |
| `address`, `parcel`, `ward`, `latitude`, `longitude` | Which lot |
| `suggested_use`, `use_category` | The use on the map, and its group: Park, Bioretention, Housing, Agriculture, or None yet |
| `bioretention_type` | Filled for bioretention lots and for parks with bioretention |
| `park_rank`, `new_residents_served` | Filled for the 40 park sites. Residents are those newly within a 10 minute walk, counting higher ranked sites first, so they can be added up |
| `lot_size_sqft`, `zoning`, `building_on_record`, `year_built`, `slope_percent` | The lot itself |
| `in_...`, `drains_into_...`, `flow_distance_m`, `elevation_drop_m` | Flood risk position, as in `lot_flow.csv`. The `drains_into` cells are blank for lots already inside an area |
| `effective_drainage_area_sqft`, `effective_drainage_ratio` | Runoff-weighted land draining onto the parcel, and that divided by the lot size |
| `zoning_allows_homes`, `existing_or_suggested_park_within_10_min_walk` | Parts of the housing test |
| `brownfield_status`, `brownfield_past_uses` | Confirmed, Likely, Possible, or Not flagged, and EPA's past use categories |
| `blight_case`, `blight_priority`, `case_number`, `blight_cases_on_parcel` | The city's blight record |
| `site_preparation`, `before_growing` | Notes for bioretention and agriculture lots |
| `why`, `brownfield_reason` | The full sentences from the popup |

### Runoff (`runoff.py`)

A parking lot sheds more rain than a lawn, so each cell is weighted by a runoff coefficient (C), the share of rain that runs off: 10 acres at 0.4 count as 4 effective acres. This is the area weighting used in the Rational Method.

**Source.** The coefficients are the midpoints of the ranges in the [Mississippi DOT Roadway Design Drainage Manual](https://mdot.ms.gov/documents/Roadway%20Design/Standards/Manuals/MDOT%20Roadway%20Design%20Drainage%20Manual%20-%20NOVEMBER%202025.pdf) (November 2025, Figure 1.7-A). Table 4.1 of the Federal Highway Administration's [Urban Drainage Design Manual](https://transportation.ky.gov/Highway-Design/Drainage%20Manual/HEC-22(2024-02).pdf) (HEC-22, 4th edition, 2024) gives the same ranges for every type used here. The manuals leave the choice within each range to the engineer.

| City land use (2019) | Type in the manuals | Range | C used |
| --- | --- | --- | --- |
| Low Density Residential | Single-family | 0.30–0.50 | 0.40 |
| Medium Density Residential, Manufactured Home Residential | Multi-units, detached | 0.40–0.60 | 0.50 |
| High Density Residential | Apartments | 0.50–0.70 | 0.60 |
| Residential Estate, Suburban Rural | Suburban | 0.25–0.40 | 0.325 |
| Low Intensity and General Commercial, Mixed Use, Adult Entertainment | Neighborhood business | 0.50–0.70 | 0.60 |
| High Intensity and Downtown Commercial | Downtown business | 0.70–0.95 | 0.825 |
| Light Industrial | Light industrial | 0.50–0.80 | 0.65 |
| Heavy Industrial | Heavy industrial | 0.60–0.90 | 0.75 |
| Parks/Open Space | Parks, cemeteries | 0.10–0.25 | 0.175 |
| Agricultural/Vacant | Unimproved | 0.10–0.30 | 0.20 |
| Public/Semi-Public | None; project's estimate | | 0.40 |
| Water Bodies | None; all rain on water runs off | | 1.00 |

**Streets** take the value of the nearest parcel. The manuals' land use values are taken to describe whole areas, streets and roofs included, so giving streets a pavement value too would count them twice. Land more than 50 m from any parcel, mostly outside the city's parcel map, counts as unimproved.

**Why 2 times?** A drainage area of 5 times the lot, the first version of this test, is 2 effective times in a single-family neighborhood (5 × 0.40). No manual sets this number.

### Schools, houses of worship, parks, and community gardens (`places.py`)

Each place type is downloaded once from OpenStreetMap with an Overpass query and cached in `data/osm_schools.csv`, `data/osm_worship.csv`, `data/osm_parks.csv`, and `data/osm_gardens.csv` (name, latitude, longitude, OpenStreetMap id). Ways and relations, such as park outlines, are reduced to their center points. The cache keeps every place, but the map shows only named ones. The public Overpass servers are often busy, so the code tries three in turn. To refresh a type, delete its CSV and rerun `map.py`.

| Type              | OpenStreetMap tags                                                  | In the study area (Nov 2026) |
| ----------------- | ------------------------------------------------------------------- | ---------------------------- |
| Schools           | `amenity=school`                                                    | 153 (128 named)              |
| Houses of worship | `amenity=place_of_worship`                                          | 322 (305 named, Dec 2026)    |
| Parks             | `leisure=park`                                                      | 52 (48 named)                |
| Community gardens | `leisure=garden` + `garden:type=community`, or `landuse=allotments` | 0                            |

OpenStreetMap has no community gardens mapped in Jackson. The only near match is "Grenada Street Folk Garden", tagged as a garden without a type. Adding the city's gardens to OpenStreetMap, for example from a Jackson Food Initiative list, would make them appear here after a refresh. The 153 schools may include closed or relocated schools; the federal NCES list has 80 public and 23 private schools in the same area, if an authoritative cross-check is needed.

Schools and houses of worship make up the Community Anchors section of the legend, as schools and churches do on the city's Blight Action Dashboard. Houses of worship of every religion are included; nearly all are churches, along with Beth Israel and the Bahai Center. They come from OpenStreetMap rather than the dashboard, whose list includes mailing addresses (PO boxes) and denomination offices.

### Map layers (`map.py`)

Points are drawn as dots on a single canvas, with popups built on click, so the map stays responsive with thousands of points.

**Colors.** Hue shows the theme: blue for water, green for parks, orange for housing, pink and purple for agriculture, yellow, orange, and red rings for possible, likely, and confirmed brownfields, and gray for lots with no recommendation. Solid markers are recommendations; white pins with a colored outline are places that exist today; rings flag a lot without hiding its suggested use. Dots differ only by color, so they use just six colors (blue, dark indigo, orange, green, pink, purple) plus gray, and a smaller navy dot for drainage reports. Every other layer differs by shape: pin, ring, shading, or line.

The colors were tuned together in December 2026 for color-blind readers. Distances between every pair were measured (OKLab ΔE × 100, where under 8 is risky) in full color and under simulated red-, green-, and blue-weak vision (protanopia, deuteranopia, tritanopia). The closest pair of dots is 10.5 apart, up from 7.3 before; pins 9.0; rings 17.7, up from 12.9. The rings also darken from possible to confirmed, so their order shows without color. Changing one color can bring a pair too close, so recheck the set. The colors are constants at the top of `map.py`.

**Legend.** One panel on the left (`legend.py`) both explains each marker and turns layers on and off, styled after the city's [Blight Action Dashboard](https://jacksonms.gov/government/city-departments/planning-and-development/blightaction/). Each category has a checkbox for everything in it, which shows a dash when only some of it is on, and each layer has its own. What it lists is set in `legend_categories` in `map.py`; the map won't build if a layer is missing from it. Whatever order layers are turned on in, shaded areas stay lowest, then brownfield rings, then flow paths, then dots. On phones the panel starts closed behind a Legend button.

**Popups.** Clicking a marker opens a popup in the dashboard's style: the address or name as a bold title, then gray labels in regular type with bold values. The sizes, colors, and fonts of the popups and the panel were measured from the live dashboard in December 2026 and are in `legend.CSS`.

| Layer                         | Look                                                                                         |
| ----------------------------- | -------------------------------------------------------------------------------------------- |
| FEMA Flood Zone               | Pale blue shading with a dashed edge for the 100-year floodplain (zones AE and A), merged by zone and simplified to within 5 m; hover shows the zone and what it means |
| Drainage Report Cluster         | Blue shading 100 m around clustered addresses; tooltip shows the number of complaints        |
| Blighted Lot Cluster (off by default) | Gray shading 100 m around clustered lots; tooltip shows the number of lots           |
| Undesignated Blighted Lot     | Gray dots: blighted lots with no reuse recommendation (not bioretention, a park, housing, a pocket park, or agriculture); popup starts with the address, "Suggested use: None yet", and why, then effective drainage area, parcel, zoning, lot size, blight case, building on record, and brownfield screening |
| Drainage Report (off by default) | Small navy dots; popup shows address and complaint count                                  |
| Rain Garden or Bioswale Suggested | Blue dots for bioretention lots under 2 acres outside FEMA flood zones; popup starts with "Suggested use: Rain garden or bioswale" and why, including flow distance and elevation drop for uphill lots, then the same lot details and **Site preparation**, which says whether a liner is needed |
| Retention or Detention Pond Suggested | Navy pins with a wave icon for bioretention lots of 2 acres or more outside FEMA flood zones; same popup |
| Floodplain Restoration Suggested | Dark indigo dots for lots inside a FEMA flood zone; same popup, but Site preparation is about cleanup, since restored floodplain can't be lined |
| Flow Path                    | Dark blue lines from each uphill bioretention lot to where its water enters a flood risk area  |
| Existing School (off by default) | White pins with a gray outline and graduation cap icon for the 128 named schools; popup shows the name |
| Existing House of Worship (off by default) | White pins with a gray outline and building icon for the 305 named houses of worship; popup shows the name |
| Existing Park (off by default)        | White pins with a green outline and tree icon at the center of the 48 named parks; popup shows the name |
| Existing Community Garden             | White pins with an aqua outline and seedling icon; skipped while OpenStreetMap has none in Jackson       |

## Results

**Clusters:**
- **Drainage reports:** 218 clusters cover 1,137 addresses (74% of complaints) and about 22 km². A typical cluster is about 390 m across, and the largest has 31 addresses.
- **Blighted lots:** 142 clusters cover 2,869 lots (89%) and about 39 km². Blighted lots are much denser than complaints, so the same rule groups almost all of them. In west Jackson the clusters chain into long bands, and the largest holds 516 lots. A typical cluster is about 500 m across.

**Flow tracing:**
- 975 blighted lots sit inside a flood risk area, and 1,516 drain into one within 500 m. Together, these 2,491 lots (78% of blighted lots) are the bioretention candidates.
- **1,063 of them (33% of blighted lots) are suggested for bioretention**: all 466 inside a FEMA flood zone, and 597 others with an effective drainage area at least 2 times the lot. 250 of the 466 are under 2 times and are kept only by the exemption.
- **By type:** 574 rain gardens or bioswales, 463 floodplain restoration sites, and 13 ponds. 13 more are park sites with bioretention: 9 with a rain garden or bioswale, 3 with floodplain restoration, and 1 with a pond. Their popups name the type.
- The other 1,428 get another use: 1,091 drain into a flood risk area, and 337 are inside a drainage report cluster (see [park_housing_plan.md](park_housing_plan.md)).
- Outside FEMA zones, the median candidate's effective drainage area is 1.0 times its own area. 183 are between 1.6 and 2.4 times, so small errors in the data could move them across the line.
- Weighting by runoff changed few lots, because most drainage areas average a coefficient of about 0.40. Against the plain 5 times test, which marked 1,084 lots, 12 were added and 33 dropped.
- **How much the coefficients matter:** using the low end of every range would leave 497 lots outside FEMA zones, and the high end 709, instead of 597. Setting Public/Semi-Public to 0.25 or 0.60, or counting General Commercial as downtown business, changes 4 lots at most.
- By area: 658 lots are inside a drainage report cluster and 466 inside a FEMA flood zone (149 are in both). 613 drain first into a drainage report cluster and 918 into a FEMA flood zone (15 enter both at once).
- Adding FEMA zones added 903 lots, all draining into a FEMA zone, and removed none. Before, 1,588 lots (49%) were marked from drainage report clusters alone.
- The uphill lots' median path is 163 m with a 3.8 m drop.
- 719 lots reach neither kind of area: their trace runs 500 m, or stops early at a sink or unresolved flat.
- Before 211 misplaced lots were moved onto their parcels (see below), the 925 uphill lots split across central-west (315), south (312), north (278), and central-east Jackson (20).

Complaints are concentrated in north and northeast Jackson, while blight is concentrated in west and south Jackson. The north-heavy complaint pattern may partly reflect who calls 311.

## Reality check

**Elevation grid:** 63.8–149.3 m, with no missing cells. Elevation changes across tile edges are no larger than anywhere else, so there are no seams. Two spot checks (224 Alabama Ave, 96.9 m; a Woodrow Wilson Ave lot, 105.6 m) match the USGS point service exactly.

**Flow follows real creeks:** Flow lines with more than 25 ha draining through them line up with mapped Town, Lynch, Eubanks, Hanging Moss, Purple, Big, and Trahon Creeks on the USGS topo map.

**Fake ponds:** Filling raised 5.6% of the area by more than 1 m. The biggest fills are:
- the Pearl River floodplain behind levees and highway embankments, mostly in Rankin County
- Lake Hico, which is a real lake
- the square ponds near Richland Creek, which look like real treatment ponds

When last checked, before 211 lots were moved, only 18 of the 925 uphill lots' paths crossed a filled patch over 1 ha, so filling barely affects the positive results. Its likelier effect is missed matches, where a pond reroutes a trace away from a cluster. Swapping in WhiteboxTools' least-cost breaching for the filling step would address this if it matters.

**Cluster masks:** All 1,137 clustered complaint addresses fall inside the drainage report shading, and none of the 457 unclustered addresses do.

**Drainage areas:** A second method, walking uphill cell by cell from each of the 3,163 parcels, gave the same plain and effective areas. Three plain areas differed by less than 0.1%, where water leaves a lot and comes back after more than 500 m.

**Hand-checked lots:** Five paths were drawn over the USGS topo map. Each runs down a street or along a mapped creek into its cluster, and each ends lower than it starts. This check was done against the first version's flood clusters (see below). The flow directions are unchanged since then. Under the current clusters, 3706 Skyline Dr and 1345 Winnrose St drain into a cluster. 4624 Hanging Moss Rd and 840 Myrtlewood Dr now sit inside a cluster, and 3938 Oakhill Dr is not flagged.

## Changes from the first version

- **Clusters:** Both overlays first counted points within 250 m on a 50 m grid. Drainage report clusters needed 8+ complaints and blighted lot clusters needed 15+ lots. That method missed tight groups: 87 groups of 3+ complaints within 100 m of each other got no shading. Its outlines were also coarse blobs reaching up to 250 m past the points. Both overlays now use DBSCAN. It started with 100 m linking and a 50 m outline (478 uphill lots), then a 100 m outline (544), then 150 m linking (773), then 200 m linking (925). Under the first version, 299 lots were uphill.
- **Lot locations:** 211 lots were plotted more than 50 m from the parcel their ID names, mostly because street number 0 geocodes to the middle of the street. They are now moved onto their parcels (`parcels.py`). This changed the Bioretention Suggested mark on 51 lots.
- **Map points:** Points were originally folium pin markers. With 5,000+ pins the 7.8 MB page lagged, so they are now canvas dots (1.4 MB for that version of the map).
- **Study area grid:** It used to round to the 50 m cluster grid. It now rounds to whole 5 m cells, which shifted the edges by up to 40 m. Every lot's result was unchanged.

## Known limitations

- **Surface flow only.** The elevation data doesn't know about storm sewers. Traces show where water goes once pipes are full, which is the flooding case, but deliverables should say "surface flow".
- **One point per lot.** Each lot is traced from its geocoded point, not its whole parcel.
- **Complaints aren't floods.** 311 reports reflect who calls the city as well as where water collects. FEMA zones are now a second flood source that balances this.
- **FEMA zones are large.** They follow whole creek floodplains, so many more lots drain into one than into a complaint cluster.
- **Drainage areas ignore curbs and storm drains**, which can send street runoff to a lot or carry it away. Runoff coefficients come from 2019 land use, not measured pavement, so later demolition or paving isn't counted, and neither are soil and slope.

## Later

- Add the per-lot slope lookup and basin (≤15% grade) vs. bioswale (>15%) classification to `lot_flow.csv`.
- Add seasonal high water table depth from the USDA soil survey (SSURGO) for the two-foot separation rule.

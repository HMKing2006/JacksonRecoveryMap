# Plan: Flood Report Clusters, Blighted Lot Clusters, and Downhill Flow Tracing

> **Status: built.** On branch `flood-flow-tracing`. Run `python map.py` to rebuild the map and `data/lot_flow.csv`. See *Results and reality check* at the end. Where the build differed from this plan, the plan text below has been updated.

Supports **Priority 1: Green Floodwater Infrastructure** in *Land Reuse Principles – Draft 1*:

> Find high flood risk areas (FEMA flood zones and clusters of drainage 311 reports). Shortly uphill of high flood risk areas, place retention basins …

## Goal

Add three things to the Jackson map:

1. **Flood report clusters**: a shaded overlay showing where drainage 311 complaints are concentrated.
2. **Blighted lot clusters**: a shaded overlay showing where blighted lots are concentrated.
3. **Downhill flow tracing**: for every blighted lot, follow the path surface water would take downhill for up to **500 m**. If that path enters a flood report cluster, the lot is a candidate for a retention basin, bioswale, or rain garden.

FEMA flood zones are left out for now. Flood risk areas are defined only by complaint clusters to start.

## Decisions already made

| Decision                           | Choice                                                                |
| ---------------------------------- | --------------------------------------------------------------------- |
| Elevation source                   | USGS 3DEP elevation service, resampled to **5 m** cells         |
| Flow library                       | **pysheds**                                                     |
| Question asked per lot             | **Downhill trace** from the lot (not upstream catchments)       |
| How far counts as "shortly uphill" | **500 m** of flow path                                          |
| What counts as a flood risk area   | **Clusters of drainage 311 complaints** only (FEMA added later) |

## What the data looks like

- **Drainage complaints** (`data/JacksonDrainage.csv`): 1,829 addresses and 2,179 complaints. `Total_Complaints` ranges from 1 to 6 per address, and `Risk_Level` appears to be derived from it (1,560 LOW, 252 MODERATE, 17 HIGH). 1,599 addresses geocode. A few land far outside Jackson (one at latitude 31.25), so points outside the study area must be dropped.
- **Blighted lots** (`data/jackson-blight-all-wards-all.csv`): 3,210 lots, all with coordinates. This file was labeled "Vacant Lot" on the original map. It is a *blight* list: it includes Board-up (400), Vehicle (639), and Structure Fire (94) cases, not only empty lots.
- **Study area**: the blight lots span about −90.331 to −90.106 longitude and 32.196 to 32.399 latitude. With a ~1 km buffer, so traces near the edge don't run off the map, the area is about **23 km × 25 km**, or roughly 4,600 × 5,000 cells at 5 m.

## Approach

### 1. Shared settings (`settings.py`)

Put every tunable number in one small file so it can be adjusted without reading the code:

```python
STUDY_AREA_LATLON = (-90.34, 32.185, -90.095, 32.41)  # west, south, east, north
PROJECTED_CRS = 'EPSG:26915'          # UTM zone 15N, units are meters
DEM_CELL_M = 5                        # elevation grid resolution
CLUSTER_CELL_M = 50                   # clustering grid resolution (multiple of DEM_CELL_M)
CLUSTER_RADIUS_M = 250                # "nearby" distance for blighted lot clusters
BLIGHT_CLUSTER_MIN_LOTS = 15          # blighted lots within radius to count as a cluster
FLOOD_CLUSTER_DISTANCE_M = 100        # DBSCAN neighbor distance for flood report clusters
FLOOD_CLUSTER_MIN_COMPLAINTS = 3      # complaints within that distance (own included)
FLOOD_CLUSTER_OUTLINE_M = 50          # shading drawn around each clustered address
MAX_FLOW_DISTANCE_M = 500             # how far downhill to trace from each lot
```

**Blighted lot threshold:** 15 lots within 250 m, roughly the densest 5% of the areas with any blighted lots. 31% of blighted lots fall inside these clusters, covering about 8 km².

**Flood report clusters (revised):** The first version used the same area count as blighted lots, with 8+ complaints within 250 m. It missed tight groups: 87 groups of 3+ complaints within 100 m of each other got no shading. Its outlines were also coarse blobs extending up to 250 m past the reports. Flood report clusters now use DBSCAN, described in step 3, which puts 546 addresses (41% of complaints) into 187 clusters covering about 2.8 km². A single address with 3+ complaints can form a cluster by itself; this is intended.

The study area is converted to UTM meters once, rounded outward to whole 50 m. All grids then share one origin, so a 50 m cluster cell lines up exactly with a 10 × 10 block of 5 m elevation cells.

Absolute counts were chosen over percentiles because they are easy to explain to city staff: "3 or more complaints within 100 m of each other".

### 2. Load points once (small refactor of `map.py`)

`map.py` currently loads points and draws markers in the same function. Split it so loading is reusable:

- `load_points(source)`: returns a list of `(latitude, longitude, row)` for one CSV source, using the existing geocode cache. `row` is the original CSV row, so `Total_Complaints` is available as a weight.
- `add_markers(...)`: unchanged.

Drop points outside `STUDY_AREA_LATLON` during loading, which also removes the mis-geocoded addresses.

### 3. Clusters (`clusters.py`)

**Flood report clusters: DBSCAN neighbor chains** (`point_clusters`, `outline_clusters`, `outlines_to_mask`, `outlines_to_geojson`)

1. **Find cores.** An address is a core when the complaints within 100 m, its own included, add up to 3 or more. This uses scikit-learn's `DBSCAN` with `Total_Complaints` as the sample weight.
2. **Chain.** Cores within 100 m of each other join one cluster, and any address within 100 m of a core joins it too.
3. **Outline.** Buffer each clustered address by 50 m and merge the circles with shapely. The tooltip shows the cluster's total complaints and number of addresses.
4. **Mask for flow tracing.** Rasterize the outlines onto the 5 m elevation grid.

**Blighted lot clusters: area count** (`density_grid`, `cluster_mask`, `mask_to_geojson`)

1. **Project** points from lat/long to UTM meters with `pyproj`.
2. **Count** points per 50 m cell. Complaints are weighted by `Total_Complaints`; blighted lots count as 1.
3. **Smooth** by summing counts within `CLUSTER_RADIUS_M` of each cell, using `scipy.ndimage.convolve` with a disk-shaped kernel. Each cell now holds "number of complaints within 250 m".
4. **Threshold**: cells at or above the minimum count are cluster cells (a True/False mask).
5. **Outline** the mask as polygons with `rasterio.features.shapes`, convert the polygon coordinates back to lat/long, and return GeoJSON.

Functions:

```python
def density_grid(points_xy, weights) -> numpy.ndarray
def cluster_mask(density, min_count) -> numpy.ndarray   # bool
def mask_to_geojson(mask) -> dict
```

The flood report cluster mask on the 5 m grid is the target for flow tracing.

### 4. Elevation download (`elevation.py`)

The full-city 5 m grid times out as one request: the USGS server gave a 504 after 90 s. A quarter of the city took 54 s, which is too close to the limit. So:

- Request the study area as a **4 × 4 grid of tiles** (about 1,150 × 1,250 cells each) from `3DEPElevation/ImageServer/exportImage`, in UTM (`bboxSR` and `imageSR` = 26915), `format=tiff`, `pixelType=F32`.
- **Cache each tile** in `data/dem_tiles/` so an interrupted download resumes where it stopped.
- Because tiles are requested on exact 5 m boundaries, they line up perfectly. Stitch them with `numpy.block` and write one GeoTIFF, `data/jackson_dem_5m.tif`, using `rasterio` with a transform built from the known study area. Don't rely on whatever georeferencing the server embeds.

```python
def download_dem() -> Path   # returns data/jackson_dem_5m.tif, downloading only if missing
```

### 5. Flow directions (`flow.py`)

Standard pysheds conditioning, one named step per line:

```python
grid = Grid.from_raster(dem_path)
dem = grid.read_raster(dem_path)
filled = grid.resolve_flats(grid.fill_depressions(grid.fill_pits(dem)))
flow_direction = grid.flowdir(filled)
```

### 6. Downhill trace (`flow.py`)

Trace by **distance**, not number of steps, because a diagonal step is 5√2 ≈ 7.1 m and a straight step is 5 m:

```python
# pysheds' default direction codes -> (row step, column step)
STEPS = {64: (-1, 0), 128: (-1, 1), 1: (0, 1), 2: (1, 1),
         4: (1, 0), 8: (1, -1), 16: (0, -1), 32: (-1, -1)}

def trace_downhill(flow_direction, row, col, max_distance_m):
    """Yield (row, col, distance_m) for each cell water passes through after leaving (row, col)."""
```

For each blighted lot:

1. Project the lot to UTM and find its 5 m cell.
2. If the lot is **already inside** a flood cluster, record that and don't trace. It is not "uphill" of the flood area, but it may matter for the constructed-wetlands question.
3. Otherwise, trace downhill until the path enters a flood cluster cell, leaves the map, reaches a sink, or passes 500 m.

Results go to `data/lot_flow.csv`, one row per lot, rewritten on every run. The slow part, flow directions (~30 s), is cached in `data/jackson_flow_direction_5m.tif` instead, because it depends only on the elevation data. Tracing all lots takes about a second, so changing a cluster threshold never leaves stale results.

| Column                                               | Meaning                                                                                      |
| ---------------------------------------------------- | -------------------------------------------------------------------------------------------- |
| `parcel`, `address`, `latitude`, `longitude` | Lot identity, copied from the blight file                                                    |
| `inside_flood_cluster`                             | True if the lot itself sits in a flood cluster                                               |
| `drains_to_flood_cluster`                          | True if the downhill path reaches a flood cluster within 500 m                               |
| `flow_distance_m`                                  | Path length to the first flood cluster cell (blank if none)                                  |
| `elevation_drop_m`                                 | Lot elevation minus elevation where the path enters the cluster (from the raw, unfilled DEM) |

### 7. Map layers (`map.py`)

Each layer is a separate entry in the layer control so they can be toggled:

| Layer                         | Look                                                                                        |
| ----------------------------- | ------------------------------------------------------------------------------------------- |
| Flood report clusters         | Blue outlines 50 m around clustered addresses; tooltip shows complaints and addresses       |
| Blighted lot clusters         | Orange shaded polygons; tooltip shows the peak lot count                                    |
| Lots uphill of flood clusters | Green markers for `drains_to_flood_cluster` lots; popup shows distance and elevation drop |
| Flow paths (off by default)   | Thin blue polylines from each green lot to where it enters the cluster                      |
| Existing markers              | Unchanged                                                                                   |

## Build order

Each phase ends with something visible on the map, so problems are caught early.

1. **Dependencies.** Add `requirements.txt` (`folium`, `requests`, `numpy`, `pysheds`); pysheds brings `rasterio`, `pyproj`, `scipy`, and `numba`. Install it into `.venv` and confirm `import pysheds.grid` works on Python 3.9.
2. **Settings + point loading refactor.** The map should look identical afterward.
3. **Clusters and both shaded overlays.** No elevation data is needed yet. Tune the two thresholds by eye.
4. **Elevation download.** Check that the stitched DEM has no seams or gaps, and spot-check one elevation against the USGS point service. 224 Alabama Ave should read about 96.9 m.
5. **Flow directions and trace.** Then run the checks below.
6. **Lot layers on the map.**

## Checks

- **Flow follows reality.** Draw flow accumulation as a temporary overlay. High-accumulation lines should follow Town Creek, Lynch Creek, Eubanks Creek, the Pearl River, and major streets.
- **Fake ponds.** Map `filled − dem`. Large areas filled by more than ~1 m usually mean a road embankment over a culvert is acting as a dam. If they're common near lots, replace the `fill_depressions` line with WhiteboxTools' `breach_depressions_least_cost`. Nothing else changes.
- **Hand check five lots.** Turn on the Flow paths layer for five lots and confirm by eye, with a terrain or satellite basemap, that each path goes downhill toward the cluster.

## Known limitations

- **Surface flow only.** The DEM doesn't know about storm sewers. Traces show where water goes once pipes are full, which is the flooding case, but deliverables should say "surface flow".
- **One point per lot.** Each lot is traced from its geocoded point, not its whole parcel.
- **Complaints aren't floods.** 311 reports reflect who calls the city as well as where water collects. Add FEMA zones as a second flood source to balance this.

## Resolved questions

1. **Which lots count?** All 3,210 lots in the blight spreadsheet. Their markers are labeled "Blighted Lot", not "Vacant Lot", because the list includes board-ups, vehicles, and fire cases.
2. **Which complaint types count?** All of them.
3. **Thresholds.** 15 blighted lots within 250 m; flood report clusters use 3+ complaints within 100 m (see step 1).

## Results and reality check

**Results (DBSCAN flood report clusters):** 100 blighted lots sit inside a flood report cluster, and **478 drain into one within 500 m**. Those 478 are the green markers on the map. Their median path is 222 m with a 4.3 m drop. 2,494 lots reach 500 m without meeting a cluster, and 138 traces stop early at a sink or unresolved flat. Under the first area-count clusters, 299 lots were green; 112 lots are green under both methods. The green lots split across central-west (168), south (148), north (146), and central-east Jackson (16).

The figures below on where clusters fall, fake ponds, and the hand-checked lots come from the first version with area-count flood clusters. The elevation and flow checks don't depend on the clusters.

**Where clusters fall:** Blighted lot clusters are in west and south Jackson. Flood report clusters are spread across north and northeast Jackson, with a large one around UMMC and Belhaven along Eubanks and Town Creek. The green lots split mainly between north Jackson (119, above Northside Dr / Hawkins Field) and south Jackson (111, below I-20), with 61 in central-west Jackson and 8 in central-east Jackson. North Jackson has fewer blighted lots, but 13% of them drain into a flood report cluster, compared with 5% in central-west Jackson. The north-heavy pattern of complaints may partly reflect who calls 311.

**Elevation grid:** 5,120 × 4,750 cells, 63.8–149.3 m, with no missing cells. Elevation changes across tile edges are no larger than anywhere else, so there are no seams. Two spot checks (224 Alabama Ave, 96.9 m; a Woodrow Wilson Ave lot, 105.6 m) match the USGS point service exactly.

**Flow follows real creeks:** High-accumulation flow lines (>25 ha draining through) line up with mapped Town, Lynch, Eubanks, Hanging Moss, Purple, Big, and Trahon Creeks on the USGS topo map.

**Fake ponds:** Filling raised 5.6% of the area by more than 1 m. The biggest fills are the Pearl River floodplain behind levees and highway embankments (mostly in Rankin County), Lake Hico (a real lake), and the square ponds near Richland Creek (they look like real treatment ponds). 271 lot traces (8%) pass through a filled patch over 1 ha. Only 8 of the 299 flagged lots do (16 of 478 with DBSCAN clusters), so filling barely affects the positive results. Its likelier effect is missed matches, where a pond reroutes a trace away from a cluster. Swapping in WhiteboxTools' least-cost breaching would address this if it matters.

**Hand-checked lots:** Five flagged lots at different distances, drawn over the USGS topo map:

| Lot | Path | Check |
| --- | --- | --- |
| 4624 Hanging Moss Rd | 35 m | Drops into the cluster around the creek beside it |
| 3706 Skyline Dr | 104 m | Runs down the street into the cluster to the south |
| 3938 Oakhill Dr | 223 m | Runs north into a mapped creek, then into the cluster |
| 840 Myrtlewood Dr | 314 m | Follows a mapped intermittent stream east to the cluster edge |
| 1345 Winnrose St | 498 m | Follows Purple Creek downstream to a small cluster cell |

All five end lower than they start. Individual steps sometimes rise slightly in the raw elevation data where a path crosses a road embankment that conditioning filled over.

## Later

- Add FEMA flood zones (National Flood Hazard Layer) to the flood target mask.
- Add the per-lot slope lookup and basin (≤15% grade) vs. bioswale (>15%) classification to `lot_flow.csv`.
- Seasonal high water table depth from the USDA soil survey (SSURGO) for the two-foot separation rule.

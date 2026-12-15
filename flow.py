"""Trace where surface water flows downhill from each lot.

Uses the D8 method: water leaves each 5 m cell toward whichever of its eight
neighbors is steepest downhill. The same directions, followed back uphill, give the
land that drains into each lot. Storm sewers are not modeled, so the paths show
where water runs over the ground once pipes are full.
"""
import csv
import math
from pathlib import Path

import numpy as np
import rasterio
import rasterio.features
from pysheds.grid import Grid

import study_area
from elevation import download_dem
from settings import DEM_CELL_M, MAX_FLOW_DISTANCE_M, PROJECTED_CRS

DATA_DIR = Path(__file__).resolve().parent / 'data'
FLOW_DIRECTION_PATH = DATA_DIR / f'jackson_flow_direction_{DEM_CELL_M}m.tif'
LOT_FLOW_PATH = DATA_DIR / 'lot_flow.csv'

# pysheds' default direction codes -> (row step, column step). Row 0 is north.
STEPS = {64: (-1, 0), 128: (-1, 1), 1: (0, 1), 2: (1, 1),
         4: (1, 0), 8: (1, -1), 16: (0, -1), 32: (-1, -1)}


def compute_flow_directions():
    """Return the direction water leaves every cell, computing and saving it if needed."""
    if FLOW_DIRECTION_PATH.exists():
        with rasterio.open(FLOW_DIRECTION_PATH) as saved:
            return saved.read(1)

    dem_path = str(download_dem())
    grid = Grid.from_raster(dem_path)
    dem = grid.read_raster(dem_path)
    # Remove single-cell pits, fill larger low spots, then tilt flat areas so water can cross them.
    conditioned = grid.resolve_flats(grid.fill_depressions(grid.fill_pits(dem)))
    flow_direction = np.asarray(grid.flowdir(conditioned), dtype='int16')

    rows, columns = flow_direction.shape
    with rasterio.open(FLOW_DIRECTION_PATH, 'w', driver='GTiff', height=rows, width=columns,
                       count=1, dtype='int16', crs=PROJECTED_CRS,
                       transform=study_area.GRID_TRANSFORM) as saved:
        saved.write(flow_direction, 1)
    return flow_direction


def read_elevations():
    """Return the raw elevation grid in meters."""
    with rasterio.open(download_dem()) as dem:
        return dem.read(1)


def trace_downhill(flow_direction, row, column, max_distance_m):
    """Yield (row, column, distance_m) for each cell water passes through after leaving (row, column).

    Stops at a sink, at the edge of the grid, or once the path is longer than max_distance_m.
    """
    rows, columns = flow_direction.shape
    distance_m = 0.0
    while True:
        step = STEPS.get(int(flow_direction[row, column]))
        if step is None:
            return
        distance_m += math.hypot(*step) * DEM_CELL_M  # diagonal steps are longer
        row, column = row + step[0], column + step[1]
        if distance_m > max_distance_m or not (0 <= row < rows and 0 <= column < columns):
            return
        yield row, column, distance_m


def trace_lot(latitude, longitude, flow_direction, elevations, flood_areas):
    """Describe where water from one lot goes relative to the flood risk areas.

    flood_areas: {name: True/False grid the same shape as the elevation grid}, such as
    {'drainage report cluster': ..., 'FEMA flood zone': ...}. The result lists the areas the
    lot is inside, or else the areas its downhill path first enters.
    """
    def areas_at(cell_row, cell_column):
        return [name for name, mask in flood_areas.items() if mask[cell_row, cell_column]]

    row, column = study_area.latlon_to_cell(latitude, longitude)
    result = {'inside': areas_at(row, column), 'drains_into': [], 'flow_distance_m': None,
              'elevation_drop_m': None, 'path': [(row, column)]}
    if result['inside']:
        return result

    for path_row, path_column, distance_m in trace_downhill(
            flow_direction, row, column, MAX_FLOW_DISTANCE_M):
        result['path'].append((path_row, path_column))
        reached = areas_at(path_row, path_column)
        if reached:
            result['drains_into'] = reached
            result['flow_distance_m'] = round(distance_m)
            result['elevation_drop_m'] = round(
                float(elevations[row, column] - elevations[path_row, path_column]), 1)
            break
    return result


def trace_lots(lots, flood_areas):
    """Trace every lot and return one result per lot, in the same order.

    lots: list of (latitude, longitude, row) from points.load_points.
    flood_areas: see trace_lot.
    """
    flow_direction = compute_flow_directions()
    elevations = read_elevations()
    return [trace_lot(latitude, longitude, flow_direction, elevations, flood_areas)
            for latitude, longitude, _ in lots]


def drainage_areas(shapes, coefficients):
    """Measure the land whose surface water flows onto each parcel, the parcel included.

    Returns {parcel ID: (area, effective area)} in square meters. The effective area weights land
    by the share of rain that runs off it, so 10 acres at 0.4 count as 4.
    shapes: {parcel ID: shape} from parcels.merged_shapes.
    coefficients: every cell's runoff coefficient, from runoff.coefficient_grid.
    """
    flow_direction = compute_flow_directions()
    grid = Grid.from_raster(str(FLOW_DIRECTION_PATH))
    directions = grid.read_raster(str(FLOW_DIRECTION_PATH))
    weights = directions.astype('float64')
    weights[:] = coefficients
    # How many cells drain through each cell, its own included, plain and weighted by runoff.
    cells_through = np.asarray(grid.accumulation(directions))
    runoff_through = np.asarray(grid.accumulation(directions, weights=weights))
    cell_area = DEM_CELL_M ** 2

    areas = {}
    for parcel_id, shape in shapes.items():
        cells = cells_inside(shape)
        # All the water that reaches the parcel leaves through its edge (or ends in a sink), so add
        # up the cells where it leaves for good. Water that comes back is counted on its last exit.
        exits = [cell for cell in cells if not any(
            (row, column) in cells
            for row, column, _ in trace_downhill(flow_direction, *cell, MAX_FLOW_DISTANCE_M))]
        # Swap the parcel's whole cells for its exact area.
        upstream_cells = sum(cells_through[cell] for cell in exits) - len(cells)
        own_runoff = sum(coefficients[cell] for cell in cells)
        upstream_runoff = sum(runoff_through[cell] for cell in exits) - own_runoff
        areas[parcel_id] = (upstream_cells * cell_area + shape.area,
                            upstream_runoff * cell_area + own_runoff / len(cells) * shape.area)
    return areas


def cells_inside(shape):
    """Return the set of (row, column) cells whose centers are in a shape, or that touch it if none are."""
    west, south, east, north = shape.bounds
    first_row = int((study_area.TOP - north) // DEM_CELL_M)
    first_column = int((west - study_area.LEFT) // DEM_CELL_M)
    size = (int((study_area.TOP - south) // DEM_CELL_M) - first_row + 1,
            int((east - study_area.LEFT) // DEM_CELL_M) - first_column + 1)
    transform = study_area.GRID_TRANSFORM * rasterio.Affine.translation(first_column, first_row)
    for all_touched in (False, True):
        mask = rasterio.features.rasterize([shape], size, transform=transform, all_touched=all_touched)
        if mask.any():
            break
    return {(int(row) + first_row, int(column) + first_column) for row, column in np.argwhere(mask)}


def path_to_latlon(path):
    """Convert a list of (row, column) cells to [latitude, longitude] pairs at cell centers."""
    xs = [study_area.LEFT + (column + 0.5) * DEM_CELL_M for _, column in path]
    ys = [study_area.TOP - (row + 0.5) * DEM_CELL_M for row, _ in path]
    longitudes, latitudes = study_area.TO_LATLON.transform(xs, ys)
    return [[latitude, longitude] for latitude, longitude in zip(latitudes, longitudes)]


def write_lot_flow_csv(lots, results):
    """Save one row per lot with its flow tracing result and drainage area."""
    columns = ['parcel', 'address', 'latitude', 'longitude', 'inside', 'drains_into',
               'flow_distance_m', 'elevation_drop_m', 'drainage_area_m2', 'drainage_ratio',
               'effective_drainage_area_m2', 'effective_drainage_ratio']
    with LOT_FLOW_PATH.open('w', newline='') as output:
        writer = csv.DictWriter(output, fieldnames=columns)
        writer.writeheader()
        for (latitude, longitude, row), result in zip(lots, results):
            writer.writerow({'parcel': row['Parcel'], 'address': row['Address'],
                             'latitude': latitude, 'longitude': longitude,
                             'inside': '; '.join(result['inside']),
                             'drains_into': '; '.join(result['drains_into']),
                             **{key: result[key] for key in columns[6:]}})

"""The study area as a grid of DEM_CELL_M cells in UTM meters. Row 0 is the northern edge."""
import math

import numpy as np
import shapely
from pyproj import Transformer
from rasterio.transform import from_origin

from settings import DEM_CELL_M, PROJECTED_CRS, STUDY_AREA_LATLON

TO_METERS = Transformer.from_crs('EPSG:4326', PROJECTED_CRS, always_xy=True)
TO_LATLON = Transformer.from_crs(PROJECTED_CRS, 'EPSG:4326', always_xy=True)


def _bounds_in_meters():
    """Project the lat/long study area and round it outward to whole grid cells."""
    west, south, east, north = STUDY_AREA_LATLON
    xs, ys = TO_METERS.transform([west, east, west, east], [south, south, north, north])
    step = DEM_CELL_M
    return (math.floor(min(xs) / step) * step, math.floor(min(ys) / step) * step,
            math.ceil(max(xs) / step) * step, math.ceil(max(ys) / step) * step)


LEFT, BOTTOM, RIGHT, TOP = _bounds_in_meters()
GRID_SHAPE = (round((TOP - BOTTOM) / DEM_CELL_M), round((RIGHT - LEFT) / DEM_CELL_M))  # rows, columns
GRID_TRANSFORM = from_origin(LEFT, TOP, DEM_CELL_M, DEM_CELL_M)  # (column, row) -> meters, for rasterio


def contains(latitude, longitude):
    """True if a lat/long point falls inside the study area."""
    west, south, east, north = STUDY_AREA_LATLON
    return west <= longitude <= east and south <= latitude <= north


def latlon_to_meters(points):
    """Project a list of (latitude, longitude) pairs to an array of (x, y) meters."""
    latitudes, longitudes = zip(*points)
    return np.column_stack(TO_METERS.transform(longitudes, latitudes))


def shapes_to_meters(shapes):
    """Project shapely shapes from (longitude, latitude) to (x, y) meters."""
    return shapely.transform(shapes, lambda coordinates: np.column_stack(
        TO_METERS.transform(coordinates[:, 0], coordinates[:, 1])))


def latlon_to_cell(latitude, longitude):
    """Return the (row, column) of the grid cell containing a lat/long point."""
    x, y = TO_METERS.transform(longitude, latitude)
    return int((TOP - y) // DEM_CELL_M), int((x - LEFT) // DEM_CELL_M)

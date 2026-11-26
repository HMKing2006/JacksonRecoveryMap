"""The study area as a grid in meters, shared by the clustering and elevation steps.

Every grid starts at the same northwest corner, so a cell in a coarse grid lines up
exactly with a block of cells in a finer one. Row 0 is the northern edge.
"""
import math

from pyproj import Transformer
from rasterio.transform import from_origin

from settings import CLUSTER_CELL_M, PROJECTED_CRS, STUDY_AREA_LATLON

TO_METERS = Transformer.from_crs('EPSG:4326', PROJECTED_CRS, always_xy=True)
TO_LATLON = Transformer.from_crs(PROJECTED_CRS, 'EPSG:4326', always_xy=True)


def _bounds_in_meters():
    """Project the lat/long study area and round it outward to whole cluster cells."""
    west, south, east, north = STUDY_AREA_LATLON
    xs, ys = TO_METERS.transform([west, east, west, east], [south, south, north, north])
    step = CLUSTER_CELL_M
    return (math.floor(min(xs) / step) * step, math.floor(min(ys) / step) * step,
            math.ceil(max(xs) / step) * step, math.ceil(max(ys) / step) * step)


LEFT, BOTTOM, RIGHT, TOP = _bounds_in_meters()


def contains(latitude, longitude):
    """True if a lat/long point falls inside the study area."""
    west, south, east, north = STUDY_AREA_LATLON
    return west <= longitude <= east and south <= latitude <= north


def grid_shape(cell_m):
    """(rows, columns) of a grid covering the study area."""
    return round((TOP - BOTTOM) / cell_m), round((RIGHT - LEFT) / cell_m)


def grid_transform(cell_m):
    """Affine transform from (column, row) to meters, for rasterio."""
    return from_origin(LEFT, TOP, cell_m, cell_m)


def latlon_to_cell(latitude, longitude, cell_m):
    """Return the (row, column) of the grid cell containing a lat/long point."""
    x, y = TO_METERS.transform(longitude, latitude)
    return int((TOP - y) // cell_m), int((x - LEFT) // cell_m)

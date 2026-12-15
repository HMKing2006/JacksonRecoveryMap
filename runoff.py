"""How much of the rain falling on each part of the city runs off, from its land use.

Runoff coefficients (C) are the share of rainfall that becomes runoff. They are the midpoints
of the ranges in the Mississippi DOT Roadway Design Drainage Manual (November 2025, Figure
1.7-A), which match Table 4.1 of the Federal Highway Administration's Urban Drainage Design
Manual (HEC-22, 4th edition, 2024). The table covers whole areas, streets and roofs included.
"""
import numpy as np
import rasterio.features
import shapely
from scipy.ndimage import distance_transform_edt

import study_area
from settings import DEM_CELL_M

# Type of drainage area in the manuals -> (low, high) runoff coefficient.
PUBLISHED_RANGES = {
    'Business, downtown areas': (0.70, 0.95),
    'Business, neighborhood areas': (0.50, 0.70),
    'Residential, single-family areas': (0.30, 0.50),
    'Residential, multi-units, detached': (0.40, 0.60),
    'Residential, suburban': (0.25, 0.40),
    'Residential, apartment dwelling areas': (0.50, 0.70),
    'Industrial, light areas': (0.50, 0.80),
    'Industrial, heavy areas': (0.60, 0.90),
    'Parks, cemeteries': (0.10, 0.25),
    'Unimproved areas': (0.10, 0.30),
}

# The city's 2019 land use -> the closest type in the manuals. The match is our judgment.
LAND_USE_TYPES = {
    'Low Density Residential': 'Residential, single-family areas',
    'Medium Density Residential': 'Residential, multi-units, detached',
    'High Density Residential': 'Residential, apartment dwelling areas',
    'Manufactured Home Residential': 'Residential, multi-units, detached',
    'Residential Estate': 'Residential, suburban',
    'Suburban Rural': 'Residential, suburban',
    'Low Intensity Commercial': 'Business, neighborhood areas',
    'General Commercial': 'Business, neighborhood areas',
    'Adult Entertainment': 'Business, neighborhood areas',
    'Mixed Use': 'Business, neighborhood areas',
    'High Intensity Commercial': 'Business, downtown areas',
    'Downtown Commercial': 'Business, downtown areas',
    'Light Industrial': 'Industrial, light areas',
    'Heavy Industrial': 'Industrial, heavy areas',
    'Parks/Open Space': 'Parks, cemeteries',
    'Agricultural/Vacant': 'Unimproved areas',
}
COEFFICIENTS = {land_use: sum(PUBLISHED_RANGES[area_type]) / 2
                for land_use, area_type in LAND_USE_TYPES.items()}
# Not in the manuals. Schools, churches, and public buildings mix large lawns with roofs and
# parking, so they get a value between parks and neighborhood business. Rain on water all runs off.
COEFFICIENTS.update({'Public/Semi-Public': 0.4, 'Water Bodies': 1.0})

# Streets fall between parcels. Land farther than this from any parcel, mostly outside the
# city's parcel map, counts as unimproved.
STREET_GAP_M = 50
UNMAPPED_COEFFICIENT = sum(PUBLISHED_RANGES['Unimproved areas']) / 2


def coefficient_grid(parcel_layer):
    """Return the runoff coefficient of every cell in the study area.

    Streets take the coefficient of the nearest parcel, because the published values already
    include them; giving them a pavement value as well would count them twice.
    """
    shapes, properties = parcel_layer
    # Some parcels overlap. Drawing the largest first leaves the smaller, more specific one on top.
    order = np.argsort(-shapely.area(shapes))
    grid = rasterio.features.rasterize(
        ((shapes[index], COEFFICIENTS[properties[index]['exlu2019']]) for index in order),
        study_area.GRID_SHAPE, transform=study_area.GRID_TRANSFORM, fill=0, dtype='float32')
    distances, nearest = distance_transform_edt(grid == 0, sampling=DEM_CELL_M, return_indices=True)
    grid = grid[tuple(nearest)]
    grid[distances > STREET_GAP_M] = UNMAPPED_COEFFICIENT
    return grid

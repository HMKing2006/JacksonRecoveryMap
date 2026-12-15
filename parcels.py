"""What the city's parcel map says about each lot: location, zoning, and flood zone.

Zoning rules are from the City of Jackson Zoning Ordinance, as amended December 2024.
Public parks are allowed in every residential and commercial district (sections 601.01
and 701). Agriculture is allowed by right in every residential district (section 601.01) and
in the C80 Residential Estate district (706.02.1-B). Commercial and industrial
districts don't name it, but the project counts them for indoor agriculture. Special use
districts (5 acre minimum) and unzoned land are left out of every list below.
"""
from collections import defaultdict

import numpy as np
import shapely

import public_layers
import study_area
from settings import MAX_PARCEL_OFFSET_M

SQUARE_FEET_PER_SQUARE_METER = 10.7639

# Districts that allow new homes of some kind, and also parks.
HOUSING_ZONES = {
    'R-1', 'R-1A', 'R-1E', 'R-2', 'R-2A', 'R-3', 'R-4', 'R-5', 'R-6', 'R-7', 'SR',
    'C-1A', 'C-3',  # C-3 allows apartments only
    'NMU-1', 'CMU-1', 'UV', 'UTC', 'CBD', 'OCGD', 'TND',
    'C80-RE', 'C80-R1', 'C80-R4', 'C80-MU'}
PARK_ZONES = HOUSING_ZONES | {'C-1', 'C-2', 'C80-C1', 'C80-C2', 'C80-C3'}
# Only districts where the ordinance names agriculture as a permitted use.
AGRICULTURE_ZONES = {'R-1', 'R-1A', 'R-1E', 'R-2', 'R-2A', 'R-3', 'R-4', 'R-5', 'R-6', 'R-7', 'SR',
                     'C80-RE'}
# C80-MU (mixed use) is here because it allows everything the C80-C2 commercial district does.
INDOOR_AGRICULTURE_ZONES = {
    'C-1', 'C-1A', 'C-2', 'C-3', 'C80-C1', 'C80-C2', 'C80-C3', 'C80-MU',
    'I-1', 'I-2', 'TIP', 'C80-I1', 'C80-I2'}


def match_to_parcels(lots, parcels):
    """Return (lots, parcel properties per lot), moving misplaced lots onto their parcel.

    Lots are matched by parcel ID, or by location when the ID is blank or garbled. Most
    misplaced lots have street number 0, which geocodes to the middle of the street.
    lots: list of (latitude, longitude, row) from points.load_points.
    """
    shapes, properties = parcels
    pieces_by_id = defaultdict(list)  # a parcel with two zones is mapped in pieces
    for index, row in enumerate(properties):
        pieces_by_id[row['parcel_f']].append(index)
    points = shapely.points(study_area.latlon_to_meters([lot[:2] for lot in lots]))
    nearest = shapely.STRtree(shapes).nearest(points)

    placed_lots, lot_parcels, moved_count = [], [], 0
    for (latitude, longitude, row), point, nearest_index in zip(lots, points, nearest):
        pieces = pieces_by_id.get(row['Parcel'], [nearest_index])
        largest = max(pieces, key=lambda index: shapes[index].area)
        if row['Parcel'] in pieces_by_id and min(
                shapely.distance(shapes[pieces], point)) > MAX_PARCEL_OFFSET_M:
            inside = shapes[largest].representative_point()
            longitude, latitude = study_area.TO_LATLON.transform(inside.x, inside.y)
            moved_count += 1
        placed_lots.append((latitude, longitude, row))
        lot_parcels.append(properties[largest])
    print(f'{moved_count} blighted lots moved onto their parcels')
    return placed_lots, lot_parcels


def area_sqft(lot_parcels, parcel_layer):
    """Return each lot's parcel area in square feet.

    A parcel with two zones is mapped in pieces, and some pieces overlap, so the
    pieces are merged before measuring.
    """
    shapes, properties = parcel_layer
    wanted = {parcel['parcel_f'] for parcel in lot_parcels}
    pieces = defaultdict(list)
    for shape, row in zip(shapes, properties):
        if row['parcel_f'] in wanted:
            pieces[row['parcel_f']].append(shape)
    areas = {parcel_id: shapely.union_all(shapes_of_parcel).area * SQUARE_FEET_PER_SQUARE_METER
             for parcel_id, shapes_of_parcel in pieces.items()}
    return np.array([areas[parcel['parcel_f']] for parcel in lot_parcels])


def in_flood_zone(locations):
    """True for each (x, y) location inside a FEMA special flood hazard area."""
    flood_shapes, _ = public_layers.load_layer('flood_zones')
    flooded = np.zeros(len(locations), dtype=bool)
    flooded[shapely.STRtree(flood_shapes).query(shapely.points(locations),
                                                predicate='intersects')[0]] = True
    return flooded

"""Suggest blighted lots for new parks and housing.

Priority park sites are picked one at a time. Each pick is the lot that puts the most
residents within a 10 minute walk of a park for the first time, so the list is ranked and
can be cut off at any budget. Other lots are suggested for housing or a park when they
suit housing and have a park, existing or priority, within the same walk. Lots that pass
every housing check but are too small for a house are suggested for pocket parks.
"""
from collections import defaultdict

import numpy as np
import shapely

import flow
import parcels
import places
import public_layers
import study_area
from settings import (DEM_CELL_M, MAX_HOUSING_SLOPE_PERCENT, MIN_HOUSING_LOT_SQFT,
                      PRIORITY_PARK_COUNT)
from walking import StreetNetwork

# County building code -> homes on the parcel. Apartments share the units left over in their block.
HOMES_PER_BUILDING = {'RES': 1, 'MH': 1, 'DUP': 2, 'TRI': 3}
APARTMENT_CODES = {'APT', 'GAPT'}
MIN_APARTMENT_UNITS = 4


def load_homes(parcel_layer):
    """Return (locations in meters, residents) for every parcel with a home on it.

    Each 2020 Census block's residents are split among its parcels by number of homes.
    """
    shapes, properties = parcel_layer
    buildings, home_shapes = {}, []
    for shape, row in zip(shapes, properties):
        code = (row['bm_bld_typ'] or '').strip()
        if row['parcel_f'] not in buildings and (code in HOMES_PER_BUILDING or code in APARTMENT_CODES):
            buildings[row['parcel_f']] = code
            home_shapes.append(shape)
    codes = list(buildings.values())
    points = shapely.point_on_surface(home_shapes)

    block_shapes, blocks = public_layers.load_layer('census_blocks')
    homes_by_block = defaultdict(list)
    for home, block in zip(*shapely.STRtree(block_shapes).query(points, predicate='within')):
        homes_by_block[block].append(home)

    residents = np.zeros(len(points))
    for block, homes in homes_by_block.items():
        units = np.array([HOMES_PER_BUILDING.get(codes[home], 0) for home in homes], dtype=float)
        apartments = units == 0
        if apartments.any():
            units_left = (blocks[block]['HU100'] - units.sum()) / apartments.sum()
            units[apartments] = max(units_left, MIN_APARTMENT_UNITS)
        residents[homes] = blocks[block]['POP100'] * units / units.sum()
    return shapely.get_coordinates(points), residents


def load_existing_parks(parcel_layer):
    """Return park shapes from OpenStreetMap, public park parcels, and the city's park list.

    The city's list has only points, so each stands for the parcel around it if that is unbuilt.
    """
    shapes, properties = parcel_layer
    listed, _ = public_layers.load_layer('listed_parks')
    around = [shapes[index] for index in shapely.STRtree(shapes).query(listed, predicate='within')[1]
              if not properties[index]['bm_bld_typ'].strip()]
    return np.concatenate([places.load_park_shapes(), public_layers.load_layer('park_parcels')[0],
                           listed, around])


def pick_priority_parks(reachable, residents, unserved):
    """Return [(lot index, residents newly served)], best first.

    reachable: sparse lots x homes matrix from StreetNetwork.reachable.
    unserved: True for each home with no park within a walk yet.
    """
    waiting = np.where(unserved, residents, 0)
    picks = []
    while len(picks) < PRIORITY_PARK_COUNT:
        gains = reachable @ waiting
        best = int(gains.argmax())
        if gains[best] <= 0:
            break
        picks.append((best, gains[best]))
        waiting[reachable[best].indices] = 0
    return picks


def slope_percent(elevations, latitude, longitude):
    """Percent grade at a point, measured across the neighboring elevation cells."""
    row, column = study_area.latlon_to_cell(latitude, longitude)
    rise_x = elevations[row, column + 1] - elevations[row, column - 1]
    rise_y = elevations[row + 1, column] - elevations[row - 1, column]
    return float(np.hypot(rise_x, rise_y)) / (2 * DEM_CELL_M) * 100


def housing_problems(parcel, flooded, near_park, slope):
    """Return why a lot doesn't suit housing, lot size aside, or [] if it does."""
    problems = []
    if parcel['zoneclass'] not in parcels.HOUSING_ZONES:
        problems.append(f"its zoning ({parcel['zoneclass'].strip() or 'none on record'}) doesn't allow homes")
    if flooded:
        problems.append('it is in a FEMA flood zone')
    if not near_park:
        problems.append('no park is within a 10 minute walk')
    if slope > MAX_HOUSING_SLOPE_PERCENT:
        problems.append(f'its slope is {slope:.0f}%, over the {MAX_HOUSING_SLOPE_PERCENT}% limit')
    return problems


def suggest_uses(lots, lot_parcels, lot_sqft, needs_bioretention, parcel_layer):
    """Return (priority parks, indexes of lots suggested for housing or a park, indexes of
    lots suggested for pocket parks, and for every lot the reasons it doesn't suit housing).

    Priority parks are dicts, best first, with the lot's index, its rank, the residents newly
    served, and whether to include a rain garden.

    lots, lot_parcels: from parcels.match_to_parcels.
    lot_sqft: each lot's area in square feet, from parcels.area_sqft.
    needs_bioretention: True for each lot where bioretention is suggested.
    """
    locations = study_area.latlon_to_meters([lot[:2] for lot in lots])
    homes, residents = load_homes(parcel_layer)
    existing_parks = load_existing_parks(parcel_layer)

    network = StreetNetwork()
    served = network.near_shapes(homes, existing_parks)
    # Parks go only on lots with no building on record, so none needs a teardown.
    candidates = [index for index, parcel in enumerate(lot_parcels)
                  if parcel['zoneclass'] in parcels.PARK_ZONES and not parcel['bm_bld_typ'].strip()]
    picks = pick_priority_parks(network.reachable(locations[candidates], homes), residents, ~served)
    priority = [{'index': candidates[pick], 'rank': rank, 'residents': round(gain),
                 'rain_garden': needs_bioretention[candidates[pick]]}
                for rank, (pick, gain) in enumerate(picks, start=1)]

    park_indexes = [park['index'] for park in priority]
    # Some parcels are listed twice, so leave out every lot at a priority site, not just the pick.
    park_ids = {lot_parcels[index]['parcel_f'] for index in park_indexes}
    near_park = (network.near_shapes(locations, existing_parks)
                 | (network.reachable(locations[park_indexes], locations).sum(axis=0).A1 > 0))
    flooded = parcels.in_flood_zone(locations)
    elevations = flow.read_elevations()
    problems = [housing_problems(parcel, flooded[index], near_park[index],
                                 slope_percent(elevations, *lots[index][:2]))
                for index, parcel in enumerate(lot_parcels)]
    suits_housing = [index for index, parcel in enumerate(lot_parcels)
                     if not problems[index] and not needs_bioretention[index]
                     and parcel['parcel_f'] not in park_ids]
    housing = [index for index in suits_housing if lot_sqft[index] >= MIN_HOUSING_LOT_SQFT]
    pocket_parks = [index for index in suits_housing if lot_sqft[index] < MIN_HOUSING_LOT_SQFT]

    before = residents[served].sum() / residents.sum()
    after = before + sum(gain for _, gain in picks) / residents.sum()
    rain_gardens = sum(park['rain_garden'] for park in priority)
    print(f'{len(priority)} priority park sites, {rain_gardens} with a rain garden, raise residents '
          f'within a 10 minute walk of a park from {before:.1%} to {after:.1%}')
    print(f'Housing or park suggested for {len(housing)} other blighted lots, and pocket parks '
          f'for {len(pocket_parks)} lots under {MIN_HOUSING_LOT_SQFT:,} sq ft')
    return priority, housing, pocket_parks, problems

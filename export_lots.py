"""Write data/lot_reuses.csv: every blighted lot, its suggested reuse, and the facts behind it.

It holds what the map's popups say, with each fact in its own column so it can be sorted,
filtered, and totaled. Run it with `python export_lots.py`; it doesn't need map.html.

There is one row per blight case, as in the city's list, so a parcel with two cases has two rows
(see blight_cases_on_parcel). A blank cell means the fact doesn't apply to that lot.
"""
import csv
from collections import Counter
from pathlib import Path

import flow
import map as jackson_map
import parcels
import parks

OUTPUT_PATH = Path(__file__).resolve().parent / 'data' / 'lot_reuses.csv'

# Suggested use -> broader group, for totals.
USE_CATEGORIES = {
    'Park': 'Park', 'Park with bioretention': 'Park', 'Pocket park': 'Park',
    'Rain garden or bioswale': 'Bioretention', 'Retention or detention pond': 'Bioretention',
    'Floodplain restoration': 'Bioretention',
    'Housing': 'Housing',
    'Outdoor agriculture': 'Agriculture', 'Indoor agriculture': 'Agriculture',
    None: 'None yet'}
GROWING_NOTES = {'Outdoor agriculture': jackson_map.outdoor_growing_note,
                 'Indoor agriculture': jackson_map.indoor_growing_note}


def yes_no(value):
    return 'Yes' if value else 'No'


def lot_row(results, index, park, elevations, cases_by_parcel):
    """Return one lot's columns, in the order they are written.

    results: from map.analyze. park: the lot's priority park site from parks.suggest_uses, or None.
    """
    latitude, longitude, case = results.lots[index]
    parcel = results.parcels[index]
    water = results.flow[index]
    brownfield = results.brownfields[index]
    sqft = results.sqft[index]
    use, why = results.uses[index]
    has_bioretention = use == 'Park with bioretention' or USE_CATEGORIES[use] == 'Bioretention'
    growing_note = GROWING_NOTES.get(use)
    return {
        'address': case['Address'],
        'parcel': parcel['parcel_f'],
        'ward': case['Ward'],
        'latitude': round(latitude, 6),
        'longitude': round(longitude, 6),

        'suggested_use': use or 'None yet',
        'use_category': USE_CATEGORIES[use],
        'bioretention_type': jackson_map.bioretention_type(water, sqft) if has_bioretention else '',
        'park_rank': park['rank'] if park else '',
        'new_residents_served': park['residents'] if park else '',

        'lot_size_sqft': round(sqft),
        'zoning': parcel['zoneclass'].strip(),
        'building_on_record': yes_no(parcel['bm_bld_typ'].strip()),
        'year_built': brownfield['year_built'] or '',
        'slope_percent': round(parks.slope_percent(elevations, latitude, longitude), 1),

        'in_fema_flood_zone': yes_no('FEMA flood zone' in water['inside']),
        'in_drainage_report_cluster': yes_no('drainage report cluster' in water['inside']),
        # Lots already inside a flood risk area aren't traced downhill.
        'drains_into_fema_flood_zone': (
            '' if water['inside'] else yes_no('FEMA flood zone' in water['drains_into'])),
        'drains_into_drainage_report_cluster': (
            '' if water['inside'] else yes_no('drainage report cluster' in water['drains_into'])),
        'flow_distance_m': '' if water['flow_distance_m'] is None else water['flow_distance_m'],
        'elevation_drop_m': '' if water['elevation_drop_m'] is None else water['elevation_drop_m'],
        'effective_drainage_area_sqft': round(
            water['effective_drainage_area_m2'] * parcels.SQUARE_FEET_PER_SQUARE_METER),
        'effective_drainage_ratio': round(water['effective_drainage_ratio'], 2),

        'zoning_allows_homes': yes_no(parcel['zoneclass'] in parcels.HOUSING_ZONES),
        # Counts the suggested parks as well as the existing ones, as the housing test does.
        'existing_or_suggested_park_within_10_min_walk': yes_no(
            parks.NO_PARK_NEARBY not in results.housing_problems[index]),

        'brownfield_status': (brownfield['tier'] or 'Not flagged').capitalize(),
        'brownfield_past_uses': '; '.join(brownfield['past_uses']),

        'blight_case': case['Action Type'],
        'blight_priority': case['Priority'],
        'case_number': case['Case Number'],
        'blight_cases_on_parcel': cases_by_parcel[parcel['parcel_f']],

        'site_preparation': (jackson_map.site_preparation_note(water, brownfield)
                             if has_bioretention else ''),
        'before_growing': growing_note(parcel, brownfield) if growing_note else '',
        'why': why,
        'brownfield_reason': brownfield['reason'],
    }


def main():
    """Analyze the lots and write the CSV."""
    results = jackson_map.analyze()
    parks_by_index = {park['index']: park for park in results.priority_parks}
    cases_by_parcel = Counter(parcel['parcel_f'] for parcel in results.parcels)
    elevations = flow.read_elevations()
    rows = [lot_row(results, index, parks_by_index.get(index), elevations, cases_by_parcel)
            for index in range(len(results.lots))]
    # The byte order mark (utf-8-sig) lets Excel read any accented letters correctly.
    with OUTPUT_PATH.open('w', newline='', encoding='utf-8-sig') as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f'Wrote {len(rows):,} lots and {len(rows[0])} columns to {OUTPUT_PATH}')


if __name__ == '__main__':
    main()

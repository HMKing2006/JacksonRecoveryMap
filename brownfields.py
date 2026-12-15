"""Flag blighted lots that may be brownfields, from their past use in county property records.

Past uses and contaminants are from EPA's fact sheet "Past Property Uses May Result in a
Brownfield Site" (EPA 560F19006, September 2019). County land use codes follow the Standard
Land Use Coding Manual; the ones below were checked against owner names and building types.

A lot is a confirmed brownfield when EPA has one on record at its street address. It is a
likely brownfield when its parcel record shows one of EPA's commercial or
industrial past uses, and a possible brownfield when it has a weaker sign: a trash and
debris case, an old public or commercial building, or an EPA reported brownfield nearby.
This is screening from records, not a site assessment.
"""
import csv
import re

import numpy as np
import shapely

import public_layers
import study_area
from points import DATA_DIR
from settings import EPA_SAME_ADDRESS_M, EPA_SITE_NEAR_M

LOT_BROWNFIELDS_PATH = DATA_DIR / 'lot_brownfields.csv'

# Buildings from before this year may hold lead paint and asbestos, per EPA.
LEAD_PAINT_BAN_YEAR = 1978

STREET_DIRECTIONS = {'N', 'S', 'E', 'W', 'NO', 'NORTH', 'SOUTH', 'EAST', 'WEST'}

# EPA past use -> its possible contaminants, and the county records that point to it:
# land use codes (a code matches every code it starts, so '41' is 4100-4199), building
# types, and 2019 city land use classes. Each record has a plain description for popups.
EPA_PAST_USES = {
    'Gas Stations and Fuel Storage': {
        'contaminants': 'gasoline, diesel, heating oil, solvents, and PAHs',
        'use_codes': {'5530': 'gas station'},
        'buildings': {'SS': 'service station'}},
    'Automotive Repair': {
        'contaminants': 'petroleum, PAHs, lead and other metals, and asbestos from brakes',
        'use_codes': {'5500': 'automotive business', '5510': 'car dealer',
                      '5520': 'tire or body shop', '5590': 'automotive business',
                      '6400': 'repair shop', '6410': 'auto repair shop', '6420': 'car wash',
                      '6490': 'repair shop'},
        'buildings': {'AUTO': 'auto service building', 'REPR': 'repair shop',
                      'OIL': 'oil change shop', 'CARW': 'car wash'}},
    'Dry Cleaners and Industrial Laundry': {
        'contaminants': 'solvents, lead paint, and petroleum',
        'use_codes': {'6210': 'laundry or dry cleaner', '6260': 'laundry'},
        'buildings': {'LDRY': 'laundry'}},
    'Railroad Facilities': {
        'contaminants': 'lead and other metals, PAHs, pesticides, herbicides, and PCBs',
        'use_codes': {'41': 'railroad'},
        'buildings': {'SPUR': 'rail spur'}},
    'Manufacturers and Power Generation': {
        'contaminants': 'lead, petroleum, PCBs, PAHs, metals, and solvents',
        'use_codes': {'2': 'manufacturing', '3': 'manufacturing',
                      '4810': 'electric utility', '4860': 'electric utility'},
        'buildings': {'FACT': 'factory'},
        'land_uses': {'Light Industrial', 'Heavy Industrial'}},
    'Agricultural Land and Facilities': {
        'contaminants': 'lead paint, petroleum, diesel, asbestos, pesticides, and herbicides',
        'use_codes': {'81': 'farm', '82': 'farm service'},
        'buildings': {'BARN': 'barn'}},
    'Mines and Mining Operations': {
        'contaminants': 'petroleum, PCBs, asbestos, lead, and other metals',
        'use_codes': {'85': 'mining'}},
    'Illegal Dumping': {
        'contaminants': 'lead, petroleum, metals, PCBs, solvents, and asbestos',
        'use_codes': {'4850': 'solid waste disposal'}},
}

# 2019 city land use classes counted as public or commercial buildings.
PUBLIC_AND_COMMERCIAL = {'Public/Semi-Public', 'General Commercial', 'High Intensity Commercial',
                         'Low Intensity Commercial', 'Downtown Commercial', 'Mixed Use'}


def year_built(parcel):
    """The year the parcel's building was built, or None if there is no year on record."""
    year = (parcel['bm_year'] or '').strip()
    return int(year) if year.isdigit() and int(year) > 1800 else None


def past_use_evidence(parcel):
    """Return {EPA past use: [county records that point to it]} for one parcel."""
    use_code = (parcel['lv_use_cod'] or '').strip()
    building = (parcel['bm_bld_typ'] or '').strip()
    land_use = parcel['exlu2019'] or ''
    found = {}
    for past_use, signs in EPA_PAST_USES.items():
        evidence = [f'land use code {use_code} ({label})'
                    for code, label in signs['use_codes'].items() if use_code.startswith(code)]
        if building in signs.get('buildings', {}):
            evidence.append(f"building type {building} ({signs['buildings'][building]})")
        if land_use in signs.get('land_uses', set()):
            evidence.append(f'2019 city land use "{land_use}"')
        if evidence:
            found[past_use] = evidence
    return found


def nearest_epa_sites(lots):
    """Return, for each lot, (name, address, distance in m) of the nearest EPA reported
    brownfield within EPA_SITE_NEAR_M, or None."""
    site_points, sites = public_layers.load_layer('epa_brownfields')
    lot_points = shapely.points(study_area.latlon_to_meters([lot[:2] for lot in lots]))
    nearest = [None] * len(lots)
    lot_indexes, site_indexes = shapely.STRtree(site_points).query(
        lot_points, predicate='dwithin', distance=EPA_SITE_NEAR_M)
    distances = shapely.distance(lot_points[lot_indexes], site_points[site_indexes])
    for lot_index, site_index, distance in zip(lot_indexes, site_indexes, distances):
        if nearest[lot_index] is None or distance < nearest[lot_index][2]:
            site = sites[site_index]
            nearest[lot_index] = (site['primary_name'], site['location_address'], distance)
    return nearest


def street_address(address):
    """Return (street numbers, first word of the street name), skipping directions, so that
    '229 233 NORTH FARISH STREET' and '229 N Farish St, Jackson' share a number and street.
    Addresses numbered 0 have no real street number, so it is left out."""
    words = re.findall(r'[A-Z0-9]+', address.upper().split(',')[0])
    numbers = set()
    while words and words[0].isdigit():
        numbers.add(words.pop(0))
    street = next((word for word in words if word not in STREET_DIRECTIONS), None)
    return numbers - {'0'}, street


def epa_sites_at_address(lots):
    """Return, for each lot, (name, address) of the EPA reported brownfield at its street
    address and plotted within EPA_SAME_ADDRESS_M, or None."""
    site_points, sites = public_layers.load_layer('epa_brownfields')
    lot_points = shapely.points(study_area.latlon_to_meters([lot[:2] for lot in lots]))
    matches = [None] * len(lots)
    for lot_index, site_index in zip(*shapely.STRtree(site_points).query(
            lot_points, predicate='dwithin', distance=EPA_SAME_ADDRESS_M)):
        site = sites[site_index]
        lot_numbers, lot_street = street_address(lots[lot_index][2]['Address'])
        site_numbers, site_street = street_address(site['location_address'])
        if lot_street and lot_street == site_street and lot_numbers & site_numbers:
            matches[lot_index] = (site['primary_name'].strip(), site['location_address'].strip())
    return matches


def classify_lot(row, parcel, epa_site, epa_site_here):
    """Return one lot's brownfield result: tier ('confirmed', 'likely', 'possible', or None),
    the EPA past uses that apply, the year built, and reasons written out for popups.

    epa_site: from nearest_epa_sites. epa_site_here: from epa_sites_at_address.
    """
    evidence = past_use_evidence(parcel)
    year = year_built(parcel)
    old = year is not None and year < LEAD_PAINT_BAN_YEAR
    reasons = [f"County records show {' and '.join(records)}. EPA lists {past_use.lower()} as a "
               f"common past use of brownfields, with possible {EPA_PAST_USES[past_use]['contaminants']}."
               for past_use, records in evidence.items()]
    past_uses = list(evidence)

    weak_reasons = []
    if row['Action Type'] == 'Trash & Debris':
        past_uses.append('Illegal Dumping')
        weak_reasons.append('The city has a trash and debris case here, which may be dumping. EPA lists '
                            f"illegal dumping as a common past use of brownfields, with possible "
                            f"{EPA_PAST_USES['Illegal Dumping']['contaminants']}.")
    public_or_commercial = old and parcel['exlu2019'] in PUBLIC_AND_COMMERCIAL
    if public_or_commercial:
        past_uses.append('Public and Commercial Buildings')
        weak_reasons.append(f'The building on record was built in {year}, in an area the city mapped as '
                            f'"{parcel["exlu2019"]}" in 2019. EPA lists public and commercial buildings '
                            'from before 1978 for asbestos, lead paint, petroleum, and pesticides.')
    if epa_site:
        name, address, distance = epa_site
        weak_reasons.append(f'EPA has a reported brownfield, {name.strip()} at {address.strip()}, '
                            f'about {distance:.0f} m away.')
    if old and not public_or_commercial:
        weak_reasons.append(f'The building on record was built in {year}. EPA lists buildings from '
                            'before 1978 for lead paint and asbestos, so test before reuse.')

    if epa_site_here:
        tier = 'confirmed'
        name, address = epa_site_here
        reasons.insert(0, f'EPA has a reported brownfield at this address: {name}, {address}.')
    elif evidence:
        tier = 'likely'
    elif weak_reasons and not (len(weak_reasons) == 1 and old and not public_or_commercial):
        tier = 'possible'  # an old home alone is only a note, not a tier
    else:
        tier = None
    reasons += weak_reasons
    if not reasons:
        reasons = [f'No EPA listed past use in county records, no trash and debris case, and no EPA '
                   f'reported brownfield within {EPA_SITE_NEAR_M} m.']
    return {'tier': tier, 'past_uses': list(dict.fromkeys(past_uses)), 'year_built': year,
            'reason': ' '.join(reasons)}


def classify(lots, lot_parcels):
    """Return one brownfield result per lot (see classify_lot).

    lots, lot_parcels: from parcels.match_to_parcels.
    """
    return [classify_lot(lot[2], parcel, epa_site, epa_site_here)
            for lot, parcel, epa_site, epa_site_here in zip(
                lots, lot_parcels, nearest_epa_sites(lots), epa_sites_at_address(lots))]


def label(result):
    """Short brownfield status for popups, such as 'Likely: Automotive Repair'."""
    if result['tier'] is None:
        return 'Not flagged'
    epa_site = 'EPA reported site' + ('' if result['tier'] == 'confirmed' else ' nearby')
    return f"{result['tier'].capitalize()}: {', '.join(result['past_uses']) or epa_site}"


def load_epa_sites():
    """Return EPA reported brownfields as (latitude, longitude, properties)."""
    shapes, sites = public_layers.load_layer('epa_brownfields')
    coordinates = shapely.get_coordinates(shapes)
    longitudes, latitudes = study_area.TO_LATLON.transform(coordinates[:, 0], coordinates[:, 1])
    return list(zip(np.asarray(latitudes), np.asarray(longitudes), sites))


def write_lot_brownfields_csv(lots, lot_parcels, results):
    """Save one row per lot with its brownfield result."""
    columns = ['parcel', 'address', 'latitude', 'longitude', 'brownfield', 'past_uses',
               'land_use_code', 'building_type', 'year_built', 'reason']
    with LOT_BROWNFIELDS_PATH.open('w', newline='') as output:
        writer = csv.DictWriter(output, fieldnames=columns)
        writer.writeheader()
        for (latitude, longitude, row), parcel, result in zip(lots, lot_parcels, results):
            writer.writerow({'parcel': row['Parcel'], 'address': row['Address'],
                             'latitude': latitude, 'longitude': longitude,
                             'brownfield': result['tier'] or '',
                             'past_uses': '; '.join(result['past_uses']),
                             'land_use_code': (parcel['lv_use_cod'] or '').strip(),
                             'building_type': (parcel['bm_bld_typ'] or '').strip(),
                             'year_built': result['year_built'] or '', 'reason': result['reason']})

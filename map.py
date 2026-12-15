"""Build map.html: drainage reports, blighted lots, their clusters, suggested uses for lots,
possible brownfields, and schools, houses of worship, parks, and community gardens."""
import math
from html import escape
from pathlib import Path
from types import SimpleNamespace

import folium
import numpy as np
import shapely

import about
import brownfields
import clusters
import flow
import legend
import parcels
import parks
import places
import public_layers
import runoff
import search
import study_area
from points import load_points
from settings import (MAX_FLOW_DISTANCE_M, MIN_EFFECTIVE_DRAINAGE_RATIO, MIN_HOUSING_LOT_SQFT,
                      MIN_POND_ACRES)

BASE_DIR = Path(__file__).resolve().parent
SQUARE_FEET_PER_ACRE = 43560

BLIGHT_SOURCE = {'filename': 'jackson-blight-all-wards-all.csv', 'encoding': 'utf-8-sig',
                 'latitude_column': 'Latitude', 'longitude_column': 'Longitude'}
DRAINAGE_SOURCE = {'filename': 'JacksonDrainage.csv', 'address_column': 'Address'}

# Marker colors. Hue says the theme: blue for water, green for parks, orange for
# housing, pink and purple for agriculture, yellow to red rings for brownfields, gray for lots
# with no recommendation.
# Solid markers are recommendations; white pins with a colored outline are places that exist today;
# rings flag a possible brownfield without hiding the lot's suggested use.
# The colors were tuned as a set, so that dots, pins, and rings each stay distinct from the others
# of their kind in full color and with red-, green-, or blue-weak vision. Changing one can undo that.
BLUE = '#4983ed'
LIGHT_BLUE = '#94b9f4'  # FEMA flood zones: paler, with a dashed edge, under everything else
NAVY = '#26406b'  # drainage reports: darker and smaller than the rain garden dots
INDIGO = '#000057'  # floodplain restoration: nearly black, to show up on the flood zones
FLOW_BLUE = '#2859b1'
GREEN = '#00711a'
AQUA = '#00b894'  # community gardens
ORANGE = '#f27701'
PINK = '#ee96d3'  # outdoor agriculture
PURPLE = '#8100b1'  # indoor agriculture
GRAY = '#6b7280'
LIGHT_GRAY = '#808388'  # undesignated lots: lighter, so the purple dots stand out from them

# Brownfield rings: (layer name, tier, color), weakest sign first. They darken as the evidence gets
# stronger, so the order shows without telling the hues apart.
BROWNFIELD_RINGS = [('Possible Brownfield', 'possible', '#f6cb3c'),
                    ('Likely Brownfield', 'likely', '#d4620f'),
                    ('Confirmed Brownfield', 'confirmed', '#960d22')]

# FEMA zone -> what it means, for hover text. Both are the "100-year" floodplain.
FLOOD_ZONE_MEANINGS = {
    'AE': '1% chance of flooding each year (100-year floodplain), with a set flood height',
    'A': '1% chance of flooding each year (100-year floodplain), flood height not set'}
# Flood zone outlines are simplified to within this many meters, to keep map.html small.
FLOOD_ZONE_SIMPLIFY_M = 5

# OpenStreetMap place type -> (layer name, color, Font Awesome icon, shown when the map opens)
PLACE_LAYERS = {'schools': ('Existing School', GRAY, 'graduation-cap', False),
                'worship': ('Existing House of Worship', GRAY, 'place-of-worship', False),
                'parks': ('Existing Park', GREEN, 'tree', False),
                'gardens': ('Existing Community Garden', AQUA, 'seedling', True)}

# Where popups sit, in pixels. Leaflet's default of 7 points the arrow at the middle of a marker;
# this lifts it clear of the dots and the brownfield rings around them.
POPUP_OFFSET = (0, -1)


def dot(color, radius=4):
    """A small dot drawn on the map canvas; stays fast with thousands of points."""
    return folium.CircleMarker(radius=radius, color='white', weight=1,
                               fill=True, fill_color=color, fill_opacity=0.9)


def ring(color):
    """A hollow ring around whatever dot marks a lot, for a flag that isn't a use."""
    return folium.CircleMarker(radius=8, color=color, weight=3, fill=False)


def pin_html(color, icon, existing=False, size=26):
    """HTML for a teardrop pin with a Font Awesome icon: solid for a recommendation, or
    white with a colored outline for a place that exists today."""
    background, ink = ('white', color) if existing else (color, 'white')
    return (f'<div style="width:{size}px;height:{size}px;box-sizing:border-box;'
            f'border-radius:50% 50% 50% 0;transform:rotate(-45deg);background:{background};'
            f'border:2px solid {color};box-shadow:0 1px 3px rgba(0,0,0,0.4);display:flex;'
            f'align-items:center;justify-content:center"><i class="fa-solid fa-{icon}" '
            f'style="transform:rotate(45deg);color:{ink};font-size:{size // 2}px"></i></div>')


def pin(color, icon, existing=False):
    """A pin marker; each is its own page element, so use for small layers."""
    tip = round(26 / 2 * (1 + 2 ** 0.5))  # the rotated corner sits half a diagonal below center
    return folium.Marker(icon=folium.DivIcon(
        html=pin_html(color, icon, existing), class_name='map-pin',
        icon_size=(26, 26), icon_anchor=(13, tip),
        popup_anchor=(0, 3 - tip)))  # with POPUP_OFFSET, puts the popup just above the pin


def add_point_layer(map_object, label, points, marker, show=True):
    """Add a layer with one marker per point. Each popup lists the point's details.

    points: list of (latitude, longitude, details), where details is a dict such as
    {'Address': ..., 'Parcel': ...}. The first detail becomes the popup's title. All points in a
    layer must share the same keys. Those in search.SEARCH_ONLY are left out of the popup.
    marker: dot(...) or pin(...). Layers with no points are skipped.
    show: False to start with the layer turned off.
    """
    if not points:
        print(f'{label}: no points, layer skipped')
        return
    features = [{'type': 'Feature',
                 'geometry': {'type': 'Point',
                              'coordinates': [round(longitude, 6), round(latitude, 6)]},
                 'properties': {key: escape(str(value)) for key, value in details.items()}}
                for latitude, longitude, details in points]
    folium.GeoJson(
        {'type': 'FeatureCollection', 'features': features},
        name=label,
        show=show,
        marker=marker,
        tooltip=label,
        popup=folium.GeoJsonPopup(
            fields=[key for key in points[0][2] if key not in search.SEARCH_ONLY], offset=POPUP_OFFSET),
    ).add_to(map_object)


def add_cluster_layer(map_object, geojson, label, color, tooltip_fields, show=True):
    """Add a layer of shaded cluster polygons.

    tooltip_fields maps each GeoJSON property to show on hover to its display name.
    show: False to start with the layer turned off.
    """
    folium.GeoJson(
        geojson,
        name=label,
        show=show,
        style_function=lambda feature: {'color': color, 'weight': 1,
                                        'fillColor': color, 'fillOpacity': 0.35},
        tooltip=folium.GeoJsonTooltip(fields=list(tooltip_fields),
                                      aliases=list(tooltip_fields.values())),
    ).add_to(map_object)


def add_flood_zone_layer(map_object):
    """Shade FEMA special flood hazard areas, merged by zone and simplified to keep the page small."""
    shapes, zones = public_layers.load_layer('flood_zones')
    features = []
    for zone in sorted({row['fld_zone'] for row in zones}):
        merged = shapely.union_all([shape for shape, row in zip(shapes, zones) if row['fld_zone'] == zone])
        # Merging can leave stray lines; keep only the areas, so hover text works.
        merged = shapely.MultiPolygon([part for part in shapely.get_parts(shapely.get_parts(merged))
                                       if part.geom_type == 'Polygon'])
        latlon = shapely.transform(merged.simplify(FLOOD_ZONE_SIMPLIFY_M), lambda coordinates: np.round(
            np.column_stack(study_area.TO_LATLON.transform(coordinates[:, 0], coordinates[:, 1])), 6))
        features.append({'type': 'Feature', 'geometry': shapely.geometry.mapping(latlon),
                         'properties': {'zone': f'Zone {zone}',
                                        'meaning': FLOOD_ZONE_MEANINGS.get(zone, '')}})
    folium.GeoJson(
        {'type': 'FeatureCollection', 'features': features},
        name='FEMA Flood Zone',
        style_function=lambda feature: {'color': FLOW_BLUE, 'weight': 1, 'dashArray': '4 3',
                                        'fillColor': LIGHT_BLUE, 'fillOpacity': 0.3},
        tooltip=folium.GeoJsonTooltip(fields=['zone', 'meaning'], aliases=['FEMA flood zone', 'Means']),
    ).add_to(map_object)


def flood_risk_position(result):
    """Say how a lot relates to the flood risk areas, or return None if it isn't in or uphill of one."""
    if result['inside']:
        return f"The lot is inside a {' and a '.join(result['inside'])}"
    if result['drains_into']:
        return (f"Water from the lot flows {result['flow_distance_m']} m downhill into a "
                f"{' and a '.join(result['drains_into'])}, dropping {result['elevation_drop_m']} m")
    return None


def suits_bioretention(result):
    """True if a lot is in or uphill of a flood risk area and gets enough runoff to be worth treating.

    Lots inside a FEMA flood zone count however little drains into them.
    """
    return flood_risk_position(result) is not None and (
        'FEMA flood zone' in result['inside']
        or result['effective_drainage_ratio'] >= MIN_EFFECTIVE_DRAINAGE_RATIO)


def no_bioretention_reason(result):
    """Explain why a lot isn't suggested for bioretention."""
    position = flood_risk_position(result)
    if position is None:
        return f'Not in or within {MAX_FLOW_DISTANCE_M} m uphill of a flood risk area.'
    return (f"{position}, but its effective drainage area is only "
            f"{round_down(result['effective_drainage_ratio'])} times its own area, under the "
            f'{MIN_EFFECTIVE_DRAINAGE_RATIO} times needed for bioretention.')


def bioretention_type(result, sqft):
    """Return which kind of bioretention suits a lot that passes suits_bioretention."""
    if 'FEMA flood zone' in result['inside']:
        return 'Floodplain restoration'
    if sqft >= MIN_POND_ACRES * SQUARE_FEET_PER_ACRE:
        return 'Retention or detention pond'
    return 'Rain garden or bioswale'


def round_down(ratio):
    """Cut a ratio to one decimal, so one just under the minimum doesn't read as meeting it."""
    return math.floor(ratio * 10) / 10


def drainage_area_text(result):
    """A lot's effective drainage area and how many times its own area that is, for its popup."""
    square_feet = result['effective_drainage_area_m2'] * parcels.SQUARE_FEET_PER_SQUARE_METER
    acres = square_feet / SQUARE_FEET_PER_ACRE
    area = f'{square_feet:,.0f} sq ft' if acres < 1 else f'{acres:,.1f} acres'
    return f"{area} ({round_down(result['effective_drainage_ratio']):,} times the lot)"


def agriculture_use(parcel, brownfield):
    """Return ('Outdoor agriculture' or 'Indoor agriculture', why) for a lot, or None if its
    zoning rules both out. Growing goes indoors on commercial, industrial, and C80-MU land and on
    confirmed or likely brownfields, to keep food out of the soil there."""
    zone = parcel['zoneclass']
    indoor_zone = zone in parcels.INDOOR_AGRICULTURE_ZONES
    contaminated = brownfield['tier'] in ('confirmed', 'likely')
    if not indoor_zone and zone not in parcels.AGRICULTURE_ZONES:
        return None
    if not indoor_zone and not contaminated:
        return 'Outdoor agriculture', f'Its zoning ({zone}) allows agriculture.'
    reasons = []
    if indoor_zone:
        kind = 'mixed use' if zone == 'C80-MU' else 'commercial or industrial'
        reasons.append(f'its zoning ({zone}) is {kind}')
    if contaminated:
        reasons.append(f"it is a {brownfield['tier']} brownfield")
    return 'Indoor agriculture', f"Indoors, because {' and '.join(reasons)}."


def suggested_uses(lot_parcels, lot_sqft, flow_results, priority_parks, housing_lots, pocket_parks,
                   housing_problems, lot_brownfields):
    """Return (suggested use, why) for each lot, or (None, why not) for a lot with no suggestion.

    A lot gets one use, in this order: priority park site, bioretention (by type, see
    bioretention_type), housing, pocket park, outdoor or indoor agriculture (see agriculture_use). The other arguments come
    from flow.trace_lots, parks.suggest_uses, and brownfields.classify.
    """
    # A parcel can have more than one blight case; a priority park site covers all of them.
    parks_by_parcel = {lot_parcels[park['index']]['parcel_f']: park for park in priority_parks}
    housing, pocket = set(housing_lots), set(pocket_parks)
    uses = []
    for index, (parcel, sqft, result, brownfield) in enumerate(
            zip(lot_parcels, lot_sqft, flow_results, lot_brownfields)):
        park = parks_by_parcel.get(parcel['parcel_f'])
        position = flood_risk_position(result)
        if park:
            why = (f"Ranked {park['rank']} of {len(priority_parks)} park sites: puts "
                   f"{park['residents']:,} more residents within a 10 minute walk of a park, "
                   'with no building to tear down.')
            if park['bioretention']:
                kind = bioretention_type(result, sqft).lower()
                uses.append(('Park with bioretention',
                             f'{why} {position}, so include bioretention ({kind}).'))
            else:
                uses.append(('Park', why))
        elif suits_bioretention(result):
            kind = bioretention_type(result, sqft)
            size = ''
            if kind == 'Retention or detention pond':
                size = f' At {sqft / SQUARE_FEET_PER_ACRE:,.1f} acres, the lot is big enough for a pond.'
            elif kind == 'Rain garden or bioswale':
                size = f' The lot is under the {MIN_POND_ACRES} acres needed for a pond.'
            uses.append((kind, f'{position}.{size}'))
        elif index in housing:
            uses.append(('Housing', f'Zoned for homes, {sqft:,.0f} sq ft, gently sloped, and within '
                         f'a 10 minute walk of a park. {no_bioretention_reason(result)}'))
        elif index in pocket:
            uses.append(('Pocket park', f'Passes every housing check, but at {sqft:,.0f} sq ft it is '
                         f'under the {MIN_HOUSING_LOT_SQFT:,} sq ft minimum for a house. '
                         f'{no_bioretention_reason(result)}'))
        else:
            why_not = (f'{no_bioretention_reason(result)} Not suited to housing because '
                       f"{' and '.join(housing_problems[index])}.")
            agriculture = agriculture_use(parcel, brownfield)
            if agriculture:
                use, why = agriculture
                uses.append((use, f'{why} {why_not}'))
            else:
                uses.append((None, f"{why_not} Its zoning doesn't list agriculture or a "
                             'commercial use that could cover growing food indoors.'))
    return uses


def lot_details(lot, parcel, brownfield, sqft, flow_result, suggested_use):
    """Popup details shared by every blighted lot layer, in the order they are shown.

    lot, parcel: one pair from parcels.match_to_parcels.
    brownfield: the lot's result from brownfields.classify.
    sqft: the lot's area in square feet.
    flow_result: the lot's result from flow.trace_lots, with its drainage area.
    suggested_use: the lot's (use, why) from suggested_uses.
    """
    row = lot[2]
    use, why = suggested_use
    return {'Address': row['Address'], 'Suggested use': use or 'None yet', 'Why': why,
            'Effective drainage area': drainage_area_text(flow_result),
            'Parcel': parcel['parcel_f'],
            'Zoning': parcel['zoneclass'].strip() or 'Not recorded',
            'Lot size': f'{sqft:,.0f} sq ft',
            'Blight case': row['Action Type'],
            'Building on record': 'Yes' if parcel['bm_bld_typ'].strip() else 'No',
            'Brownfield': brownfields.label(brownfield),
            'Brownfield reason': brownfield['reason'],
            # Only for the search bar (see search.SEARCH_ONLY).
            'Case number': row['Case Number'], 'Ward': row['Ward'], 'ZIP': row['ZIP']}


def site_preparation_note(result, brownfield):
    """What to do about possible contamination before building bioretention on a lot.

    Ponds, rain gardens, and bioswales can be lined to keep pollution out of groundwater.
    Restored floodplain can't, so there the soil has to be clean first.
    """
    if 'FEMA flood zone' in result['inside']:
        return {
            'confirmed': 'Assess and clean up the site first (confirmed brownfield)',
            'likely': 'Assess the site first, and clean it up if contaminated (likely brownfield)',
            'possible': 'Test the soil, and clean it up if contaminated'
            }.get(brownfield['tier'], 'None indicated by records')
    return {'confirmed': 'Use an impermeable liner (confirmed brownfield)',
            'likely': 'Use an impermeable liner (likely brownfield)',
            'possible': 'Test the soil; use an impermeable liner if contaminated'
            }.get(brownfield['tier'], 'None indicated by records')


def outdoor_growing_note(parcel, _brownfield):
    """What to do on a lot before growing food outdoors, from EPA's urban agriculture
    guidelines (EPA 560/S-11/001) and the project's notes."""
    teardown = 'Remove or reuse the building on record. ' if parcel['bm_bld_typ'].strip() else ''
    return (f'{teardown}Test the soil for lead and other contaminants, and use raised beds. '
            'Confirm a water connection.')


def indoor_growing_note(parcel, brownfield):
    """What to do on a lot before growing food indoors."""
    notes = ['See whether the building on record can be reused.' if parcel['bm_bld_typ'].strip()
             else 'No building is on record, so one would have to be built.']
    if parcel['zoneclass'] in parcels.INDOOR_AGRICULTURE_ZONES:
        notes.append("Ask the city's Zoning Administrator to confirm agriculture is allowed here.")
    if brownfield['tier']:
        notes.append('Assess the site for contamination, including indoor air.')
    return ' '.join([*notes, 'Confirm water and power connections.'])


def add_bioretention_layers(map_object, lots, lot_popups, lot_uses, flow_results, lot_brownfields):
    """Mark lots suggested for each type of bioretention, and draw the uphill lots' flow paths.

    lot_popups, lot_uses: lot_details and suggested_uses for each lot. Parks with bioretention have
    their own layer, but their flow paths are drawn here.
    """
    suggested = [index for index, result in enumerate(flow_results) if suits_bioretention(result)]

    paths = [{'type': 'Feature', 'properties': {},
              'geometry': {'type': 'LineString',
                           'coordinates': [[round(longitude, 6), round(latitude, 6)] for
                                           latitude, longitude in flow.path_to_latlon(flow_results[index]['path'])]}}
             for index in suggested if flow_results[index]['drains_into']]
    folium.GeoJson(
        {'type': 'FeatureCollection', 'features': paths},
        name='Flow Path',
        style_function=lambda feature: {'color': FLOW_BLUE, 'weight': 3},
    ).add_to(map_object)

    for kind, label, marker in [
            ('Floodplain restoration', 'Floodplain Restoration Suggested', dot(INDIGO)),
            ('Rain garden or bioswale', 'Rain Garden or Bioswale Suggested', dot(BLUE)),
            ('Retention or detention pond', 'Retention or Detention Pond Suggested', pin(NAVY, 'water'))]:
        chosen = [index for index in suggested if lot_uses[index][0] == kind]
        print(f'{kind} suggested for {len(chosen)} blighted lots')
        add_point_layer(map_object, label, [
            (*lots[index][:2],
             {**lot_popups[index],
              'Site preparation': site_preparation_note(flow_results[index], lot_brownfields[index])})
            for index in chosen], marker)


def add_park_and_housing_layers(map_object, lots, lot_popups, flow_results, lot_brownfields,
                                priority_parks, housing_lots, pocket_parks):
    """Mark priority park sites, with and without bioretention, lots for housing,
    and lots too small for housing that suit a pocket park."""
    add_point_layer(map_object, 'Housing Suggested', [
        (*lots[index][:2], lot_popups[index]) for index in housing_lots], dot(ORANGE))
    add_point_layer(map_object, 'Pocket Park Suggested', [
        (*lots[index][:2], lot_popups[index]) for index in pocket_parks], dot(GREEN))
    for label, bioretention, marker in [
            ('Park Suggested', False, pin(GREEN, 'tree')),
            ('Park with Bioretention Suggested', True, pin(BLUE, 'tree'))]:
        add_point_layer(map_object, label, [
            (*lots[park['index']][:2],
             {**lot_popups[park['index']],
              **({'Site preparation': site_preparation_note(
                  flow_results[park['index']], lot_brownfields[park['index']])} if bioretention else {})})
            for park in priority_parks if park['bioretention'] == bioretention], marker)


def add_brownfield_layers(map_object, lots, lot_popups, lot_brownfields):
    """Ring the confirmed, likely, and possible brownfields among the lots."""
    for label, tier, color in BROWNFIELD_RINGS:
        add_point_layer(map_object, label, [
            (*lot[:2], popup) for lot, popup, brownfield in zip(lots, lot_popups, lot_brownfields)
            if brownfield['tier'] == tier], ring(color), show=False)


def legend_categories():
    """What the legend lists, grouped by theme, for legend.add_legend."""
    def swatch(style):
        return f'<span style="display:inline-block;box-sizing:border-box;{style}"></span>'

    def dot_swatch(color, size=16):
        return swatch(f'width:{size}px;height:{size}px;border-radius:50%;background:{color};'
                      'border:1.5px solid white;box-shadow:0 0 0 1px rgba(19,45,74,.2)')

    def area_swatch(color, edge, opacity='59'):
        return swatch(f'width:17px;height:12px;background:{color}{opacity};border:1px {edge}')

    def pin_swatch(color, icon, existing=False):
        return f'<span style="margin:1px 0 4px">{pin_html(color, icon, existing, 17)}</span>'

    return [
        ('Water', 'water', BLUE, 'Where flooding is likely, and lots that could hold or soak up runoff.', [
            ('FEMA Flood Zone', area_swatch(LIGHT_BLUE, f'dashed {FLOW_BLUE}', '4d')),
            ('Drainage Report Cluster', area_swatch(BLUE, f'solid {BLUE}')),
            ('Drainage Report', dot_swatch(NAVY, 12)),
            ('Flow Path', swatch(f'width:18px;height:3px;background:{FLOW_BLUE}')),
            ('Rain Garden or Bioswale Suggested', dot_swatch(BLUE)),
            ('Retention or Detention Pond Suggested', pin_swatch(NAVY, 'water')),
            ('Floodplain Restoration Suggested', dot_swatch(INDIGO))]),
        ('Parks', 'tree', GREEN, 'Lots that could bring a park within a 10 minute walk of more residents.', [
            ('Park Suggested', pin_swatch(GREEN, 'tree')),
            ('Park with Bioretention Suggested', pin_swatch(BLUE, 'tree')),
            ('Pocket Park Suggested', dot_swatch(GREEN)),
            ('Existing Park', pin_swatch(GREEN, 'tree', True))]),
        ('Housing', 'house', ORANGE, 'Lots zoned for homes within a 10 minute walk of a park.', [
            ('Housing Suggested', dot_swatch(ORANGE))]),
        ('Agriculture', 'seedling', PURPLE, 'Lots with no other use that could grow food.', [
            ('Outdoor Agriculture Suggested', dot_swatch(PINK)),
            ('Indoor Agriculture Suggested', dot_swatch(PURPLE)),
            ('Existing Community Garden', pin_swatch(AQUA, 'seedling', True))]),
        ('Brownfields', 'industry', BROWNFIELD_RINGS[-1][2],
         'Possible contamination. A ring marks a lot whatever its suggested use.', [
             (label, swatch(f'width:16px;height:16px;border-radius:50%;border:3px solid {color}'))
             for label, _, color in BROWNFIELD_RINGS]),
        ('Community Anchors', 'diamond', GRAY, 'Schools and houses of worship that exist today.', [
            ('Existing School', pin_swatch(GRAY, 'graduation-cap', True)),
            ('Existing House of Worship', pin_swatch(GRAY, 'place-of-worship', True))]),
        ('Blight', 'house-chimney-crack', GRAY, 'Where blighted lots cluster, and lots with no suggestion yet.', [
            ('Blighted Lot Cluster', area_swatch(GRAY, f'solid {GRAY}')),
            ('Undesignated Blighted Lot', dot_swatch(LIGHT_GRAY))]),
    ]


def analyze():
    """Work out everything the map and export_lots.py need, without drawing anything.

    In the result, lots, parcels, sqft, flow, brownfields, uses, and housing_problems each have one
    entry per blighted lot, in the same order.
    """
    parcel_layer = public_layers.load_layer('parcels')
    blighted_lots, lot_parcels = parcels.match_to_parcels(load_points(**BLIGHT_SOURCE), parcel_layer)
    drainage_reports = load_points(**DRAINAGE_SOURCE)

    complaint_locations = [(latitude, longitude) for latitude, longitude, _ in drainage_reports]
    complaint_counts = [int(row['Total_Complaints'] or 1) for _, _, row in drainage_reports]
    flood_clusters = clusters.find_clusters(complaint_locations, complaint_counts)
    flood_outlines = clusters.outline_clusters(complaint_locations, flood_clusters)

    lot_locations = [(latitude, longitude) for latitude, longitude, _ in blighted_lots]
    blight_clusters = clusters.find_clusters(lot_locations)
    blight_outlines = clusters.outline_clusters(lot_locations, blight_clusters)

    # Bioretention goes in or shortly uphill of either kind of flood risk area.
    flood_areas = {'drainage report cluster': clusters.outlines_to_mask(flood_outlines),
                   'FEMA flood zone': clusters.outlines_to_mask(
                       public_layers.load_layer('flood_zones')[0])}
    flow_results = flow.trace_lots(blighted_lots, flood_areas)
    lot_shapes = parcels.merged_shapes(lot_parcels, parcel_layer)
    drainage_areas = flow.drainage_areas(lot_shapes, runoff.coefficient_grid(parcel_layer))
    for parcel, result in zip(lot_parcels, flow_results):
        parcel_id = parcel['parcel_f']
        area, effective_area = drainage_areas[parcel_id]
        lot_area = lot_shapes[parcel_id].area
        result.update(drainage_area_m2=round(area), drainage_ratio=round(area / lot_area, 3),
                      effective_drainage_area_m2=round(effective_area),
                      effective_drainage_ratio=round(effective_area / lot_area, 3))
    flow.write_lot_flow_csv(blighted_lots, flow_results)
    inside_count = sum(bool(result['inside']) for result in flow_results)
    uphill_count = sum(bool(result['drains_into']) for result in flow_results)
    print(f'{inside_count + uphill_count} blighted lots are in or uphill of a flood risk area: '
          f'{inside_count} inside one, {uphill_count} draining into one '
          f'within {MAX_FLOW_DISTANCE_M} m')
    for name in flood_areas:
        print(f"  {name}: {sum(name in result['inside'] for result in flow_results)} inside, "
              f"{sum(name in result['drains_into'] for result in flow_results)} draining into one")
    bioretention = [suits_bioretention(result) for result in flow_results]
    print(f'Bioretention suits {sum(bioretention)} of them; the other '
          f'{inside_count + uphill_count - sum(bioretention)} are outside a FEMA flood zone and have an '
          f'effective drainage area under {MIN_EFFECTIVE_DRAINAGE_RATIO} times the lot')
    lot_brownfields = brownfields.classify(blighted_lots, lot_parcels)
    brownfields.write_lot_brownfields_csv(blighted_lots, lot_parcels, lot_brownfields)
    tiers = [brownfield['tier'] for brownfield in lot_brownfields]
    print(f"Brownfields among blighted lots: {tiers.count('confirmed')} confirmed, "
          f"{tiers.count('likely')} likely, "
          f"{tiers.count('possible')} possible")
    lot_sqft = np.array([lot_shapes[parcel['parcel_f']].area for parcel in lot_parcels]
                        ) * parcels.SQUARE_FEET_PER_SQUARE_METER
    priority_parks, housing_lots, pocket_parks, housing_problems = parks.suggest_uses(
        blighted_lots, lot_parcels, lot_sqft,
        bioretention, parcel_layer)
    lot_uses = suggested_uses(lot_parcels, lot_sqft, flow_results, priority_parks, housing_lots,
                              pocket_parks, housing_problems, lot_brownfields)
    return SimpleNamespace(
        lots=blighted_lots, parcels=lot_parcels, sqft=lot_sqft, flow=flow_results,
        brownfields=lot_brownfields, uses=lot_uses, housing_problems=housing_problems,
        priority_parks=priority_parks, housing_lots=housing_lots, pocket_parks=pocket_parks,
        drainage_reports=drainage_reports, complaint_counts=complaint_counts,
        flood_clusters=flood_clusters, flood_outlines=flood_outlines,
        blight_clusters=blight_clusters, blight_outlines=blight_outlines)


def main():
    """Build the Jackson map."""
    results = analyze()
    lot_popups = [lot_details(*details) for details in zip(
        results.lots, results.parcels, results.brownfields, results.sqft, results.flow, results.uses)]

    jackson_coords = [32.2988, -90.1848]
    m = folium.Map(location=jackson_coords, zoom_start=12, tiles=None, prefer_canvas=True)
    folium.TileLayer('OpenStreetMap', control=False).add_to(m)
    add_flood_zone_layer(m)
    flood_details = [{'complaints': sum(results.complaint_counts[index] for index in cluster),
                      'addresses': len(cluster)} for cluster in results.flood_clusters]
    add_cluster_layer(m, clusters.outlines_to_geojson(results.flood_outlines, flood_details),
                      'Drainage Report Cluster', BLUE,
                      {'complaints': 'Drainage complaints', 'addresses': 'Addresses'})
    blight_details = [{'lots': len(cluster)} for cluster in results.blight_clusters]
    add_cluster_layer(m, clusters.outlines_to_geojson(results.blight_outlines, blight_details),
                      'Blighted Lot Cluster', GRAY, {'lots': 'Blighted lots'}, show=False)
    # Brownfield flags are screening, not a use, so they don't designate a lot.
    undesignated = [index for index, (use, _) in enumerate(results.uses) if use is None]
    print(f'{len(undesignated)} blighted lots have no reuse recommendation')
    add_point_layer(m, 'Undesignated Blighted Lot', [
        (*results.lots[index][:2], lot_popups[index]) for index in undesignated], dot(LIGHT_GRAY))
    for use, label, growing_note, color in [
            ('Outdoor agriculture', 'Outdoor Agriculture Suggested', outdoor_growing_note, PINK),
            ('Indoor agriculture', 'Indoor Agriculture Suggested', indoor_growing_note, PURPLE)]:
        chosen = [index for index, (lot_use, _) in enumerate(results.uses) if lot_use == use]
        print(f'{use} suggested for {len(chosen)} blighted lots')
        add_point_layer(m, label, [
            (*results.lots[index][:2],
             {**lot_popups[index],
              'Before growing': growing_note(results.parcels[index], results.brownfields[index])})
            for index in chosen], dot(color))
    add_point_layer(m, 'Drainage Report', [
        (latitude, longitude, {'Address': row['Address'], 'Complaints': row['Total_Complaints']})
        for latitude, longitude, row in results.drainage_reports], dot(NAVY, radius=3), show=False)
    add_bioretention_layers(m, results.lots, lot_popups, results.uses, results.flow, results.brownfields)
    add_park_and_housing_layers(m, results.lots, lot_popups, results.flow, results.brownfields,
                                results.priority_parks, results.housing_lots, results.pocket_parks)
    add_brownfield_layers(m, results.lots, lot_popups, results.brownfields)
    for place_type, (label, color, icon, show) in PLACE_LAYERS.items():
        add_point_layer(m, label, [
            (latitude, longitude, {'Name': row['name'], 'Type': label})
            for latitude, longitude, row in places.load_places(place_type) if row['name']],
            pin(color, icon, existing=True), show)
    legend.add_legend(
        m, legend_categories(),
        under_dots=['Flow Path', *(label for label, _, _ in reversed(BROWNFIELD_RINGS)),
                    'Drainage Report Cluster', 'Blighted Lot Cluster', 'FEMA Flood Zone'])
    search.add_search(m, skip_layers=[label for label, _, _ in BROWNFIELD_RINGS])
    about.add_about(m)
    m.save(BASE_DIR / 'map.html')


if __name__ == '__main__':
    main()

"""Build map.html: drainage reports, blighted lots, their clusters, suggested uses for lots,
possible brownfields, and schools, parks, and community gardens."""
import json
from html import escape
from pathlib import Path

import folium
import numpy as np
import shapely

import brownfields
import clusters
import flow
import parcels
import parks
import places
import public_layers
import study_area
from points import load_points
from settings import MAX_FLOW_DISTANCE_M, MIN_HOUSING_LOT_SQFT

BASE_DIR = Path(__file__).resolve().parent

BLIGHT_SOURCE = {'filename': 'jackson-blight-all-wards-all.csv', 'encoding': 'utf-8-sig',
                 'latitude_column': 'Latitude', 'longitude_column': 'Longitude'}
DRAINAGE_SOURCE = {'filename': 'JacksonDrainage.csv', 'address_column': 'Address'}

# Marker colors. Hue says the theme: blue for water, green for parks, orange for
# housing, pink and purple for agriculture, red for contamination, gray for lots with no recommendation.
# Solid markers are recommendations; white pins with a colored outline are places that exist today;
# rings flag a possible brownfield without hiding the lot's suggested use. The dot
# colors (blue, orange, green, pink, purple) and the solid pin colors (green, blue) each pass a
# color-blind check for markers that can sit side by side; anything else differs by shape.
BLUE = '#257de0'
LIGHT_BLUE = '#84b9f3'  # FEMA flood zones: paler, with a dashed edge, under everything else
NAVY = '#0e3d7e'  # drainage reports: darker and smaller than the bioretention dots
FLOW_BLUE = '#1757ac'
GREEN = '#007a14'
AQUA = '#00b894'  # community gardens
ORANGE = '#f47230'
PINK = '#ff7ad1'  # outdoor agriculture
PURPLE = '#9a00a8'  # indoor agriculture
RED = '#ec4647'
GRAY = '#666666'
LIGHT_GRAY = '#8a8a8a'  # undesignated lots: lighter, so the purple dots stand out from them

# Brownfield rings: (layer name, tier, color), weakest sign first. The confirmed ring is a deeper
# red than RED so it stays distinct from the orange one.
BROWNFIELD_RINGS = [('Possible Brownfield', 'possible', '#f2c200'),
                    ('Likely Brownfield', 'likely', '#f07a13'),
                    ('Confirmed Brownfield', 'confirmed', '#b3001b')]

# FEMA zone -> what it means, for hover text. Both are the "100-year" floodplain.
FLOOD_ZONE_MEANINGS = {
    'AE': '1% chance of flooding each year (100-year floodplain), with a set flood height',
    'A': '1% chance of flooding each year (100-year floodplain), flood height not set'}
# Flood zone outlines are simplified to within this many meters, to keep map.html small.
FLOOD_ZONE_SIMPLIFY_M = 5

# OpenStreetMap place type -> (layer name, color, Font Awesome icon, shown when the map opens)
PLACE_LAYERS = {'schools': ('Schools', GRAY, 'school', False),
                'parks': ('Parks', GREEN, 'tree', False),
                'gardens': ('Community Gardens', AQUA, 'seedling', True)}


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
        icon_size=(26, 26), icon_anchor=(13, tip)))


def add_point_layer(map_object, label, points, marker, show=True):
    """Add a layer with one marker per point. Each popup lists the point's details.

    points: list of (latitude, longitude, details), where details is a dict such as
    {'Address': ..., 'Parcel': ...}. All points in a layer must share the same keys.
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
        popup=folium.GeoJsonPopup(fields=list(points[0][2])),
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
        name='FEMA Flood Zones', show=False,
        style_function=lambda feature: {'color': FLOW_BLUE, 'weight': 1, 'dashArray': '4 3',
                                        'fillColor': LIGHT_BLUE, 'fillOpacity': 0.3},
        tooltip=folium.GeoJsonTooltip(fields=['zone', 'meaning'], aliases=['FEMA flood zone', 'Means']),
    ).add_to(map_object)


def bioretention_reason(result):
    """Explain why a lot is suggested for bioretention, or return None if it isn't."""
    if result['inside']:
        return f"The lot is inside a {' and a '.join(result['inside'])}"
    if result['drains_into']:
        return (f"Water from the lot flows {result['flow_distance_m']} m downhill into a "
                f"{' and a '.join(result['drains_into'])}, dropping {result['elevation_drop_m']} m")
    return None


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

    A lot gets one use, in this order: priority park site, bioretention, housing,
    pocket park, outdoor or indoor agriculture (see agriculture_use). The other arguments come
    from flow.trace_lots, parks.suggest_uses, and brownfields.classify.
    """
    # A parcel can have more than one blight case; a priority park site covers all of them.
    parks_by_parcel = {lot_parcels[park['index']]['parcel_f']: park for park in priority_parks}
    housing, pocket = set(housing_lots), set(pocket_parks)
    uses = []
    for index, (parcel, sqft, result, brownfield) in enumerate(
            zip(lot_parcels, lot_sqft, flow_results, lot_brownfields)):
        park = parks_by_parcel.get(parcel['parcel_f'])
        water = bioretention_reason(result)
        if park:
            why = (f"Ranked {park['rank']} of {len(priority_parks)} park sites: puts "
                   f"{park['residents']:,} more residents within a 10 minute walk of a park, "
                   'with no building to tear down.')
            if park['bioretention']:
                uses.append(('Park with bioretention', f'{why} {water}, so include bioretention.'))
            else:
                uses.append(('Park', why))
        elif water:
            uses.append(('Bioretention', f'{water}.'))
        elif index in housing:
            uses.append(('Housing', f"Zoned for homes, {sqft:,.0f} sq ft, not in or uphill of a "
                         'flood risk area, gently sloped, and within a 10 minute walk of a park.'))
        elif index in pocket:
            uses.append(('Pocket park', f'Passes every housing check, but at {sqft:,.0f} sq ft it is '
                         f'under the {MIN_HOUSING_LOT_SQFT:,} sq ft minimum for a house.'))
        else:
            why_not = (f'Not in or within {MAX_FLOW_DISTANCE_M} m uphill of a flood risk area, and not '
                       f"suited to housing because {' and '.join(housing_problems[index])}.")
            agriculture = agriculture_use(parcel, brownfield)
            if agriculture:
                use, why = agriculture
                uses.append((use, f'{why} {why_not}'))
            else:
                uses.append((None, f"{why_not} Its zoning doesn't list agriculture or a "
                             'commercial use that could cover growing food indoors.'))
    return uses


def lot_details(lot, parcel, brownfield, sqft):
    """Popup details shared by every blighted lot layer.

    lot, parcel: one pair from parcels.match_to_parcels.
    brownfield: the lot's result from brownfields.classify.
    sqft: the lot's area in square feet, from parcels.area_sqft.
    """
    row = lot[2]
    return {'Address': row['Address'], 'Parcel': parcel['parcel_f'],
            'Zoning': parcel['zoneclass'].strip() or 'Not recorded',
            'Lot size': f'{sqft:,.0f} sq ft',
            'Blight case': row['Action Type'],
            'Building on record': 'Yes' if parcel['bm_bld_typ'].strip() else 'No',
            'Brownfield': brownfields.label(brownfield),
            'Brownfield reason': brownfield['reason']}


def liner_note(brownfield):
    """Whether bioretention on a lot needs an impermeable liner to keep pollution out of groundwater."""
    return {'confirmed': 'Use an impermeable liner (confirmed brownfield)',
            'likely': 'Use an impermeable liner (likely brownfield)',
            'possible': 'Test the soil; use an impermeable liner if contaminated'
            }.get(brownfield['tier'], 'Not indicated by records')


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


def add_bioretention_layers(map_object, lots, lot_popups, flow_results, lot_brownfields):
    """Mark lots inside or uphill of a flood risk area, and draw the uphill lots' flow paths.

    lot_popups: lot_details for each lot.
    """
    suggested = [index for index, result in enumerate(flow_results) if bioretention_reason(result)]

    paths = [{'type': 'Feature', 'properties': {},
              'geometry': {'type': 'LineString',
                           'coordinates': [[round(longitude, 6), round(latitude, 6)] for
                                           latitude, longitude in flow.path_to_latlon(flow_results[index]['path'])]}}
             for index in suggested if flow_results[index]['drains_into']]
    folium.GeoJson(
        {'type': 'FeatureCollection', 'features': paths},
        name='Flow Paths',
        style_function=lambda feature: {'color': FLOW_BLUE, 'weight': 3},
    ).add_to(map_object)

    add_point_layer(map_object, 'Bioretention Suggested', [
        (*lots[index][:2], {**lot_popups[index], 'Liner': liner_note(lot_brownfields[index])})
        for index in suggested], dot(BLUE))


def add_park_and_housing_layers(map_object, lots, lot_popups, lot_brownfields, priority_parks,
                                housing_lots, pocket_parks):
    """Mark priority park sites, with and without bioretention, lots for housing,
    and lots too small for housing that suit a pocket park."""
    add_point_layer(map_object, 'Housing Suggested', [
        (*lots[index][:2], lot_popups[index]) for index in housing_lots], dot(ORANGE))
    add_point_layer(map_object, 'Pocket Park Suggested', [
        (*lots[index][:2], lot_popups[index]) for index in pocket_parks], dot(GREEN))
    for label, bioretention, marker in [
            ('Park Suggested', False, pin(GREEN, 'star')),
            ('Park with Bioretention Suggested', True, pin(BLUE, 'droplet'))]:
        add_point_layer(map_object, label, [
            (*lots[park['index']][:2],
             {**lot_popups[park['index']],
              **({'Liner': liner_note(lot_brownfields[park['index']])} if bioretention else {})})
            for park in priority_parks if park['bioretention'] == bioretention], marker)


def add_brownfield_layers(map_object, lots, lot_popups, lot_brownfields):
    """Mark confirmed, likely, and possible brownfields among the lots, and the brownfields EPA
    has on record."""
    for label, tier, color in BROWNFIELD_RINGS:
        add_point_layer(map_object, label, [
            (*lot[:2], popup) for lot, popup, brownfield in zip(lots, lot_popups, lot_brownfields)
            if brownfield['tier'] == tier], ring(color), show=False)
    add_point_layer(map_object, 'EPA Reported Brownfield', [
        (latitude, longitude, {'Name': site['primary_name'], 'Address': site['location_address'],
                               'EPA record': site['facility_url']})
        for latitude, longitude, site in brownfields.load_epa_sites()],
        pin(RED, 'flag', existing=True), show=False)


def legend_html():
    """A legend in the map's lower left showing what each marker means, grouped by theme."""
    def swatch(style):
        return f'<span style="display:inline-block;box-sizing:border-box;{style}"></span>'

    def dot_swatch(color, size=10):
        return swatch(f'width:{size}px;height:{size}px;border-radius:50%;background:{color};'
                      'border:1px solid white;box-shadow:0 0 0 1px #c2c2c2')

    def pin_swatch(color, icon, existing=False):
        return f'<span style="display:inline-block;margin:2px 0 4px">{pin_html(color, icon, existing, 16)}</span>'

    area = swatch(f'width:14px;height:10px;background:{BLUE}59;border:1px solid {BLUE}')
    groups = {
        'Water': [(swatch(f'width:14px;height:10px;background:{LIGHT_BLUE}4d;'
                          f'border:1px dashed {FLOW_BLUE}'), 'FEMA Flood Zones'),
                  (area, 'Drainage Report Clusters'), (dot_swatch(NAVY, 8), 'Drainage Report'),
                  (swatch(f'width:16px;height:3px;background:{FLOW_BLUE}'), 'Flow Paths'),
                  (dot_swatch(BLUE), 'Bioretention Suggested')],
        'Parks': [(pin_swatch(GREEN, 'star'), 'Park Suggested'),
                  (pin_swatch(BLUE, 'droplet'), 'Park with Bioretention Suggested'),
                  (dot_swatch(GREEN), 'Pocket Park Suggested'),
                  (pin_swatch(GREEN, 'tree', True), 'Parks (existing)')],
        'Housing': [(dot_swatch(ORANGE), 'Housing Suggested')],
        'Agriculture': [(dot_swatch(PINK), 'Outdoor Agriculture Suggested'),
                        (dot_swatch(PURPLE), 'Indoor Agriculture Suggested')],
        'Brownfields': [*((swatch(f'width:14px;height:14px;box-sizing:border-box;border-radius:50%;'
                                  f'border:3px solid {color}'), label)
                          for label, _, color in BROWNFIELD_RINGS),
                        (pin_swatch(RED, 'flag', True), 'EPA Reported Brownfield')],
        'Other': [(dot_swatch(LIGHT_GRAY), 'Undesignated Blighted Lot'),
                  (swatch(f'width:14px;height:10px;background:{GRAY}59;border:1px solid {GRAY}'),
                   'Blighted Lot Clusters'),
                  (pin_swatch(GRAY, 'school', True), 'Schools (existing)')],
    }
    rows = ''.join(
        f'<div style="margin-top:6px;color:#666666;font-weight:600">{group}</div>'
        + ''.join(f'<div style="display:flex;align-items:center;gap:8px;margin-top:3px">'
                  f'<span style="width:18px;display:flex;justify-content:center">{mark}</span>'
                  f'{label}</div>' for mark, label in items)
        for group, items in groups.items())
    return ('<details open style="position:fixed;bottom:24px;left:10px;z-index:1000;background:white;'
            'padding:8px 12px;border-radius:6px;box-shadow:0 1px 5px rgba(0,0,0,0.4);'
            'font:12px system-ui,-apple-system,sans-serif;color:#191919;max-height:70vh;overflow:auto">'
            '<summary style="cursor:pointer;font-weight:600">Legend</summary>'
            f'{rows}<div style="margin-top:8px;color:#666666">Solid: recommended. Outlined pin: exists today.'
            '<br>Ring: possible contamination, whatever the use.'
            '</div></details>'
            '<style>.map-pin{background:none;border:none}</style>')


def main():
    """Build the Jackson map."""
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
    flow.write_lot_flow_csv(blighted_lots, flow_results)
    inside_count = sum(bool(result['inside']) for result in flow_results)
    uphill_count = sum(bool(result['drains_into']) for result in flow_results)
    print(f'Bioretention suggested for {inside_count + uphill_count} blighted lots: '
          f'{inside_count} inside a flood risk area, {uphill_count} draining into one '
          f'within {MAX_FLOW_DISTANCE_M} m')
    for name in flood_areas:
        print(f"  {name}: {sum(name in result['inside'] for result in flow_results)} inside, "
              f"{sum(name in result['drains_into'] for result in flow_results)} draining into one")
    lot_brownfields = brownfields.classify(blighted_lots, lot_parcels)
    brownfields.write_lot_brownfields_csv(blighted_lots, lot_parcels, lot_brownfields)
    tiers = [brownfield['tier'] for brownfield in lot_brownfields]
    print(f"Brownfields among blighted lots: {tiers.count('confirmed')} confirmed, "
          f"{tiers.count('likely')} likely, "
          f"{tiers.count('possible')} possible")
    lot_sqft = parcels.area_sqft(lot_parcels, parcel_layer)
    priority_parks, housing_lots, pocket_parks, housing_problems = parks.suggest_uses(
        blighted_lots, lot_parcels, lot_sqft,
        [bioretention_reason(result) is not None for result in flow_results], parcel_layer)
    lot_uses = suggested_uses(lot_parcels, lot_sqft, flow_results, priority_parks, housing_lots,
                              pocket_parks, housing_problems, lot_brownfields)
    # Every popup leads with the lot's suggested use and why, then the lot's details.
    lot_popups = [{'Suggested use': use or 'None yet', 'Why': why, **lot_details(*details)}
                  for (use, why), details in zip(lot_uses, zip(blighted_lots, lot_parcels,
                                                               lot_brownfields, lot_sqft))]

    jackson_coords = [32.2988, -90.1848]
    m = folium.Map(location=jackson_coords, zoom_start=12, tiles=None, prefer_canvas=True)
    folium.TileLayer('OpenStreetMap', control=False).add_to(m)
    add_flood_zone_layer(m)
    flood_details = [{'complaints': sum(complaint_counts[index] for index in cluster),
                      'addresses': len(cluster)} for cluster in flood_clusters]
    add_cluster_layer(m, clusters.outlines_to_geojson(flood_outlines, flood_details),
                      'Drainage Report Clusters', BLUE,
                      {'complaints': 'Drainage complaints', 'addresses': 'Addresses'})
    blight_details = [{'lots': len(cluster)} for cluster in blight_clusters]
    add_cluster_layer(m, clusters.outlines_to_geojson(blight_outlines, blight_details),
                      'Blighted Lot Clusters', GRAY, {'lots': 'Blighted lots'}, show=False)
    # Brownfield flags are screening, not a use, so they don't designate a lot.
    undesignated = [index for index, (use, _) in enumerate(lot_uses) if use is None]
    print(f'{len(undesignated)} blighted lots have no reuse recommendation')
    add_point_layer(m, 'Undesignated Blighted Lot', [
        (*blighted_lots[index][:2], lot_popups[index]) for index in undesignated], dot(LIGHT_GRAY))
    for use, label, growing_note, color in [
            ('Outdoor agriculture', 'Outdoor Agriculture Suggested', outdoor_growing_note, PINK),
            ('Indoor agriculture', 'Indoor Agriculture Suggested', indoor_growing_note, PURPLE)]:
        chosen = [index for index, (lot_use, _) in enumerate(lot_uses) if lot_use == use]
        print(f'{use} suggested for {len(chosen)} blighted lots')
        add_point_layer(m, label, [
            (*blighted_lots[index][:2],
             {**lot_popups[index],
              'Before growing': growing_note(lot_parcels[index], lot_brownfields[index])})
            for index in chosen], dot(color))
    add_point_layer(m, 'Drainage Report', [
        (latitude, longitude, {'Address': row['Address'], 'Complaints': row['Total_Complaints']})
        for latitude, longitude, row in drainage_reports], dot(NAVY, radius=3), show=False)
    add_bioretention_layers(m, blighted_lots, lot_popups, flow_results, lot_brownfields)
    add_park_and_housing_layers(m, blighted_lots, lot_popups, lot_brownfields, priority_parks,
                                housing_lots, pocket_parks)
    add_brownfield_layers(m, blighted_lots, lot_popups, lot_brownfields)
    for place_type, (label, color, icon, show) in PLACE_LAYERS.items():
        add_point_layer(m, label, [
            (latitude, longitude, {'Name': row['name']})
            for latitude, longitude, row in places.load_places(place_type) if row['name']],
            pin(color, icon, existing=True), show)
    layer_control = folium.LayerControl(collapsed=False).add_to(m)
    m.get_root().html.add_child(folium.Element(legend_html()))
    # A layer turned on later draws on top, so put the brownfield rings and then the shaded
    # areas back under the dots, whatever order they were turned on in. The last name ends up lowest.
    under_dots = [label for label, _, _ in reversed(BROWNFIELD_RINGS)] + [
        'Drainage Report Clusters', 'Blighted Lot Clusters', 'FEMA Flood Zones']
    m.get_root().script.add_child(folium.Element(
        f"window.addEventListener('load', () => {m.get_name()}.on('overlayadd', () => "
        f"{json.dumps(under_dots)}.forEach(name => {{ "
        f"const layer = {layer_control.get_name()}_layers.overlays[name]; "
        f"if (layer && {m.get_name()}.hasLayer(layer)) layer.bringToBack(); }})));"))
    m.save(BASE_DIR / 'map.html')


if __name__ == '__main__':
    main()

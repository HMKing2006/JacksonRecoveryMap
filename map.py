"""Build map.html: drainage reports, blighted lots, their clusters, suggested uses for lots,
possible brownfields, and schools, parks, and community gardens."""
from html import escape
from pathlib import Path

import folium

import brownfields
import clusters
import flow
import parcels
import parks
import places
import public_layers
from points import load_points
from settings import MAX_FLOW_DISTANCE_M

BASE_DIR = Path(__file__).resolve().parent

BLIGHT_SOURCE = {'filename': 'jackson-blight-all-wards-all.csv', 'encoding': 'utf-8-sig',
                 'latitude_column': 'Latitude', 'longitude_column': 'Longitude'}
DRAINAGE_SOURCE = {'filename': 'JacksonDrainage.csv', 'address_column': 'Address'}

# OpenStreetMap place type -> (layer name, pin color, Font Awesome icon)
PLACE_LAYERS = {'schools': ('Schools', 'purple', 'school'),
                'parks': ('Parks', 'darkgreen', 'tree'),
                'gardens': ('Community Gardens', 'lightgreen', 'seedling')}


def dot(color):
    """A small dot drawn on the map canvas; stays fast with thousands of points."""
    return folium.CircleMarker(radius=4, color='white', weight=1,
                               fill=True, fill_color=color, fill_opacity=0.9)


def pin(color, icon):
    """A pin with a Font Awesome icon; each is its own page element, so use for small layers."""
    return folium.Marker(icon=folium.Icon(color=color, icon=icon, prefix='fa'))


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


def add_cluster_layer(map_object, geojson, label, color, tooltip_fields):
    """Add a layer of shaded cluster polygons.

    tooltip_fields maps each GeoJSON property to show on hover to its display name.
    """
    folium.GeoJson(
        geojson,
        name=label,
        style_function=lambda feature: {'color': color, 'weight': 1,
                                        'fillColor': color, 'fillOpacity': 0.35},
        tooltip=folium.GeoJsonTooltip(fields=list(tooltip_fields),
                                      aliases=list(tooltip_fields.values())),
    ).add_to(map_object)


def bioretention_reason(result):
    """Explain why a lot is suggested for bioretention, or return None if it isn't."""
    if result['inside_flood_cluster']:
        return 'Inside a drainage report cluster'
    if result['drains_to_flood_cluster']:
        return (f"Water flows {result['flow_distance_m']} m downhill into a drainage report "
                f"cluster, dropping {result['elevation_drop_m']} m")
    return None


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
    return {'likely': 'Use an impermeable liner (likely brownfield)',
            'possible': 'Test the soil; use an impermeable liner if contaminated'
            }.get(brownfield['tier'], 'Not indicated by records')


def add_bioretention_layers(map_object, lots, lot_popups, flow_results, lot_brownfields):
    """Mark lots inside or uphill of a drainage report cluster, and draw the uphill lots' flow paths.

    lot_popups: lot_details for each lot.
    """
    suggested = [index for index, result in enumerate(flow_results) if bioretention_reason(result)]

    paths = [{'type': 'Feature', 'properties': {},
              'geometry': {'type': 'LineString',
                           'coordinates': [[round(longitude, 6), round(latitude, 6)] for
                                           latitude, longitude in flow.path_to_latlon(flow_results[index]['path'])]}}
             for index in suggested if flow_results[index]['drains_to_flood_cluster']]
    folium.GeoJson(
        {'type': 'FeatureCollection', 'features': paths},
        name='Flow Paths', show=False,
        style_function=lambda feature: {'color': '#1d4ed8', 'weight': 3},
    ).add_to(map_object)

    add_point_layer(map_object, 'Bioretention Suggested', [
        (*lots[index][:2], {**lot_popups[index], 'Reason': bioretention_reason(flow_results[index]),
                            'Liner': liner_note(lot_brownfields[index])})
        for index in suggested], dot('#00e676'))


def add_park_and_housing_layers(map_object, lots, lot_popups, lot_brownfields, priority_parks,
                                housing_lots, pocket_parks):
    """Mark priority park sites, with and without a rain garden, lots for housing or a park,
    and lots too small for housing that suit a pocket park."""
    add_point_layer(map_object, 'Housing or Park Suggested', [
        (*lots[index][:2], lot_popups[index]) for index in housing_lots], dot('#db2777'))
    add_point_layer(map_object, 'Pocket Park Suggested', [
        (*lots[index][:2], lot_popups[index]) for index in pocket_parks], dot('#0d9488'))
    for label, rain_garden, marker in [
            ('Priority Park Site', False, pin('orange', 'star')),
            ('Priority Park Site with Rain Garden', True, pin('blue', 'droplet'))]:
        add_point_layer(map_object, label, [
            (*lots[park['index']][:2],
             {'Priority': f"{park['rank']} of {len(priority_parks)}",
              'Residents newly within a 5 minute walk': park['residents'],
              **lot_popups[park['index']],
              **({'Liner': liner_note(lot_brownfields[park['index']])} if rain_garden else {})})
            for park in priority_parks if park['rain_garden'] == rain_garden], marker)


def add_brownfield_layers(map_object, lots, lot_popups, lot_brownfields):
    """Mark likely and possible brownfields among the lots, and the brownfields EPA has on record."""
    for label, tier, marker, show in [
            ('Likely Brownfield', 'likely', pin('darkred', 'industry'), True),
            ('Possible Brownfield', 'possible', dot('#a16207'), False)]:
        add_point_layer(map_object, label, [
            (*lot[:2], popup) for lot, popup, brownfield in zip(lots, lot_popups, lot_brownfields)
            if brownfield['tier'] == tier], marker, show)
    add_point_layer(map_object, 'EPA Reported Brownfield', [
        (latitude, longitude, {'Name': site['primary_name'], 'Address': site['location_address'],
                               'EPA record': site['facility_url']})
        for latitude, longitude, site in brownfields.load_epa_sites()], pin('black', 'flag'))


def undesignated_lots(lot_parcels, flow_results, priority_parks, housing_lots, pocket_parks):
    """Return indexes of lots with no reuse recommendation: not bioretention, a priority park,
    housing or a park, or a pocket park. Brownfield flags are screening, not a reuse."""
    designated = ({index for index, result in enumerate(flow_results) if bioretention_reason(result)}
                  | set(housing_lots) | set(pocket_parks))
    # A parcel can have more than one blight case; a priority park site covers all of them.
    park_ids = {lot_parcels[park['index']]['parcel_f'] for park in priority_parks}
    return [index for index, parcel in enumerate(lot_parcels)
            if index not in designated and parcel['parcel_f'] not in park_ids]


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

    flood_mask = clusters.outlines_to_mask(flood_outlines)
    flow_results = flow.trace_lots(blighted_lots, flood_mask)
    flow.write_lot_flow_csv(blighted_lots, flow_results)
    inside_count = sum(result['inside_flood_cluster'] for result in flow_results)
    uphill_count = sum(result['drains_to_flood_cluster'] for result in flow_results)
    print(f'Bioretention suggested for {inside_count + uphill_count} blighted lots: '
          f'{inside_count} inside a drainage report cluster, {uphill_count} draining into one '
          f'within {MAX_FLOW_DISTANCE_M} m')
    lot_brownfields = brownfields.classify(blighted_lots, lot_parcels)
    brownfields.write_lot_brownfields_csv(blighted_lots, lot_parcels, lot_brownfields)
    tiers = [brownfield['tier'] for brownfield in lot_brownfields]
    print(f"Brownfields among blighted lots: {tiers.count('likely')} likely, "
          f"{tiers.count('possible')} possible")
    lot_sqft = parcels.area_sqft(lot_parcels, parcel_layer)
    priority_parks, housing_lots, pocket_parks = parks.suggest_uses(
        blighted_lots, lot_parcels, lot_sqft,
        [bioretention_reason(result) is not None for result in flow_results], parcel_layer)
    lot_popups = [lot_details(*details) for details in
                  zip(blighted_lots, lot_parcels, lot_brownfields, lot_sqft)]

    jackson_coords = [32.2988, -90.1848]
    m = folium.Map(location=jackson_coords, zoom_start=12, tiles=None, prefer_canvas=True)
    folium.TileLayer('OpenStreetMap', control=False).add_to(m)
    flood_details = [{'complaints': sum(complaint_counts[index] for index in cluster),
                      'addresses': len(cluster)} for cluster in flood_clusters]
    add_cluster_layer(m, clusters.outlines_to_geojson(flood_outlines, flood_details),
                      'Drainage Report Clusters', '#2563eb',
                      {'complaints': 'Drainage complaints', 'addresses': 'Addresses'})
    blight_details = [{'lots': len(cluster)} for cluster in blight_clusters]
    add_cluster_layer(m, clusters.outlines_to_geojson(blight_outlines, blight_details),
                      'Blighted Lot Clusters', '#ea580c', {'lots': 'Blighted lots'})
    undesignated = undesignated_lots(lot_parcels, flow_results, priority_parks, housing_lots,
                                     pocket_parks)
    print(f'{len(undesignated)} blighted lots have no reuse recommendation')
    add_point_layer(m, 'Undesignated Blighted Lot', [
        (*blighted_lots[index][:2], lot_popups[index]) for index in undesignated], dot('#6b7280'))
    add_point_layer(m, 'Drainage Report', [
        (latitude, longitude, {'Address': row['Address'], 'Complaints': row['Total_Complaints']})
        for latitude, longitude, row in drainage_reports], dot('#1e3a8a'))
    add_bioretention_layers(m, blighted_lots, lot_popups, flow_results, lot_brownfields)
    add_park_and_housing_layers(m, blighted_lots, lot_popups, lot_brownfields, priority_parks,
                                housing_lots, pocket_parks)
    add_brownfield_layers(m, blighted_lots, lot_popups, lot_brownfields)
    for place_type, (label, color, icon) in PLACE_LAYERS.items():
        add_point_layer(m, label, [
            (latitude, longitude, {'Name': row['name']})
            for latitude, longitude, row in places.load_places(place_type) if row['name']],
            pin(color, icon))
    folium.LayerControl(collapsed=False).add_to(m)
    m.save(BASE_DIR / 'map.html')


if __name__ == '__main__':
    main()

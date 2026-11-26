"""Build map.html: drainage complaints, blighted lots, their clusters, and lots suggested for bioretention."""
from html import escape
from pathlib import Path

import folium

import clusters
import flow
from points import load_points
from settings import MAX_FLOW_DISTANCE_M

BASE_DIR = Path(__file__).resolve().parent

BLIGHT_SOURCE = {'filename': 'jackson-blight-all-wards-all.csv', 'address_column': 'Address',
                 'latitude_column': 'Latitude', 'longitude_column': 'Longitude',
                 'encoding': 'utf-8-sig'}
DRAINAGE_SOURCE = {'filename': 'JacksonDrainage.csv', 'address_column': 'Address'}


def add_point_layer(map_object, label, points, color):
    """Add a layer of colored dots. Each popup lists the point's details.

    points: list of (latitude, longitude, details), where details is a dict such as
    {'Address': ..., 'Parcel': ...}. All points in a layer must share the same keys.

    The dots are one GeoJSON layer drawn on a canvas, which stays fast with thousands of
    points; separate folium.Marker pins each add their own page element and make the map lag.
    """
    features = [{'type': 'Feature',
                 'geometry': {'type': 'Point',
                              'coordinates': [round(longitude, 6), round(latitude, 6)]},
                 'properties': {key: escape(str(value)) for key, value in details.items()}}
                for latitude, longitude, details in points]
    folium.GeoJson(
        {'type': 'FeatureCollection', 'features': features},
        name=label,
        marker=folium.CircleMarker(radius=4, fill=True),
        style_function=lambda feature: {'color': 'white', 'weight': 1,
                                        'fillColor': color, 'fillOpacity': 0.9},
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


def add_bioretention_layers(map_object, lots, flow_results):
    """Mark lots inside or uphill of a drainage report cluster, and draw the uphill lots' flow paths."""
    suggested = [(lot, result) for lot, result in zip(lots, flow_results)
                 if bioretention_reason(result)]

    paths = [{'type': 'Feature', 'properties': {},
              'geometry': {'type': 'LineString',
                           'coordinates': [[round(longitude, 6), round(latitude, 6)] for
                                           latitude, longitude in flow.path_to_latlon(result['path'])]}}
             for _, result in suggested if result['drains_to_flood_cluster']]
    folium.GeoJson(
        {'type': 'FeatureCollection', 'features': paths},
        name='Flow Paths', show=False,
        style_function=lambda feature: {'color': '#1d4ed8', 'weight': 3},
    ).add_to(map_object)

    add_point_layer(map_object, 'Bioretention Suggested', [
        (latitude, longitude, {'Address': row['Address'], 'Parcel': row['Parcel'],
                               'Reason': bioretention_reason(result)})
        for (latitude, longitude, row), result in suggested], '#00e676')


def main():
    """Build the Jackson map."""
    blighted_lots = load_points(**BLIGHT_SOURCE)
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
    add_point_layer(m, 'Blighted Lot', [
        (latitude, longitude, {'Address': row['Address'], 'Parcel': row['Parcel']})
        for latitude, longitude, row in blighted_lots], '#6b7280')
    add_point_layer(m, 'Drainage Report', [
        (latitude, longitude, {'Address': row['Address'], 'Complaints': row['Total_Complaints']})
        for latitude, longitude, row in drainage_reports], '#1e3a8a')
    add_bioretention_layers(m, blighted_lots, flow_results)
    folium.LayerControl(collapsed=False).add_to(m)
    m.save(BASE_DIR / 'map.html')


if __name__ == '__main__':
    main()

from html import escape
from pathlib import Path

import folium

import clusters
import flow
from points import load_points
from settings import (BLIGHT_CLUSTER_MIN_LOTS, CLUSTER_RADIUS_M, FLOOD_CLUSTER_MIN_COMPLAINTS,
                      MAX_FLOW_DISTANCE_M)

BASE_DIR = Path(__file__).resolve().parent

BLIGHT_SOURCE = {'filename': 'jackson-blight-all-wards-all.csv', 'address_column': 'Address',
                 'latitude_column': 'Latitude', 'longitude_column': 'Longitude',
                 'encoding': 'utf-8-sig'}
DRAINAGE_SOURCE = {'filename': 'JacksonDrainage.csv', 'address_column': 'Address'}


def add_markers(map_object, points, address_column, color, label):
    """Add a layer with one colored marker per point."""
    layer = folium.FeatureGroup(name=label, show=True).add_to(map_object)
    for latitude, longitude, row in points:
        folium.Marker(
            [latitude, longitude],
            popup=escape(row[address_column]),
            tooltip=label,
            icon=folium.Icon(color=color),
        ).add_to(layer)


def add_cluster_layer(map_object, geojson, label, color, peak_description):
    """Add a layer of shaded cluster polygons with a tooltip showing each cluster's peak."""
    folium.GeoJson(
        geojson,
        name=label,
        style_function=lambda feature: {'color': color, 'weight': 1,
                                        'fillColor': color, 'fillOpacity': 0.35},
        tooltip=folium.GeoJsonTooltip(fields=['peak'], aliases=[peak_description]),
    ).add_to(map_object)


def add_uphill_lot_layers(map_object, lots, flow_results):
    """Mark lots whose water drains into a flood report cluster, and draw their flow paths."""
    markers = folium.FeatureGroup(name='Lots Uphill of Flood Clusters', show=True)
    paths = folium.FeatureGroup(name='Flow Paths', show=False)
    for (latitude, longitude, row), result in zip(lots, flow_results):
        if not result['drains_to_flood_cluster']:
            continue
        popup = (f"{escape(row['Address'])}<br>Parcel {escape(row['Parcel'])}<br>"
                 f"Water flows {result['flow_distance_m']} m downhill into a flood report "
                 f"cluster, dropping {result['elevation_drop_m']} m.")
        folium.Marker([latitude, longitude], popup=folium.Popup(popup, max_width=250),
                      tooltip='Uphill of flood cluster',
                      icon=folium.Icon(color='green')).add_to(markers)
        folium.PolyLine(flow.path_to_latlon(result['path']), color='#1d4ed8',
                        weight=3).add_to(paths)
    markers.add_to(map_object)
    paths.add_to(map_object)


def main():
    """Build the Jackson map."""
    blighted_lots = load_points(**BLIGHT_SOURCE)
    drainage_reports = load_points(**DRAINAGE_SOURCE)

    complaint_density = clusters.density_grid(
        [(latitude, longitude) for latitude, longitude, _ in drainage_reports],
        [int(row['Total_Complaints'] or 1) for _, _, row in drainage_reports])
    flood_clusters = clusters.cluster_mask(complaint_density, FLOOD_CLUSTER_MIN_COMPLAINTS)
    blight_density = clusters.density_grid(
        [(latitude, longitude) for latitude, longitude, _ in blighted_lots])
    blight_clusters = clusters.cluster_mask(blight_density, BLIGHT_CLUSTER_MIN_LOTS)

    flow_results = flow.trace_lots(blighted_lots, flood_clusters)
    flow.write_lot_flow_csv(blighted_lots, flow_results)
    uphill_count = sum(result['drains_to_flood_cluster'] for result in flow_results)
    print(f'{uphill_count} blighted lots drain into a flood report cluster '
          f'within {MAX_FLOW_DISTANCE_M} m')

    jackson_coords = [32.2988, -90.1848]
    m = folium.Map(location=jackson_coords, zoom_start=12, tiles=None)
    folium.TileLayer('OpenStreetMap', control=False).add_to(m)
    add_cluster_layer(m, clusters.mask_to_geojson(flood_clusters, complaint_density),
                      'Flood Report Clusters', '#2563eb',
                      f'Peak drainage complaints within {CLUSTER_RADIUS_M} m')
    add_cluster_layer(m, clusters.mask_to_geojson(blight_clusters, blight_density),
                      'Blighted Lot Clusters', '#ea580c',
                      f'Peak blighted lots within {CLUSTER_RADIUS_M} m')
    add_markers(m, blighted_lots, 'Address', 'gray', 'Blighted Lot')
    add_markers(m, drainage_reports, 'Address', 'blue', 'Drainage Report')
    add_uphill_lot_layers(m, blighted_lots, flow_results)
    folium.LayerControl(collapsed=False).add_to(m)
    m.save(BASE_DIR / 'map.html')


if __name__ == '__main__':
    main()

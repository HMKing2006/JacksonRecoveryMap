from html import escape
from pathlib import Path

import folium

from points import load_points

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


def main():
    """Build the Jackson map."""
    blighted_lots = load_points(**BLIGHT_SOURCE)
    drainage_reports = load_points(**DRAINAGE_SOURCE)

    jackson_coords = [32.2988, -90.1848]
    m = folium.Map(location=jackson_coords, zoom_start=12, tiles=None)
    folium.TileLayer('OpenStreetMap', control=False).add_to(m)
    add_markers(m, blighted_lots, 'Address', 'gray', 'Blighted Lot')
    add_markers(m, drainage_reports, 'Address', 'blue', 'Drainage Report')
    folium.LayerControl(collapsed=False).add_to(m)
    m.save(BASE_DIR / 'map.html')


if __name__ == '__main__':
    main()

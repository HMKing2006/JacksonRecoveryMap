import csv
import io
from html import escape
from pathlib import Path

import folium
import requests

BASE_DIR = Path(__file__).resolve().parent
# Add another dictionary here to display addresses from another CSV.
CSV_SOURCES = [
    {'filename': 'jackson-blight-all-wards-all.csv', 'address_column': 'Address',
     'latitude_column': 'Latitude', 'longitude_column': 'Longitude',
     'encoding': 'utf-8-sig', 'color': 'gray', 'label': 'Blighted Lot'},
    {'filename': 'JacksonDrainage.csv', 'address_column': 'Address', 'color': 'blue', 'label': 'Drainage Report'},
]


def read_addresses(csv_path, address_column, encoding='cp1252'):
    """Read a CSV's address column, keeping the first address when separated by |."""
    with csv_path.open(newline='', encoding=encoding) as source:
        return [(row[address_column] or '').split('|')[0].strip().lstrip('#').strip()
                for row in csv.DictReader(source)]


def geocode_addresses(addresses, cache_path, city='Jackson', state='MS'):
    """Return (address, latitude, longitude) tuples using cached Census lookups."""

    # Census accepts a whole CSV at once; keep its results for subsequent runs.
    batch = io.StringIO()
    writer = csv.writer(batch, lineterminator='\n')
    for index, address in enumerate(addresses):
        if address:
            writer.writerow([index, address, city, state, ''])
    request_file = cache_path.with_suffix('.input.csv')
    if not cache_path.exists() or not request_file.exists() or request_file.read_text() != batch.getvalue():
        response = requests.post(
            'https://geocoding.geo.census.gov/geocoder/locations/addressbatch',
            files={'addressFile': ('addresses.csv', batch.getvalue())},
            data={'benchmark': 'Public_AR_Current'}, timeout=300,
        )
        response.raise_for_status()
        cache_path.write_text(response.text)
        request_file.write_text(batch.getvalue())

    locations = []
    for result in csv.reader(io.StringIO(cache_path.read_text())):
        if len(result) > 5 and result[2] == 'Match':
            longitude, latitude = map(float, result[5].split(','))
            locations.append((addresses[int(result[0])], latitude, longitude))
    return locations


def add_markers(map_object, locations, color, label):
    """Add one colored marker for each geocoded address."""
    for address, latitude, longitude in locations:
        folium.Marker(
            [latitude, longitude],
            popup=escape(address),
            tooltip=label,
            icon=folium.Icon(color=color),
        ).add_to(map_object)


def add_csv_markers(map_object, filename, address_column, color,
                    city='Jackson', state='MS', encoding='cp1252', label=None,
                    latitude_column=None, longitude_column=None):
    """Plot supplied coordinates, or geocode addresses when coordinates are absent."""
    csv_path = BASE_DIR / 'data' / filename
    if latitude_column and longitude_column:
        with csv_path.open(newline='', encoding=encoding) as source:
            rows = list(csv.DictReader(source))
        addresses = [row[address_column] for row in rows]
        locations = [(row[address_column], float(row[latitude_column]),
                      float(row[longitude_column])) for row in rows
                     if row[latitude_column] and row[longitude_column]]
    else:
        addresses = read_addresses(csv_path, address_column, encoding)
        cache_path = csv_path.with_name(csv_path.stem + '_geocoded.csv')
        locations = geocode_addresses(addresses, cache_path, city, state)
    layer_name = label or csv_path.stem
    layer = folium.FeatureGroup(name=layer_name, show=True).add_to(map_object)
    add_markers(layer, locations, color, layer_name)
    print(f'{filename}: {len(locations)}/{len(addresses)} addresses mapped')


def main():
    """Build the Jackson map from the configured CSV sources."""
    jackson_coords = [32.2988, -90.1848]
    m = folium.Map(location=jackson_coords, zoom_start=12, tiles=None)
    folium.TileLayer('OpenStreetMap', control=False).add_to(m)
    for source in CSV_SOURCES:
        add_csv_markers(m, **source)
    folium.LayerControl(collapsed=False).add_to(m)
    m.save(BASE_DIR / 'map.html')


if __name__ == '__main__':
    main()

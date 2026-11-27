"""Load map points from the CSV files in data/, geocoding addresses when needed."""
import csv
import io
from pathlib import Path

import requests

import study_area

DATA_DIR = Path(__file__).resolve().parent / 'data'


def clean_address(address):
    """Keep the first address when several are separated by |, and drop a leading #."""
    return (address or '').split('|')[0].strip().lstrip('#').strip()


def geocode_addresses(addresses, cache_path, city='Jackson', state='MS'):
    """Return {index: (latitude, longitude)} for addresses, using cached Census lookups."""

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

    coordinates = {}
    for result in csv.reader(io.StringIO(cache_path.read_text())):
        if len(result) > 5 and result[2] == 'Match':
            longitude, latitude = map(float, result[5].split(','))
            coordinates[int(result[0])] = (latitude, longitude)
    return coordinates


def load_points(filename, address_column=None, encoding='cp1252',
                latitude_column=None, longitude_column=None):
    """Return (latitude, longitude, row) for each CSV row that lands inside the study area.

    Uses the CSV's own coordinates when latitude and longitude columns are given;
    otherwise geocodes the address column.
    """
    csv_path = DATA_DIR / filename
    with csv_path.open(newline='', encoding=encoding) as source:
        rows = list(csv.DictReader(source))

    if latitude_column and longitude_column:
        points = [(float(row[latitude_column]), float(row[longitude_column]), row)
                  for row in rows if row[latitude_column] and row[longitude_column]]
    else:
        addresses = [clean_address(row[address_column]) for row in rows]
        cache_path = csv_path.with_name(csv_path.stem + '_geocoded.csv')
        coordinates = geocode_addresses(addresses, cache_path)
        points = [(latitude, longitude, rows[index])
                  for index, (latitude, longitude) in coordinates.items()]

    inside = [point for point in points if study_area.contains(point[0], point[1])]
    print(f'{filename}: {len(inside)}/{len(rows)} rows mapped inside the study area')
    return inside

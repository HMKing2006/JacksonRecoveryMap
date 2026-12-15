"""Schools, houses of worship, parks, and community gardens from OpenStreetMap, cached as CSVs in data/.

Each place type is downloaded once with an Overpass query and saved to
data/osm_<type>.csv. Delete a file to download that type again. Park outlines are
saved separately, in data/osm_park_shapes.geojson.
"""
import csv
import json

import numpy as np
import requests
import shapely

import study_area
from points import DATA_DIR, load_points
from settings import STUDY_AREA_LATLON

# Public Overpass servers are often busy, so try each in turn.
OVERPASS_URLS = ['https://overpass-api.de/api/interpreter',
                 'https://overpass.kumi.systems/api/interpreter',
                 'https://overpass.private.coffee/api/interpreter']

# The OpenStreetMap tags that identify each place type.
PLACE_TAGS = {
    'schools': ['["amenity"="school"]'],
    'worship': ['["amenity"="place_of_worship"]'],
    'parks': ['["leisure"="park"]'],
    'gardens': ['["leisure"="garden"]["garden:type"="community"]', '["landuse"="allotments"]'],
}


def overpass_query(tag_filters, output='tags center'):
    """Overpass query for nodes, ways, and relations matching any filter.

    output: 'tags center' returns center points; 'geom' returns full outlines.
    """
    west, south, east, north = STUDY_AREA_LATLON
    bbox = f'({south},{west},{north},{east})'
    selections = ''.join(f'nwr{tags}{bbox};' for tags in tag_filters)
    return f'[out:json][timeout:120];({selections});out {output};'


def fetch_elements(query):
    """Run an Overpass query, trying each server until one answers."""
    for url in OVERPASS_URLS:
        try:
            response = requests.post(url, data={'data': query}, timeout=180,
                                     headers={'User-Agent': 'jackson-land-reuse-map'})
            response.raise_for_status()
            return response.json()['elements']
        except (requests.RequestException, ValueError) as error:
            print(f'{url} failed: {error}')
    raise RuntimeError('Every Overpass server failed. Try again later.')


def download_places(place_type, cache_path):
    """Save one place type's names and center points to a CSV."""
    print(f'Downloading {place_type} from OpenStreetMap')
    # Download before opening the file, so a failure doesn't leave an empty cache behind.
    elements = fetch_elements(overpass_query(PLACE_TAGS[place_type]))
    with cache_path.open('w', newline='', encoding='utf-8') as output:
        writer = csv.writer(output)
        writer.writerow(['name', 'latitude', 'longitude', 'osm_id'])
        for element in elements:
            center = element.get('center', element)  # ways and relations have a center; nodes don't
            writer.writerow([element.get('tags', {}).get('name', ''), center['lat'], center['lon'],
                             f"{element['type']}/{element['id']}"])


def load_places(place_type):
    """Return (latitude, longitude, row) for each place of a type, downloading it if not cached."""
    cache_path = DATA_DIR / f'osm_{place_type}.csv'
    if not cache_path.exists():
        download_places(place_type, cache_path)
    return load_points(cache_path.name, encoding='utf-8',
                       latitude_column='latitude', longitude_column='longitude')


def element_shape(element):
    """Return an OpenStreetMap element's outline in lat/long, or its point if it has no outline."""
    if element['type'] == 'node':
        return shapely.Point(element['lon'], element['lat'])
    # A way is one line; a relation is several lines that join into one or more outlines.
    lines = [element] if element['type'] == 'way' else [
        member for member in element['members'] if member['role'] == 'outer']
    outline = shapely.union_all([
        shapely.LineString([(corner['lon'], corner['lat']) for corner in line['geometry']])
        for line in lines if line.get('geometry')])
    return shapely.union_all(shapely.get_parts(shapely.polygonize([outline])))


def load_park_shapes():
    """Return the outlines of named parks in projected meters, downloading them if not cached."""
    cache_path = DATA_DIR / 'osm_park_shapes.geojson'
    if not cache_path.exists():
        print('Downloading park outlines from OpenStreetMap')
        features = [{'type': 'Feature', 'properties': {'name': element['tags']['name']},
                     'geometry': shapely.geometry.mapping(element_shape(element))}
                    for element in fetch_elements(overpass_query(PLACE_TAGS['parks'], 'geom'))
                    if element.get('tags', {}).get('name')]
        cache_path.write_text(json.dumps({'type': 'FeatureCollection', 'features': features}))
    shapes = np.array([shapely.geometry.shape(feature['geometry'])
                       for feature in json.loads(cache_path.read_text())['features']])
    return study_area.shapes_to_meters(shapes[~shapely.is_empty(shapes)])

"""Parcels, parks, streets, flood zones, Census blocks, and EPA brownfields from public map
servers, cached in data/.

Each layer is downloaded once and saved to data/<layer>.geojson. Delete a file to
download that layer again.
"""
import json

import numpy as np
import requests
import shapely

import study_area
from points import DATA_DIR
from settings import STUDY_AREA_LATLON

# The Central Mississippi Planning and Development District hosts the City of Jackson's layers.
JACKSON_URL = ('https://gis.cmpdd.org/server/rest/services/Hosted/'
               'City_of_Jackson_Feature_Layer/FeatureServer')
CENSUS_URL = ('https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/'
              'tigerWMS_Census2020/MapServer')
# Brownfields reported to EPA's Assessment, Cleanup and Redevelopment Exchange System (ACRES).
EPA_BROWNFIELDS_URL = 'https://geopub.epa.gov/arcgis/rest/services/EMEF/efpoints/MapServer/5'

# "Parks/Open Space" parcels also include a cemetery, utility land, and lodges, so keep public owners.
PUBLIC_OWNERS = ['CITY OF JACKSON', 'HINDS COUNTY', 'STATE OF MISS', 'U S A']

# Layer name -> (layer URL, filter, id field to sort by, fields to keep)
LAYERS = {
    'parcels': (f'{JACKSON_URL}/21', '1=1', 'objectid_12',
                'parcel_f,zoneclass,bm_bld_typ,bm_year,lv_use_cod,exlu2019'),
    'park_parcels': (f'{JACKSON_URL}/21', "exlu2019='Parks/Open Space' AND ("
                     + ' OR '.join(f"name1 LIKE '%{owner}%'" for owner in PUBLIC_OWNERS) + ')',
                     'objectid_12', 'parcel_f'),
    # The city's recreation list also has country clubs, museums, and stadiums.
    'listed_parks': (f'{JACKSON_URL}/43', "UPPER(name) LIKE '% PARK%' OR UPPER(name) LIKE "
                     "'%PLAYGROUND%' OR UPPER(name) LIKE '%GARDENS%'", 'objectid', 'name'),
    'streets': (f'{JACKSON_URL}/23', '1=1', 'objectid', 'class'),
    'flood_zones': (f'{JACKSON_URL}/14', "sfha_tf='T'", 'objectid', 'fld_zone'),
    'census_blocks': (f'{CENSUS_URL}/10', "STATE='28'", 'OBJECTID', 'GEOID,POP100,HU100'),
    'epa_brownfields': (EPA_BROWNFIELDS_URL, '1=1', 'OBJECTID',
                        'primary_name,location_address,facility_url'),
}


def download_layer(name, cache_path):
    """Save every feature of a layer inside the study area, one page at a time."""
    url, where, id_field, fields = LAYERS[name]
    print(f'Downloading {name}')
    features = []
    while True:
        response = requests.get(f'{url}/query', timeout=180, params={
            'f': 'geojson', 'where': where, 'outFields': fields, 'orderByFields': id_field,
            'geometry': ','.join(map(str, STUDY_AREA_LATLON)), 'inSR': 4326, 'outSR': 4326,
            'geometryType': 'esriGeometryEnvelope', 'geometryPrecision': 6,
            'resultOffset': len(features), 'resultRecordCount': 1000})
        response.raise_for_status()
        page = response.json()
        if 'features' not in page:  # these servers report errors with a 200 status
            raise RuntimeError(f'Downloading {name} failed: {page}')
        if not page['features']:
            break
        features += page['features']
    cache_path.write_text(json.dumps({'type': 'FeatureCollection', 'features': features}))


def load_layer(name):
    """Return a layer as (shapes in projected meters, list of property dicts), downloading if needed."""
    cache_path = DATA_DIR / f'{name}.geojson'
    if not cache_path.exists():
        download_layer(name, cache_path)
    features = json.loads(cache_path.read_text())['features']
    shapes = shapely.make_valid(study_area.shapes_to_meters(np.array(
        [shapely.geometry.shape(feature['geometry']) if feature['geometry'] else shapely.Point()
         for feature in features])))
    has_shape = ~shapely.is_empty(shapes)  # a few parcels have no outline
    return shapes[has_shape], [feature['properties']
                               for feature, kept in zip(features, has_shape) if kept]

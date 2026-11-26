"""Download the study area's elevation grid from the USGS 3D Elevation Program.

The whole city in one request times out, so the grid is fetched as tiles. Each
tile is cached in data/dem_tiles/, so an interrupted download picks up where it
stopped. Tiles are cut on exact cell boundaries, so they stitch with no seams.
"""
from pathlib import Path

import numpy as np
import rasterio
import requests

import study_area
from settings import DEM_CELL_M, PROJECTED_CRS

DATA_DIR = Path(__file__).resolve().parent / 'data'
DEM_PATH = DATA_DIR / f'jackson_dem_{DEM_CELL_M}m.tif'
TILE_DIR = DATA_DIR / 'dem_tiles'
TILES_PER_SIDE = 4
ELEVATION_SERVICE = ('https://elevation.nationalmap.gov/arcgis/rest/services/'
                     '3DEPElevation/ImageServer/exportImage')


def download_tile(path, first_row, last_row, first_column, last_column):
    """Save the elevation for a block of grid cells (end rows/columns exclusive) as a TIFF."""
    epsg_code = PROJECTED_CRS.split(':')[1]
    left = study_area.LEFT + first_column * DEM_CELL_M
    right = study_area.LEFT + last_column * DEM_CELL_M
    top = study_area.TOP - first_row * DEM_CELL_M
    bottom = study_area.TOP - last_row * DEM_CELL_M
    response = requests.get(ELEVATION_SERVICE, timeout=180, params={
        'bbox': f'{left},{bottom},{right},{top}',
        'bboxSR': epsg_code,
        'imageSR': epsg_code,
        'size': f'{last_column - first_column},{last_row - first_row}',
        'format': 'tiff',
        'pixelType': 'F32',
        'interpolation': 'RSP_BilinearInterpolation',
        'f': 'image',
    })
    response.raise_for_status()
    if not response.content.startswith(b'II*'):  # every little-endian TIFF starts this way
        raise RuntimeError(f'Elevation service did not return a TIFF: {response.text[:200]}')
    path.write_bytes(response.content)


def read_tile(path):
    """Return a tile's elevations in meters as a 2D array."""
    with rasterio.open(path) as tile:
        return tile.read(1)


def write_dem(elevations):
    """Save the stitched elevation grid as a georeferenced GeoTIFF."""
    rows, columns = elevations.shape
    with rasterio.open(DEM_PATH, 'w', driver='GTiff', height=rows, width=columns, count=1,
                       dtype='float32', crs=PROJECTED_CRS,
                       transform=study_area.grid_transform(DEM_CELL_M)) as dem:
        dem.write(elevations.astype('float32'), 1)


def download_dem():
    """Download the elevation grid if it isn't saved yet, and return its path."""
    if DEM_PATH.exists():
        return DEM_PATH
    TILE_DIR.mkdir(exist_ok=True)
    rows, columns = study_area.grid_shape(DEM_CELL_M)
    row_edges = np.linspace(0, rows, TILES_PER_SIDE + 1).round().astype(int)
    column_edges = np.linspace(0, columns, TILES_PER_SIDE + 1).round().astype(int)

    tile_grid = []
    for i in range(TILES_PER_SIDE):
        tile_row = []
        for j in range(TILES_PER_SIDE):
            path = TILE_DIR / f'tile_{i}_{j}.tif'
            if not path.exists():
                print(f'Downloading elevation tile {i * TILES_PER_SIDE + j + 1} '
                      f'of {TILES_PER_SIDE ** 2}')
                download_tile(path, row_edges[i], row_edges[i + 1],
                              column_edges[j], column_edges[j + 1])
            tile_row.append(read_tile(path))
        tile_grid.append(tile_row)

    write_dem(np.block(tile_grid))
    return DEM_PATH


if __name__ == '__main__':
    print(download_dem())

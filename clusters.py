"""Find and outline clusters of points, such as drainage complaints or blighted lots.

A cluster is any spot with at least a minimum number of points within
CLUSTER_RADIUS_M. The work happens on a grid of CLUSTER_CELL_M cells.
"""
import numpy as np
from rasterio.features import shapes
from scipy import ndimage

import study_area
from settings import CLUSTER_CELL_M, CLUSTER_RADIUS_M


def disk_kernel(radius_m, cell_m):
    """Square array of 1s and 0s marking the cells within radius_m of the center cell."""
    reach = int(radius_m // cell_m)
    offsets = np.arange(-reach, reach + 1)
    rows, columns = np.meshgrid(offsets, offsets, indexing='ij')
    return (np.hypot(rows, columns) * cell_m <= radius_m).astype(float)


def density_grid(points, weights=None):
    """Count (weighted) points within CLUSTER_RADIUS_M of every grid cell.

    points: list of (latitude, longitude) pairs.
    weights: optional list of numbers, one per point; each point counts as 1 by default.
    """
    counts = np.zeros(study_area.grid_shape(CLUSTER_CELL_M))
    if weights is None:
        weights = [1] * len(points)
    for (latitude, longitude), weight in zip(points, weights):
        row, column = study_area.latlon_to_cell(latitude, longitude, CLUSTER_CELL_M)
        counts[row, column] += weight
    kernel = disk_kernel(CLUSTER_RADIUS_M, CLUSTER_CELL_M)
    return ndimage.convolve(counts, kernel, mode='constant')


def cluster_mask(density, min_count):
    """True where the density reaches min_count."""
    return density >= min_count


def mask_to_geojson(mask, density):
    """Outline each cluster as a lat/long polygon, recording its peak density."""
    labels, _ = ndimage.label(mask)
    features = []
    for geometry, label in shapes(labels.astype(np.int32), mask=mask,
                                  transform=study_area.grid_transform(CLUSTER_CELL_M)):
        rings = []
        for ring in geometry['coordinates']:
            xs, ys = zip(*ring)
            longitudes, latitudes = study_area.TO_LATLON.transform(xs, ys)
            rings.append(list(zip(longitudes, latitudes)))
        peak = density[labels == int(label)].max()
        features.append({'type': 'Feature',
                         'geometry': {'type': 'Polygon', 'coordinates': rings},
                         'properties': {'peak': round(float(peak))}})
    return {'type': 'FeatureCollection', 'features': features}

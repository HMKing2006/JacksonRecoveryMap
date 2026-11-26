"""Find and outline clusters of points, such as drainage complaints or blighted lots.

Two methods:

- Area density (density_grid, cluster_mask, mask_to_geojson): a cluster is any spot
  with at least a minimum number of points within CLUSTER_RADIUS_M, worked out on a
  grid of CLUSTER_CELL_M cells. Good for broad patterns.
- Neighbor chains (point_clusters, outline_clusters): DBSCAN links points that have
  enough neighbors close by, so tight groups are found and outlines follow the points.
"""
import numpy as np
import shapely
from rasterio.features import rasterize, shapes
from scipy import ndimage
from sklearn.cluster import DBSCAN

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


def point_clusters(points, weights, distance_m, min_count):
    """Group points with DBSCAN and return each cluster as a list of point indexes.

    A point is a cluster "core" when the weights of the points within distance_m,
    including its own, add up to min_count. Cores within distance_m of each other
    join the same cluster, along with any point within distance_m of a core.
    Points that belong to no cluster are left out.

    points: list of (latitude, longitude) pairs.
    weights: one number per point, such as the number of complaints at an address.
    """
    latitudes, longitudes = zip(*points)
    xs, ys = study_area.TO_METERS.transform(longitudes, latitudes)
    labels = DBSCAN(eps=distance_m, min_samples=min_count).fit(
        np.column_stack([xs, ys]), sample_weight=weights).labels_
    return [np.flatnonzero(labels == label).tolist() for label in range(labels.max() + 1)]


def outline_clusters(points, groups, outline_m):
    """Outline each group of points as one shape: every point buffered by outline_m, merged.

    Returns shapely geometries in projected meters, one per group.
    """
    outlines = []
    for group in groups:
        latitudes, longitudes = zip(*[points[index] for index in group])
        xs, ys = study_area.TO_METERS.transform(longitudes, latitudes)
        outlines.append(shapely.union_all(shapely.buffer(shapely.points(xs, ys), outline_m)))
    return outlines


def outlines_to_mask(outlines, cell_m):
    """True for every grid cell whose center falls inside an outline."""
    return rasterize(outlines, out_shape=study_area.grid_shape(cell_m),
                     transform=study_area.grid_transform(cell_m), dtype='uint8').astype(bool)


def outlines_to_geojson(outlines, properties):
    """Convert outlines in meters to lat/long GeoJSON, with one properties dict per outline."""
    def to_latlon(coordinates):
        longitudes, latitudes = study_area.TO_LATLON.transform(coordinates[:, 0], coordinates[:, 1])
        return np.column_stack([longitudes, latitudes])

    return {'type': 'FeatureCollection', 'features': [
        {'type': 'Feature', 'properties': feature_properties,
         'geometry': shapely.geometry.mapping(shapely.transform(outline, to_latlon))}
        for outline, feature_properties in zip(outlines, properties)]}

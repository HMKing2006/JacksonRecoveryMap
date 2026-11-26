"""Find and outline clusters of nearby points, such as drainage complaints or blighted lots.

Uses DBSCAN, which links points that have enough neighbors close by. Tight groups
are found no matter how many points there are in total, and each cluster's outline
follows its points.
"""
import numpy as np
import shapely
from rasterio.features import rasterize
from sklearn.cluster import DBSCAN

import study_area
from settings import CLUSTER_DISTANCE_M, CLUSTER_MIN_COUNT, CLUSTER_OUTLINE_M


def find_clusters(points, weights=None):
    """Group points with DBSCAN and return each cluster as a list of point indexes.

    A point is a cluster "core" when the weights of the points within
    CLUSTER_DISTANCE_M, its own included, add up to CLUSTER_MIN_COUNT. Cores within
    CLUSTER_DISTANCE_M of each other join the same cluster, along with any point
    within CLUSTER_DISTANCE_M of a core. Points that belong to no cluster are left out.

    points: list of (latitude, longitude) pairs.
    weights: optional number per point, such as complaints at an address; 1 each by default.
    """
    latitudes, longitudes = zip(*points)
    xs, ys = study_area.TO_METERS.transform(longitudes, latitudes)
    labels = DBSCAN(eps=CLUSTER_DISTANCE_M, min_samples=CLUSTER_MIN_COUNT).fit(
        np.column_stack([xs, ys]), sample_weight=weights).labels_
    return [np.flatnonzero(labels == label).tolist() for label in range(labels.max() + 1)]


def outline_clusters(points, clusters):
    """Outline each cluster as one shape: its points buffered by CLUSTER_OUTLINE_M, merged.

    Returns shapely geometries in projected meters, one per cluster.
    """
    outlines = []
    for cluster in clusters:
        latitudes, longitudes = zip(*[points[index] for index in cluster])
        xs, ys = study_area.TO_METERS.transform(longitudes, latitudes)
        outlines.append(shapely.union_all(shapely.buffer(shapely.points(xs, ys), CLUSTER_OUTLINE_M)))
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

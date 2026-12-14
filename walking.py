"""Walking distance along Jackson's streets."""
import numpy as np
import shapely
from scipy.sparse import coo_matrix, csr_matrix, vstack
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

import public_layers
from settings import WALK_DISTANCE_M

NOT_WALKABLE = {'A11', 'A15', 'A63'}  # Census road classes for interstates and ramps
NODE_SPACING_M = 20  # streets are cut into pieces this long, so every lot has a node close by
PARK_EDGE_M = 30  # a street this close to a park's edge counts as a way in
BATCH_SIZE = 300  # origins measured at once, to limit memory


class StreetNetwork:
    """Streets as nodes every NODE_SPACING_M, linked by the distance between them.

    Walks include the straight line between each point and its closest node.
    """

    def __init__(self):
        streets, properties = public_layers.load_layer('streets')
        walkable = [street for street, row in zip(streets, properties)
                    if row['class'] not in NOT_WALKABLE]
        node_ids, starts, ends, lengths = {}, [], [], []
        for line in shapely.get_parts(walkable):
            pieces = max(1, int(np.ceil(line.length / NODE_SPACING_M)))
            steps = shapely.line_interpolate_point(line, np.linspace(0, 1, pieces + 1), normalized=True)
            # Rounding to whole meters joins streets that share an intersection.
            ids = [node_ids.setdefault(node, len(node_ids))
                   for node in map(tuple, shapely.get_coordinates(steps).round())]
            starts += ids[:-1]
            ends += ids[1:]
            lengths += [line.length / pieces] * pieces
        self.nodes = np.array(list(node_ids))
        self.tree = cKDTree(self.nodes)
        # Keep the shortest of any duplicate links; coo_matrix would add their lengths together.
        links = {}
        for start, end, length in zip(starts, ends, lengths):
            link = (min(start, end), max(start, end))
            if start != end:
                links[link] = min(length, links.get(link, length))
        rows, columns = zip(*links)
        self.graph = coo_matrix((list(links.values()), (rows, columns)),
                                shape=(len(self.nodes),) * 2).tocsr()

    def reachable(self, origins, destinations):
        """Sparse True/False matrix: is each destination within WALK_DISTANCE_M of each origin?

        origins, destinations: arrays of (x, y) meters.
        """
        origin_gaps, origin_nodes = self.tree.query(origins)
        destination_gaps, destination_nodes = self.tree.query(destinations)
        batches = []
        for first in range(0, len(origins), BATCH_SIZE):
            batch = slice(first, first + BATCH_SIZE)
            distances = dijkstra(self.graph, directed=False, indices=origin_nodes[batch],
                                 limit=WALK_DISTANCE_M)[:, destination_nodes]
            batches.append(csr_matrix(
                distances + destination_gaps + origin_gaps[batch, None] <= WALK_DISTANCE_M))
        return vstack(batches).tocsr()

    def near_shapes(self, points, shapes):
        """True for each (x, y) point within WALK_DISTANCE_M of the edge of any shape."""
        node_tree = shapely.STRtree(shapely.points(self.nodes))
        entrances = node_tree.query(shapes, predicate='dwithin', distance=PARK_EDGE_M)[1]
        closest = node_tree.nearest(shapes)  # so a park set back from the street has a way in
        distances = dijkstra(self.graph, directed=False, indices=np.union1d(entrances, closest),
                             min_only=True, limit=WALK_DISTANCE_M)
        gaps, nodes = self.tree.query(points)
        return ((distances[nodes] + gaps <= WALK_DISTANCE_M)
                | (shapely.distance(shapely.points(points), shapely.union_all(shapes)) == 0))

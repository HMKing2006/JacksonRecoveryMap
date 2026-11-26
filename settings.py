"""Tunable numbers for the Jackson land reuse map, kept in one place."""

# Area analyzed: every blighted lot plus about 1 km of buffer, so downhill
# traces near the edge of the city don't run off the elevation grid.
STUDY_AREA_LATLON = (-90.34, 32.185, -90.095, 32.41)  # west, south, east, north
PROJECTED_CRS = 'EPSG:26915'  # UTM zone 15N, measured in meters

# Grid resolutions in meters. CLUSTER_CELL_M must be a multiple of DEM_CELL_M
# so each cluster cell covers a whole block of elevation cells.
DEM_CELL_M = 5
CLUSTER_CELL_M = 50

# A cluster is any spot with at least this many reports or lots within the radius.
CLUSTER_RADIUS_M = 250
FLOOD_CLUSTER_MIN_COMPLAINTS = 5
BLIGHT_CLUSTER_MIN_LOTS = 10

# "Shortly uphill": how far along the downhill flow path to look for a flood cluster.
MAX_FLOW_DISTANCE_M = 500

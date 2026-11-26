"""Tunable numbers for the Jackson land reuse map, kept in one place."""

# Area analyzed: every blighted lot plus about 1 km of buffer, so downhill
# traces near the edge of the city don't run off the elevation grid.
STUDY_AREA_LATLON = (-90.34, 32.185, -90.095, 32.41)  # west, south, east, north
PROJECTED_CRS = 'EPSG:26915'  # UTM zone 15N, measured in meters

# Grid resolutions in meters. CLUSTER_CELL_M must be a multiple of DEM_CELL_M
# so each cluster cell covers a whole block of elevation cells.
DEM_CELL_M = 5
CLUSTER_CELL_M = 50

# Blighted lot clusters: any spot with at least this many lots within the radius.
# 15 picks out roughly the densest 5% of the areas that have any blighted lots;
# 31% of blighted lots sit inside these clusters.
CLUSTER_RADIUS_M = 250
BLIGHT_CLUSTER_MIN_LOTS = 15

# Flood report clusters: an address starts or extends a cluster when it has at least
# FLOOD_CLUSTER_MIN_COMPLAINTS complaints (its own included) within
# FLOOD_CLUSTER_DISTANCE_M. Each clustered address is shaded out to
# FLOOD_CLUSTER_OUTLINE_M, and that shading is what flow tracing aims for.
FLOOD_CLUSTER_DISTANCE_M = 100
FLOOD_CLUSTER_MIN_COMPLAINTS = 3
FLOOD_CLUSTER_OUTLINE_M = 50

# "Shortly uphill": how far along the downhill flow path to look for a flood cluster.
MAX_FLOW_DISTANCE_M = 500

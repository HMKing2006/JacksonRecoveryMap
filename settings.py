"""Tunable numbers for the Jackson land reuse map, kept in one place."""

# Area analyzed: every blighted lot plus about 1 km of buffer, so downhill
# traces near the edge of the city don't run off the elevation grid.
STUDY_AREA_LATLON = (-90.34, 32.185, -90.095, 32.41)  # west, south, east, north
PROJECTED_CRS = 'EPSG:26915'  # UTM zone 15N, measured in meters

# Elevation grid resolution in meters.
DEM_CELL_M = 5

# Clusters of drainage complaints and of blighted lots use the same rule: a point
# starts or extends a cluster when at least CLUSTER_MIN_COUNT complaints or lots,
# its own included, are within CLUSTER_DISTANCE_M. Each clustered point is shaded
# out to CLUSTER_OUTLINE_M; flow tracing aims for the drainage report shading.
CLUSTER_DISTANCE_M = 200
CLUSTER_MIN_COUNT = 3
CLUSTER_OUTLINE_M = 100

# "Shortly uphill": how far along the downhill flow path to look for a flood cluster.
MAX_FLOW_DISTANCE_M = 500

# Bioretention needs runoff to treat. A lot's effective drainage area, the land draining into it
# (itself included) times the share of rain that runs off (see runoff.py), must be at least this
# many times the lot's own area. Lots inside a FEMA flood zone are exempt. In a single-family
# neighborhood, 2 means 5 times the lot's area of land.
MIN_EFFECTIVE_DRAINAGE_RATIO = 2

# Smallest bioretention lot suggested for a retention or detention pond, in acres. Smaller ones get
# a rain garden or bioswale, and lots inside a FEMA flood zone get floodplain restoration.
MIN_POND_ACRES = 2

# A 10 minute walk, measured along streets: how close a home should be to a park. Used both to
# pick priority park sites and to suggest housing.
WALK_DISTANCE_M = 800

# How many priority park sites to pick, best first.
PRIORITY_PARK_COUNT = 40

# Steepest ground suitable for housing, as percent grade.
MAX_HOUSING_SLOPE_PERCENT = 15

# A blighted lot plotted farther than this from the parcel its ID names is moved onto that parcel.
MAX_PARCEL_OFFSET_M = 50

# A blighted lot this close to a brownfield EPA has on record is a possible brownfield.
EPA_SITE_NEAR_M = 50

# A blighted lot at the same street address as a brownfield EPA has on record is a confirmed one.
# EPA's points are roughly placed, so the two can be plotted up to this far apart.
EPA_SAME_ADDRESS_M = 200

# Smallest lot suggested for housing, in square feet.
MIN_HOUSING_LOT_SQFT = 5000

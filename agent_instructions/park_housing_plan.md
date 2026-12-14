# Priority Park Sites and Housing or Park Suggestions

> **Status: built.** Run `.venv/bin/python map.py` to rebuild `map.html`. The first run downloads about 70 MB of map layers into `data/` and takes about 2 minutes; later runs take about 12 seconds.

Supports **Priority 2: Community Amenities** (a 5 minute walk to a park) and **Priority 3: Infill Housing** in *Land Reuse Principles – Draft 1*. See [flow_tracing_plan.md](flow_tracing_plan.md) for the bioretention layers.

## What it does

| Layer                               | Look              | Meaning                                                                                   |
| ----------------------------------- | ----------------- | ----------------------------------------------------------------------------------------- |
| Priority Park Site                  | Green star pin    | One of the 100 lots that together bring the most residents within a 5 minute walk of a park |
| Priority Park Site with Rain Garden | Blue droplet pin  | The same, on a lot also marked Bioretention Suggested                                     |
| Housing or Park Suggested           | Orange dot        | Another lot of at least 5,000 sq ft that suits housing and is within a 5 minute walk of an existing or priority park |
| Pocket Park Suggested               | Aqua dot          | A lot that passes every housing check but is under 5,000 sq ft                            |

Popups on every blighted lot layer, including Undesignated Blighted Lot and Bioretention Suggested, start with the lot's **Suggested use** and **Why**, then show the address, parcel, zoning, lot size, blight case type, and whether there is a building on record. Each lot gets one use, in this order: priority park site (with or without a rain garden), bioretention, housing or park, pocket park, or "None yet". For a priority site, Why gives its rank and the residents it newly serves. For "None yet", Why lists the housing checks the lot fails, such as "no park is within a 5 minute walk".

## Decisions

| Decision              | Choice                                                                                              |
| --------------------- | --------------------------------------------------------------------------------------------------- |
| Candidate lots        | Priority parks: **the 300 blighted lots with no building on record**, so none needs a teardown. Housing: all 3,210 |
| 5 minute walk         | **400 m along streets**, not a straight line; interstates and ramps don't count                     |
| Choosing sites        | **Most new residents first**, one lot at a time                                                     |
| Number of sites       | **100** (`PRIORITY_PARK_COUNT`); raised from 50                                                     |
| Housing lot size      | **At least 5,000 sq ft** (`MIN_HOUSING_LOT_SQFT`), measured from the parcel outline. Smaller lots that pass every other housing check are suggested for pocket parks |
| Bioretention lots     | Can be priority parks, with a rain garden. Otherwise they stay Bioretention Suggested, not housing  |

**Why not k-means?** K-means finds the middle of groups of homes, not the lots that reach the most homes. In a test on the blighted and vacant lot lists, 50 k-means sites served 3,655 new homes, and 50 sites picked by coverage served 7,531. Covering every home isn't possible either: 23% of unserved homes had no listed lot within a 400 m walk.

## Method

1. **Place each lot** (`parcels.py`). Match lots to city parcels by ID, or by location when the ID is blank or garbled. Move lots plotted more than 50 m from their parcel onto it.
2. **Find residents** (`parks.py`). Split each 2020 Census block's population among its residential parcels by number of homes.
3. **Find existing parks.** Combine OpenStreetMap park outlines, publicly owned "Parks/Open Space" parcels, and the parks on the city's recreation list.
4. **Pick priority sites.** Among lots with no building on record (any county building code counts, including paving and fences), repeatedly take the lot that puts the most unserved residents within a walk (`walking.py`), then count those residents as served. Because the list is ranked, it can be cut off at any budget.
5. **Suggest housing or a park** on each remaining lot that:
   - is zoned for homes
   - is at least 5,000 sq ft. A parcel with two zones is mapped in pieces, and some overlap, so the pieces are merged before measuring
   - is outside FEMA special flood hazard areas
   - has a slope of 15% or less
   - is not marked Bioretention Suggested
   - is within a walk of an existing or priority park

### Zoning

From the [zoning ordinance](https://jacksonms.gov/wp-content/uploads/2026/06/COJ-Zoning-Ordinance-Amended-December-2024.pdf), amended December 2024. The district lists are at the top of `parcels.py`.

- **Parks** are allowed in every residential and commercial district (sections 601.01 and 701). Industrial land is left out because of possible contamination, and Special Use Districts because they have a 5 acre minimum.
- **Homes** are allowed in residential and mixed-use districts, C-1A, and C-3 (apartments only).
- **A 5,000 sq ft minimum is applied to housing**, as a project rule. The ordinance's own minimums vary by district, and existing lots of record are exempt from them if they meet yard requirements.

## Results

- The 100 sites raise residents within a 5 minute walk of a park from **12.7% to 25.8%**, about 18,750 more people. The first site adds 572, the 50th adds 163, and the 100th adds 74.
- Returns shrink: the first 50 sites reach about 12,800 people (to 21.6%), and the next 50 add about 5,950.
- 78 of the 100 include a rain garden. None has a building on record.
- 240 other lots are marked Housing or Park Suggested, and 25 more, from 1,891 to 4,940 sq ft, are marked Pocket Park Suggested. 187 of the 3,210 blighted lots are under 5,000 sq ft. More priority parks put more lots within a walk of a park, so housing rose from 184 with 50 sites.
- 17 of the 25 pocket park lots have a building on record, so they would need a teardown, unlike priority park sites. 7 are possible brownfields.
- Before FEMA flood zones became a bioretention target, 362 lots were Housing or Park Suggested and 35 were Pocket Park Suggested. Lots that drain into a FEMA zone are now Bioretention Suggested instead.
- Before parks were kept off lots with buildings, the 50 sites reached 27.4% (about 21,100 more people), but 44 of them needed a teardown.

## Known limitations

- **Blighted does not mean vacant.** County records show a building on 2,910 of the 3,210 lots, and some may be occupied. Priority parks avoid these, but county records can be out of date, so a lot may have been built on or cleared since. Four of the 50 priority sites are on the list for a vehicle case. Check occupancy and ownership before proposing any site.
- **The zoning map may be out of date.** It appears to be built on 2019 parcels. Confirm zoning with the city.
- **Some residents aren't counted.** About 6% live in blocks with no residential parcel in the data, such as dorms, or in the Madison County part of Jackson.
- **Sidewalks, crossings, and park gates aren't modeled.** Any street within 30 m of a park's edge counts as a way in.
- **Not checked:** utility access and distance to a community garden, which the housing principle also asks for. There is no garden data yet.
- **Contamination is flagged, not filtered.** Popups show each lot's brownfield screening (see [brownfield_plan.md](brownfield_plan.md)), but suggestions don't yet avoid likely brownfields.

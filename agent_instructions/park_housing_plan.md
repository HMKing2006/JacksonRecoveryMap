# Park, Housing, and Agriculture Suggestions

> **Status: built.** Run `.venv/bin/python map.py` to rebuild `map.html`. The first run downloads about 70 MB of map layers into `data/` and takes about 2 minutes; later runs take about 25 seconds.

Supports **Priority 2: Community Amenities** (parks within walking distance) and **Priority 3: Infill Housing** in *Land Reuse Principles – Draft 1*. See [flow_tracing_plan.md](flow_tracing_plan.md) for the bioretention layers.

## What it does

| Layer                               | Look              | Meaning                                                                                   |
| ----------------------------------- | ----------------- | ----------------------------------------------------------------------------------------- |
| Park Suggested                      | Green tree pin    | One of the 40 lots that together bring the most residents within a 10 minute walk of a park |
| Park with Bioretention Suggested    | Blue tree pin     | The same, on a lot that also suits bioretention. Why names the type                                     |
| Housing Suggested                   | Orange dot        | Another lot of at least 5,000 sq ft that suits housing and is within a 10 minute walk of an existing or priority park |
| Pocket Park Suggested               | Green dot         | A lot that passes every housing check but is under 5,000 sq ft                            |
| Outdoor Agriculture Suggested       | Pink dot          | A lot with no other use, in a district that allows agriculture, that isn't a confirmed or likely brownfield |
| Indoor Agriculture Suggested        | Purple dot        | A lot with no other use that is zoned commercial, industrial, or Highway 80 mixed use (C80-MU), or is a confirmed or likely brownfield |

Popups on every blighted lot layer, including Undesignated Blighted Lot and the bioretention layers, start with the lot's address, **Suggested use**, and **Why**, then show the effective drainage area, parcel, zoning, lot size, blight case type, and whether there is a building on record. Each lot gets one use, in this order: park (with or without bioretention), bioretention, housing, pocket park, outdoor or indoor agriculture, or "None yet". For a park, Why gives its rank and the residents it newly serves. For housing, pocket parks, agriculture, and "None yet", Why says what rules out bioretention. For agriculture and "None yet", it also lists the housing checks the lot fails, such as "no park is within a 10 minute walk".

## Decisions

| Decision              | Choice                                                                                              |
| --------------------- | --------------------------------------------------------------------------------------------------- |
| Candidate lots        | Priority parks: **the 300 blighted lots with no building on record**, so none needs a teardown. Housing: all 3,210 |
| 10 minute walk        | **800 m along streets** (`WALK_DISTANCE_M`), not a straight line; interstates and ramps don't count. Used for both park sites and housing. It was 5 minutes (400 m), the nearest-park goal in the project notes |
| Choosing sites        | **Most new residents first**, one lot at a time                                                     |
| Number of sites       | **40** (`PRIORITY_PARK_COUNT`); was 50, then 100                                                    |
| Housing lot size      | **At least 5,000 sq ft** (`MIN_HOUSING_LOT_SQFT`), measured from the parcel outline. Smaller lots that pass every other housing check are suggested for pocket parks |
| Bioretention lots     | Can be priority parks, with bioretention. Otherwise they stay bioretention, by type, not housing. Lots in or uphill of a flood risk area whose effective drainage area is under 2 times the lot aren't bioretention lots, so they can take any use (see [flow_tracing_plan.md](flow_tracing_plan.md)) |

**Why not k-means?** K-means finds the middle of groups of homes, not the lots that reach the most homes. In a test on the blighted and vacant lot lists, 50 k-means sites served 3,655 new homes, and 50 sites picked by coverage served 7,531. Covering every home isn't possible either: 23% of unserved homes had no listed lot within a 400 m walk. This test used a 5 minute walk.

## Method

1. **Place each lot** (`parcels.py`). Match lots to city parcels by ID, or by location when the ID is blank or garbled. Move lots plotted more than 50 m from their parcel onto it.
2. **Find residents** (`parks.py`). Split each 2020 Census block's population among its residential parcels by number of homes.
3. **Find existing parks.** Combine OpenStreetMap park outlines, publicly owned "Parks/Open Space" parcels, and the parks on the city's recreation list.
4. **Pick priority sites.** Among lots with no building on record (any county building code counts, including paving and fences), repeatedly take the lot that puts the most unserved residents within a walk (`walking.py`), then count those residents as served. Because the list is ranked, it can be cut off at any budget.
5. **Suggest housing** on each remaining lot that:
   - is zoned for homes
   - is at least 5,000 sq ft. A parcel with two zones is mapped in pieces, and some overlap, so the pieces are merged before measuring
   - is outside FEMA special flood hazard areas
   - has a slope of 15% or less
   - is not suggested for bioretention
   - is within a 10 minute walk of an existing or priority park

6. **Suggest agriculture** on each lot still without a use:
   - **Indoor** if the lot is zoned commercial, industrial, or Highway 80 mixed use (C80-MU), or is a confirmed or likely brownfield (see [brownfield_plan.md](brownfield_plan.md)). Growing indoors keeps food out of the soil there.
   - **Outdoor** on every other lot in a district that allows agriculture.
   - None on other mixed-use land, special use land, or unzoned land.

   Popups add **Before growing**:
   - Outdoor: remove or reuse any building, test the soil, use raised beds, and confirm a water connection. Soil testing and raised beds come from EPA's [*Brownfields and Urban Agriculture: Interim Guidelines for Safe Gardening Practices*](https://www.epa.gov/system/files/documents/2024-11/bf_urban_ag.pdf) (EPA 560/S-11/001, 2011). The water connection comes from the project notes.
   - Indoor: see whether the building can be reused, confirm the zoning with the city, assess any brownfield (including indoor air), and confirm water and power.

### Zoning

From the [zoning ordinance](https://jacksonms.gov/wp-content/uploads/2026/06/COJ-Zoning-Ordinance-Amended-December-2024.pdf), amended December 2024. The district lists are at the top of `parcels.py`.

- **Parks** are allowed in every residential and commercial district (sections 601.01 and 701). Industrial land is left out because of possible contamination, and Special Use Districts because they have a 5 acre minimum.
- **Homes** are allowed in residential and mixed-use districts, C-1A, and C-3 (apartments only).
- **Agriculture** is allowed by right in every residential district (section 601.01) and in the C80 Residential Estate district (706.02.1-B). The ordinance counts growing crops, trees, and flowers, and keeping animals other than swine (202.11). Keeping livestock has extra limits, such as two animals per acre in R-1E, so the suggestion is for growing food.
- **Commercial and industrial districts don't name agriculture.** The project counts them anyway, for indoor growing. C-1A allows everything R-2 allows, and C-2, C-3, and I-1 build on C-1A, so agriculture may be allowed there. C80-C2 allows commercial uses "within enclosed structures" (706.06.1-B), which an indoor farm that sells its produce might fit, and C80-C3 and C80-MU allow everything C80-C2 does. C-1 has no such link. The other mixed-use districts where lots were left over, UTC and UV, list nothing similar, so they are left out. The city's Zoning Administrator should confirm, and the popups say so.
- **A 5,000 sq ft minimum is applied to housing**, as a project rule. The ordinance's own minimums vary by district, and existing lots of record are exempt from them if they meet yard requirements.

## Results

- The 40 sites raise residents within a 10 minute walk of a park from **30.7% to 50.7%**, about 28,800 more people. The first site adds 1,659, the 10th adds 969, and the 40th adds 356.
- **No other set of 40 candidate lots reaches more people.** Picking one site at a time can fall short of the best set, so the result was checked with an exact solver, which found the same total.
- The ceiling is 55.4%: that is the share served if all 284 candidate lots (no building on record, zoned for a park) became parks.
- 13 of the 40 include bioretention. None has a building on record. 7 are possible brownfields and none is likely.
- 35 of the 40 were also among the earlier 100 sites.
- 1,227 other lots are marked Housing Suggested, and 88 more, from 1,657 to 4,955 sq ft, are marked Pocket Park Suggested. 187 of the 3,210 blighted lots are under 5,000 sq ft.
- **810 of the housing lots are in or uphill of a flood risk area**, but too little runoff reaches them for bioretention. 182 of them are inside a drainage report cluster, so check for ponding before building there. None is in a FEMA flood zone.
- 1 housing lot is a confirmed brownfield, 1 is likely, and 337 are possible.
- 72 of the 88 pocket park lots have a building on record, so they would need a teardown, unlike priority park sites. 20 are possible brownfields.
- **787 lots are marked for agriculture: 690 outdoor and 97 indoor.** That leaves 18 of the 3,210 without a use: 7 in Highway 80 residential districts (C80-R1 and C80-R4), 6 in mixed-use districts (2 UTC, 2 UV, 2 CBD), 4 in special use districts, and 1 with no zoning on record.
- **Outdoor (690):** mostly in R-1A (347), R-1 (263), and R-4 (47). 678 miss out on housing because no park is within a 10 minute walk.
  - They run from 2,619 sq ft to 23 acres, with a median of 12,151 sq ft. 26 are an acre or more.
  - 655 have a building on record. 586 of the buildings date from before 1978, so lead in the soil is a real possibility. 187 are possible brownfields.
- **Indoor (97):** mostly C-2 (31), I-1 (22), and C-3 (18). 5 are C80-MU.
  - They run from 2,768 sq ft to 11 acres, with a median of about 19,500 sq ft. 85 have a building on record that might be reused.
  - 2 are confirmed brownfields, 13 are likely, and 33 are possible.

How the choice of sites compares, as the share of residents within a walk of a park:

| Sites | 5 minute walk | 10 minute walk |
| --- | --- | --- |
| Existing parks only | 12.7% | 30.7% |
| 30 sites picked for a 10 minute walk | 16.9% | 47.9% |
| **40 sites picked for a 10 minute walk (now)** | 18.2% | **50.7%** |
| 40 sites picked for a 5 minute walk | 20.4% | 43.9% |
| 100 sites picked for a 5 minute walk (before) | 25.8% | 54.1% |

Earlier versions:
- Before the drainage area test, 2,491 lots were Bioretention Suggested, 417 were Housing Suggested, 40 were Pocket Park Suggested, 248 were suggested for agriculture, and 8 had no use. 34 of the 40 park sites included bioretention. The 40 sites themselves haven't changed.
- Before FEMA flood zones became a bioretention target, 362 lots were Housing Suggested and 35 were Pocket Park Suggested. Lots that drain into a FEMA zone then became Bioretention Suggested.
- Before parks were kept off lots with buildings, 50 sites picked for a 5 minute walk reached 27.4% (about 21,100 more people), but 44 of them needed a teardown.

## Known limitations

- **Blighted does not mean vacant.** County records show a building on 2,910 of the 3,210 lots, and some may be occupied. Priority parks avoid these, but county records can be out of date, so a lot may have been built on or cleared since. Four of the 40 priority sites are on the list for a vehicle case. Check occupancy and ownership before proposing any site.
- **The zoning map may be out of date.** It appears to be built on 2019 parcels. Confirm zoning with the city.
- **Some residents aren't counted.** About 6% live in blocks with no residential parcel in the data, such as dorms, or in the Madison County part of Jackson.
- **Sidewalks, crossings, and park gates aren't modeled.** Any street within 30 m of a park's edge counts as a way in.
- **Not checked:** utility access and distance to a community garden, which the housing principle also asks for. There is no garden data yet.
- **Agriculture lots are only checked for zoning and brownfields.** Sun, soil quality, water and power service, slope, the size and condition of buildings, and closeness to schools or community centers aren't checked. The project notes ask for the last one, and for asking the Jackson Food Initiative where it wants sites.
- **Contamination is flagged, not filtered, except that confirmed and likely brownfields get indoor agriculture only.** Popups show each lot's brownfield screening (see [brownfield_plan.md](brownfield_plan.md)), but suggestions don't yet avoid likely brownfields.

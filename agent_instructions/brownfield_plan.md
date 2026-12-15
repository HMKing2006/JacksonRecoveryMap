# Possible Brownfields

> **Status: built.** Run `.venv/bin/python map.py` to rebuild `map.html` and `data/lot_brownfields.csv`. If `data/parcels.geojson` was downloaded before this feature, delete it once so it downloads again with the land use and year built fields.

Supports **Priority 1** in *Land Reuse Principles – Draft 1*: in brownfields, bioretention needs an impermeable liner to keep pollution out of the water table, and constructed wetlands should not be sited there. Uses EPA's fact sheet [*Past Property Uses May Result in a Brownfield Site*](../past_property_uses_may_result_in_a_brownfield_site.pdf) (EPA 560F19006, September 2019) and the county property records on the city's parcel map.

## What it does

| Layer                   | Look                       | Meaning                                                                                      |
| ----------------------- | -------------------------- | -------------------------------------------------------------------------------------------- |
| Confirmed Brownfield    | Red ring around the lot's dot, off at start | A blighted lot at the address of a brownfield EPA has on record |
| Likely Brownfield       | Orange ring around the lot's dot, off at start | A blighted lot whose county record shows a commercial or industrial past use that EPA lists   |
| Possible Brownfield     | Yellow ring around the lot's dot, off at start | A blighted lot with a weaker sign: a trash and debris case, an old public or commercial building, or an EPA reported brownfield within 50 m |

Every blighted lot popup, on every layer, shows the lot's address, suggested use, and why first, and also:
- **Brownfield**: e.g. "Confirmed: Manufacturers and Power Generation", "Likely: Automotive Repair", "Possible: Illegal Dumping", or "Not flagged".
- **Brownfield reason**: which county record or case triggered it, which EPA past use it matches, and the contaminants EPA lists for that use. Lots that aren't flagged say why not, or note a pre-1978 building.

Popups for the bioretention layers and Park with Bioretention Suggested also show **Site preparation**. For ponds, rain gardens, and bioswales it is about a liner: "Use an impermeable liner" for confirmed and likely brownfields, "Test the soil; use an impermeable liner if contaminated" for possible ones, or "No liner indicated by records". Restored floodplain can't be lined, so there it says to assess, test, or clean up the site first, or "No cleanup indicated by records".

`data/lot_brownfields.csv` has one row per blighted lot: tier, EPA past uses, land use code, building type, year built, and the reason.

## Decisions

| Decision           | Choice                                                                                          |
| ------------------ | ----------------------------------------------------------------------------------------------- |
| Lots checked       | **The 3,210 blighted lots** in `jackson-blight-all-wards-all.csv` only                           |
| Tiers              | **Confirmed** (EPA has a reported brownfield at the lot's address), **Likely** (EPA listed commercial or industrial use on record), and **Possible** (weaker signs) |
| Pre-1978 homes     | **A popup note, not a tier.** EPA lists them for lead paint and asbestos, but that covers about 2,500 lots |
| Effect on other layers | Which lots are suggested for bioretention, parks, or housing is unchanged. **Confirmed and likely brownfields left for agriculture get indoor agriculture only** (see [park_housing_plan.md](park_housing_plan.md)) |
| EPA reported sites | Used to screen lots, not shown on the map. A lot with the same street number and street, plotted within **200 m** (`EPA_SAME_ADDRESS_M`), is a confirmed brownfield. A lot within **50 m** (`EPA_SITE_NEAR_M`) is a possible brownfield, since EPA's points are only roughly placed |

## Method

The county land use codes follow the Standard Land Use Coding Manual. Each code below was checked against the owner names and building types on the parcels that use it (for example, 5530 parcels include "ORBIT OIL CO" and service station buildings). The table is `EPA_PAST_USES` at the top of `brownfields.py`.

| EPA past use                        | County records                                                                 | Tier     |
| ----------------------------------- | ------------------------------------------------------------------------------ | -------- |
| Gas Stations and Fuel Storage       | land use 5530; building `SS`                                                    | Likely   |
| Automotive Repair                   | land use 5500, 5510, 5520, 5590, 6400, 6410, 6420, 6490; buildings `AUTO`, `REPR`, `OIL`, `CARW` | Likely |
| Dry Cleaners and Industrial Laundry | land use 6210, 6260; building `LDRY`                                            | Likely   |
| Railroad Facilities                 | land use 41xx; building `SPUR`                                                  | Likely   |
| Manufacturers and Power Generation  | land use 2xxx, 3xxx, 4810, 4860 (electric utilities); building `FACT`; 2019 land use Light or Heavy Industrial | Likely |
| Agricultural Land and Facilities    | land use 81xx, 82xx; building `BARN`                                            | Likely   |
| Mines and Mining Operations         | land use 85xx                                                                   | Likely   |
| Illegal Dumping                     | land use 4850 (solid waste disposal)                                            | Likely   |
| Illegal Dumping                     | blight case "Trash & Debris"                                                    | Possible |
| Public and Commercial Buildings     | building from before 1978, 2019 land use public or commercial                   | Possible |
| Housing and Residential Areas       | building from before 1978                                                       | Note     |

`DYCE` is a day care building, not a dry cleaner. Land use 4820 (gas utility) and 4800 (mostly city land) are left out.

## Results

- **3 confirmed brownfields**: 407 Guidici St (Southern Coast), 2429 Livingston Rd (former Fire Station No. 10), and 1130 Capitol St (Masonic Temple Building). Their EPA points are plotted 63 to 151 m away, so matching by location alone misses them.
- **28 likely brownfields**: 12 manufacturing or industrial, 11 automotive repair, 5 gas stations.
- **889 possible brownfields**: 867 have a trash and debris case, 40 have a public or commercial building from before 1978, and 6 are within 50 m of an EPA reported brownfield. Some lots have more than one sign.
- **2,030 other lots** have a pre-1978 building and get the lead and asbestos note.
- **82 EPA reported brownfields** are in the study area. None of their points falls on a blighted lot's parcel.
- Of the 1,063 bioretention lots, none is a confirmed brownfield, 14 are likely, and 300 are possible, so their popups say what to do about contamination. None of the 13 priority parks with bioretention is a likely brownfield, and 2 are possible.
- 2 lots now suggested for housing are confirmed (1) or likely (1) brownfields.
- The other 7 confirmed and likely brownfields are suggested for indoor agriculture.

## Known limitations

- **Confirmed means on EPA's list, not proven contaminated today.** EPA's list includes sites that were assessed or cleaned up, so read the EPA record. It also misses lots whose address is written differently or numbered 0.
- **Records show the current or last recorded use, not the full history.** A gas station torn down decades ago may now be coded as a house or vacant land. Historic Sanborn maps or city directories would catch these.
- **A trash and debris case is not proof of dumping.** Many are ordinary litter, which is why they are only possible brownfields.
- **No county code marks scrap yards or metal recycling**, so EPA's Metal Salvage and Recycling use is not checked. Owner names were not used, to keep the rules transparent.
- **Structure fire cases are not counted**, though burned buildings can leave asbestos and lead debris.
- **EPA's reported sites are roughly placed**, so the 50 m rule can miss or wrongly include a neighbor.
- **The lot's largest parcel piece is used.** Pieces of one parcel can have different 2019 land use classes.
- **This is screening, not an assessment.** Confirm with a Phase I environmental site assessment before reuse. EPA, the Mississippi Department of Environmental Quality, and EPA brownfield grants can fund assessments.

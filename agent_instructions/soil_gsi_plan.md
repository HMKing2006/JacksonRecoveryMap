# Soil Suitability for Green Stormwater Infrastructure

> **Status: planned, not built.** Data access and the Jackson figures below were checked against USDA Soil Data Access on 2026-12-14.

Supports **Priority 1: Green Floodwater Infrastructure** in *Land Reuse Principles – Draft 1*. That principle says to place retention basins on flat ground and bioswales on steeper ground, to keep plant roots two feet above the seasonal high water table, and to use impermeable liners in brownfields. Today the map decides *where* bioretention goes, from flow tracing (see [flow_tracing_plan.md](flow_tracing_plan.md)), but not *what kind*. This plan uses USDA NRCS SSURGO soil data to recommend a stormwater practice type for each lot, explain which soil properties limit it, and flag what must be checked in the field.

## Guiding rule

**Poor infiltration narrows the choice of practice; it never rules a lot out.** Every lot marked for bioretention gets at least one recommended practice. When soils can't take water, the recommendation moves from infiltration to filtration, conveyance, detention, or retention. It does not move to "none".

## What we already know about Jackson's soils

These figures come from matching the 3,210 blighted lots to SSURGO map units during planning, using each lot's point and the dominant-condition values in `muaggatt`:

| Finding | Lots | Why it matters |
| --- | --- | --- |
| Hydrologic soil group A or B | **0** | No lot is a clear full-infiltration site from SSURGO alone |
| Group B/D (Riedtown silt loam, occasionally flooded) | 180 | Drains well only where the water table is lowered |
| Group C, C/D, or D | 2,990 | Infiltration is slow or limited by a water table |
| In an "Urban land" complex | 2,745 (86%) | About 35% of each such map unit is Urban land, with no soil data, and fill and compaction are likely |
| Pure "Urban land" map unit, no soil data | 37 | Soil must be found in the field |
| Seasonal water table within 61 cm (2 ft) | 2,388 (74%) | Fails the two-foot separation rule for infiltration |
| Shrink-swell (LEP) of 9% or more in some horizon of a major component | 1,115 (35%) | Very high shrink-swell: wetting soil near foundations is risky |

Other facts from the Hinds, Madison, and Rankin county surveys:
- **Fragipans are the common restrictive layer**, at 46–83 cm in Loring, Providence, Grenada, and Byram soils. They hold up a perched water table, which explains the shallow water table figures.
- **Very high shrink-swell clays**: Kipling, Siwell, and Byram reach an LEP of 17%. They are likely derived from the Yazoo Clay that underlies much of Jackson. Some soils also have natric (sodium-rich) layers at 30–61 cm.
- **The most common map units under blighted lots** are Loring-Urban land complex (1,553 lots), Siwell-Urban land complex (660), and Byram-Urban land complex (417).
- **Memphis silt loam** (group B, well drained, Ksat about 9 µm/s) is the best infiltration soil in the survey, but no blighted lot sits on it.
- NRCS publishes **"ENG - Shallow Infiltration Systems"** and **"ENG - Deep Infiltration Systems"** ratings for these soils. They can serve as a cross-check.

**Expected outcome:** underdrained or lined bioretention, swales, and detention will be the usual recommendation. Infiltration practices will be "possible after field testing" on a minority of lots, not the default.

## Data

| What | Source | Notes |
| --- | --- | --- |
| Map unit outlines | SDA `mupolygon`, `mupolygongeo.STIntersects(<study area box>)` | 2,537 polygons and 76 map units across Hinds (MS049), Madison (MS089), and Rankin (MS121) |
| Map unit summaries | `mapunit`, `muaggatt` | `muname`, `hydgrpdcd`, `drclassdcd`, `wtdepannmin`, `brockdepmin`, `flodfreqdcd`, `flodfreqmax` |
| Components | `component` | `compname`, `compkind`, `comppct_r`, `majcompflag`, `hydgrp`, `drainagecl`, `hydricrating` |
| Horizons | `chorizon`, `chtexturegrp` | `hzdept_r`, `hzdepb_r`, `ksat_r` (µm/s), `lep_r`, `claytotal_r`, `texture` |
| Restrictive layers | `corestrictions` | `reskind`, `resdept_r` |
| Water table | `cosoilmoist` (`soimoiststat = 'Wet'`), with `muaggatt.wtdepannmin` as a fallback | Shallowest depth to saturation in any month |
| Flooding | `comonth.flodfreqcl`, `muaggatt.flodfreqmax` | None, very rare, rare, occasional, frequent, very frequent |
| NRCS ratings (cross-check) | `cointerp`, `mrulename` in ('ENG - Shallow Infiltration Systems', 'ENG - Deep Infiltration Systems') | Rating class and the reasons NRCS gives |
| Survey date | `sacatalog.saverest` | Shown in outputs so readers know how old the soil data is |

Access: POST SQL to `https://sdmdataaccess.sc.egov.usda.gov/Tabular/post.rest` with `{"query": ..., "format": "JSON+COLUMNNAME"}`. Cache the results in `data/` and refetch only when the files are deleted, the same pattern as `public_layers.py`.

## Method

### 1. Soil profile for each lot

- **Use the lot's parcel outline, not its point.** Merge the parcel's pieces (the same merge `parcels.area_sqft` already does) and intersect the result with the map unit outlines.
- **Dominant map unit**: the one covering the most of the parcel. Flag **mixed soils** when a second map unit covers 25% or more of the parcel and falls into a different suitability class.
- **Components**: use the major components (`majcompflag = 'Yes'`) of the dominant map unit, weighted by `comppct_r`. In an "X-Urban land complex", the named soil (X) stands in for the native soil, and the Urban land share is reported as a fill and compaction risk.
- **Horizons**: look only at the depth that matters, from the surface to **150 cm**. Within that depth:
  - The **limiting Ksat** is the lowest horizon Ksat.
  - The **LEP** is the highest horizon LEP.
  - **Texture** is reported for the surface horizon and for the limiting horizon.

### 2. Soil properties and proposed thresholds

The thresholds are proposed defaults, to be kept in `settings.py`. Confirm them against whatever stormwater design manual the city adopts.

| Property | Good for infiltration | Limited | Severe |
| --- | --- | --- | --- |
| Hydrologic soil group | A, B | C | D, and any dual group (A/D, B/D, C/D), treated as D because of a high water table |
| Limiting Ksat, 0–150 cm | ≥ 3.5 µm/s (≥ 0.5 in/hr) | 0.7–3.5 µm/s | < 0.7 µm/s (< 0.1 in/hr) |
| Seasonal high water table | ≥ 160 cm | 100–160 cm | < 100 cm |
| Restrictive layer (fragipan, bedrock, natric) | none, or ≥ 160 cm | 100–160 cm | < 100 cm |
| Drainage class | well, somewhat excessive, excessive | moderately well | somewhat poorly, poorly, very poorly |
| Flooding frequency | none, very rare | rare | occasional, frequent, very frequent |
| Shrink-swell, highest LEP | < 3% (low) | 3–6% (moderate) | ≥ 6% (high, or very high at ≥ 9%) |

Water table and restrictive layer depths assume a practice bottom about 1 m below grade plus the principles' **2 ft (61 cm)** separation. That makes about 160 cm "good"; both numbers are settings. Ksat from SSURGO is an estimate from soil texture and structure; a design infiltration rate needs a field test, usually divided by a safety factor of 2.

### 3. Infiltration class

Each lot's soil gets the **worst** class among its properties:
- **Infiltration feasible**: every property is "good".
- **Partial infiltration**: nothing is "severe", or the only severe property is group C/D or B/D *and* the water table is 100 cm or deeper.
- **Infiltration not recommended**: anything else is "severe".
- **Unknown**: pure Urban land, or no horizon data.

### 4. Practice recommendations

The practices are ranked for each lot. The other inputs are things the map already knows: slope from the elevation grid, lot size, brownfield tier, and whether the lot is inside a FEMA flood zone or drainage report cluster or uphill of one.

| Infiltration class | Recommended practices, best first |
| --- | --- |
| Feasible | Rain garden (any size); infiltration basin (slope ≤ 15%, lot ≥ 10,000 sq ft); infiltration trench (narrow lots, or slopes over 15%) |
| Partial | Bioretention with an underdrain and internal water storage (a raised underdrain outlet, so the bottom layer still soaks in); vegetated swale on slopes |
| Not recommended | Lined bioretention with an underdrain; vegetated swale for conveyance; dry detention basin on larger lots |
| Unknown | Bioretention with an underdrain, which works whether or not the soil drains; the underdrain can be capped if field tests show good infiltration |

**Overrides and additions:**
- **Wet soils are an opportunity.** Where the water table is under 100 cm and the soil is poorly or very poorly drained, or rated hydric, add a **retention (wet) pond** on lots of 0.5 acre or more. Add a **constructed wetland** where the lot is also inside a FEMA flood zone or has occasional or more frequent flooding. Both answer the open question in the principles about wetlands in flood zones.
- **Likely brownfield**: never infiltration. Use lined practices with an underdrain only, or detention with a liner.
- **Possible brownfield**: keep the recommendation, but require soil sampling before anything that infiltrates.
- **Shrink-swell of 6% or more**: no infiltration within a setback of structures and pavement (proposed **10 ft**). On small lots, which can't keep that setback, use lined practices.
- **Slope over 15%**: basins become swales or terraced bioretention, following the README's basin-versus-bioswale rule.

Each lot always ends with at least one practice. Add a check that fails the build if any bioretention lot has none.

### 5. Limiting properties and field checks

Each lot gets a plain-language explanation built from the properties that set its class. For example: *"Seasonal water table at 46 cm above a fragipan (Loring silt loam); very high shrink-swell in the subsoil (LEP 17%)."*

Field checks are flagged by these rules:

| Flag | When |
| --- | --- |
| Infiltration test | Before designing any practice that infiltrates, partial or full |
| Soil boring for water table and fragipan depth | Water table or restrictive layer within 160 cm |
| Fill and compaction check | Urban land component, a building on record, or a structure fire case |
| Contamination sampling | Possible or likely brownfield |
| Foundation and pavement setback | LEP of 6% or more |
| Confirm soil type | Pure Urban land, or mixed soils across the parcel |
| Outlet and backwater check | Occasional or more frequent flooding, or inside a FEMA flood zone |

### 6. Confidence

Report confidence as **High**, **Medium**, or **Low**:
- **High**: a mapped soil, one map unit, and no Urban land.
- **Medium**: an Urban land complex, or mixed soils.
- **Low**: pure Urban land, no horizon data, or a lot smaller than the map's level of detail. Most blighted lots will be Medium.

## Outputs

- **`data/lot_soils.csv`**, one row per blighted lot:
  - Soil: map unit, dominant component, Urban land %, group, limiting Ksat (µm/s and in/hr), surface and limiting textures, drainage class, water table depth, restrictive layer kind and depth, flooding frequency, and LEP class.
  - Recommendation: infiltration class, recommended practices, limiting properties, field checks, and confidence.
- **Map popups**: keep the existing rule that the suggested use and why come first.
  - **Suggested use**: names the practice, e.g. "Bioretention: lined rain garden with underdrain".
  - **Why**: adds the soil reason after the flood reason.
  - **New fields**: "Soil" (e.g. "Loring silt loam, group D, water table 46 cm, fragipan 46 cm") and "Field checks".
  - The rain garden at a priority park site gets the same practice treatment.
- **Optional layer, off by default**: SSURGO map units shaded by infiltration class, for context.

## Implementation steps

1. **`soils.py`** (new):
   - Run the SDA queries above for the study area box and cache them as `data/ssurgo_mupolygons.geojson` and `data/ssurgo_soils.json`.
   - Build one summary per map unit with the 0–150 cm horizon rules.
   - `lot_soils(lot_shapes)` returns each lot's profile, mixed-soil flag, and confidence.
2. **`parcels.py`**: split the parcel-merging step out of `area_sqft` into `parcel_shapes(lot_parcels, parcel_layer)`, so `area_sqft` and `soils.py` both use it.
3. **`gsi.py`** (new): `infiltration_class(profile)` and `recommend(profile, slope, sqft, brownfield, flood_areas)` return the practices, limiting properties, and field checks. Keeping the rules apart from the data keeps them easy to read and to tune.
4. **`settings.py`**: the thresholds above, the 150 cm evaluation depth, the practice depth, the 61 cm separation, the 10 ft shrink-swell setback, and the minimum lot sizes for basins and ponds.
5. **`map.py`**:
   - Put the practice in "Suggested use" and add the soil reason to "Why".
   - Add the "Soil" and "Field checks" popup fields.
   - Write `data/lot_soils.csv`.
   - Optionally add the soil layer.
6. **Docs**: turn this plan into a built record, as the other plans are, with the actual results and limitations.

## Verification

- **Spot-check 5 lots** against Web Soil Survey (one each on Loring, Siwell, Byram, Riedtown, and pure Urban land). Their map unit, group, water table, and restrictive layer should match.
- **Coverage**: every Bioretention Suggested lot and every rain garden park site has at least one practice. The build fails otherwise.
- **Cross-check against NRCS**: lots rated "Infiltration feasible" should not be "Very limited" in the NRCS Shallow Infiltration Systems rating. List any disagreements and explain them.
- **Sanity checks**:
  - Counts by infiltration class should roughly follow the planning figures above.
  - No likely brownfield is recommended for infiltration.
  - Lots with a water table under 61 cm get no infiltration.
- **Existing results unchanged**: the flow tracing, park, and housing counts stay the same, because this plan only chooses practice types.

## Known limitations

- **SSURGO is a neighborhood-scale map.** Soil surveys are usually mapped at 1:12,000 to 1:24,000, and a map unit often covers several acres, while the median blighted lot is about 10,600 sq ft. A lot's soil is an estimate from its surroundings.
- **Urban soils differ from the survey.** Grading, fill, demolition debris, and compaction from past buildings often lower infiltration well below the mapped Ksat. The Urban land share of a complex has no soil data at all.
- **Contamination isn't in SSURGO.** It comes from the brownfield screening (see [brownfield_plan.md](brownfield_plan.md)), which is itself screening, not an assessment.
- **Perched water tables vary by season.** Fragipan water tables are often highest in winter and spring, so a summer boring can miss them.
- **Thresholds are proposed, not adopted.** They follow common practice, but they should be confirmed against the design manual the city uses.
- **Practice sizing isn't modeled.** This plan picks practice *types*; sizing needs drainage area and design storm calculations.

## Open questions

1. Which stormwater design manual and thresholds should the project adopt? For example, a minimum design infiltration rate, the water table separation, and the shrink-swell setback.
2. What minimum lot sizes should apply to infiltration basins, detention basins, wet ponds, and constructed wetlands?
3. Should soil profiles show on every blighted lot's popup, or only on lots with a stormwater suggestion?
4. Should SSURGO flooding frequency become a third flood risk area for flow tracing, alongside FEMA zones and drainage report clusters?

# Soil Suitability for Green Stormwater Infrastructure

> **Status: planned, not built.** Data access and the Jackson figures below were checked against USDA Soil Data Access on 2026-12-14.

Supports **Priority 1: Green Floodwater Infrastructure** in *Land Reuse Principles – Draft 1*. That principle says to place retention basins on flat ground and bioswales on steeper ground, to keep plant roots two feet above the seasonal high water table, and to use impermeable liners in brownfields. Today the map decides *where* bioretention goes, from flow tracing (see [flow_tracing_plan.md](flow_tracing_plan.md)), but not *what kind*. This plan uses USDA NRCS SSURGO soil data to recommend a stormwater practice type for each lot, explain which soil properties limit it, and flag what must be checked in the field.

## Guiding rules

- **Poor infiltration narrows the choice of practice; it never rules a lot out.** When soils can't take water, the recommendation moves from infiltration to filtration (an underdrain or a liner). It does not move to "none".
- **A lot can still be a poor bioretention site for other reasons.** It may sit in a creek floodplain, be too steep, or receive too little runoff to be worth treating. The flowchart below names these sites and gives each a better use, instead of forcing bioretention onto them.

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

**Expected outcome:** underdrained or lined bioretention will be the usual recommendation. Infiltration practices will be "possible after field testing" on a minority of lots, not the default.

The 2,491 lots now marked Bioretention Suggested were also checked during planning for slope, size, and upstream drainage (see the flowchart's expected counts below). They are mostly gentle, typical-size lots:
- **Slope** (median across the parcel): 1,681 are 5% or less, 809 are 5–15%, and 1 is steeper.
- **Size**: 139 are under 5,000 sq ft, 2,105 are 5,000–20,000 sq ft, and 247 are 20,000 sq ft or more.
- **Upstream drainage**: 41% drain less than twice their own area, so they mostly catch their own rain.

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
| Parcel slope | Existing 5 m elevation grid | Median percent grade of the cells inside the parcel. More stable than the current single-point slope in `parks.slope_percent` |
| Upstream drainage area | Existing flow direction grid (`data/jackson_flow_direction_5m.tif`) and pysheds flow accumulation | Largest drainage area flowing through any cell of the parcel. Takes about 3 seconds for the whole grid |
| Flood position | `data/lot_flow.csv` | Whether the lot is inside a FEMA flood zone or a drainage report cluster, or only upstream of one |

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

### 4. Decision flowchart

The flowchart applies to every lot that flow tracing places in or upstream of a flood risk area: a FEMA flood zone or a drainage report cluster. It asks five questions in order:
1. **Questions 1–3 find poor bioretention sites** (red or amber). These lots are released to housing and parks where they qualify (section 4a); otherwise they get the better use the box names.
2. **Question 4 picks the bioretention form**, from slope and lot size.
3. **Question 5 picks the variant**, from soil and contamination.

Thresholds are proposed defaults, to be kept in `settings.py`.

```mermaid
flowchart TD
    S["Lot in or upstream of a flood risk area<br/>(FEMA flood zone or drainage report cluster)"] --> Q1{"1. Inside a FEMA flood zone,<br/>or wet soil?"}
    Q1 -- Yes --> Q1b{"Lot 20,000 sq ft or more?"}
    Q1b -- Yes --> N1["NOT bioretention:<br/>constructed floodplain wetland"]
    Q1b -- No --> N2["NOT bioretention:<br/>flood-tolerant planting<br/>(native trees, wet meadow)"]
    Q1 -- No --> Q2{"2. Parcel slope over 25%?"}
    Q2 -- Yes --> N3["NOT bioretention:<br/>stabilize the slope<br/>with trees and native plants"]
    Q2 -- No --> Q3{"3. Upstream drainage area under<br/>2 times the lot's own area?"}
    Q3 -- Yes --> W1["WEAK candidate:<br/>plant trees or meadow, unless a curb cut<br/>can bring street runoff in"]
    Q3 -- No --> Q4{"4. Parcel slope over 15%?"}
    Q4 -- Yes --> F1["Bioswale with check dams"]
    Q4 -- No --> Q4b{"Lot size"}
    Q4b -- "under 5,000 sq ft" --> F2["Rain garden"]
    Q4b -- "5,000 to 20,000 sq ft" --> F3["Bioretention cell"]
    Q4b -- "20,000 sq ft or more" --> F4["Bioretention basin<br/>(several cells and a forebay)"]
    F2 & F3 & F4 --> T["If the slope is 5 to 15%,<br/>terrace the cells across the slope"]
    F1 & T --> Q5{"5. Soil and contamination"}
    Q5 -- "Likely brownfield" --> V1["Lined, with an underdrain"]
    Q5 -- "Soil: infiltration feasible" --> V2["Infiltrating, no underdrain"]
    Q5 -- "Soil: partial" --> V3["Underdrain with internal water storage"]
    Q5 -- "Soil: not recommended or unknown" --> V4["Underdrain; lined if shrink-swell is high<br/>near buildings or pavement"]

    classDef no fill:#fde2e2,stroke:#ec4647,color:#191919
    classDef weak fill:#fff3d6,stroke:#f2a600,color:#191919
    classDef good fill:#dff5e3,stroke:#008a17,color:#191919
    class N1,N2,N3 no
    class W1 weak
    class F1,F2,F3,F4,T,V1,V2,V3,V4 good
```

**The same steps in words:**

1. **Floodplain or wet soil → not bioretention.** This is the **floodplain rule**: a lot *inside* a FEMA flood zone (the 100-year floodplain) is not a bioretention site, even though flow tracing marks it as one today. Lots *upstream* of a FEMA zone are unaffected and continue down the flowchart. "Wet soil" means a seasonal water table within 30 cm, a poorly or very poorly drained soil, or frequent flooding in SSURGO.
   - **Why not bioretention:** in a creek floodplain, the creek overflowing is what floods the lot. A bioretention cell there is submerged and silted in by the floods it is meant to help, and it adds little storage compared with the floodplain itself. Wet soils keep a cell saturated, so it can't drain between storms.
   - **Better use:** on lots of 20,000 sq ft or more, a **constructed floodplain wetland**, which answers the principles' open question about wetlands in flood zones. On smaller lots, **flood-tolerant planting** (native trees and wet meadow) with no excavation.
   - Lots inside only a drainage report cluster stay in the flowchart. Those clusters mark local ponding, which bioretention is built to catch.
2. **Steep → not bioretention.** On a parcel slope over 25%, a ponding practice erodes and risks slope failure. **Better use:** stabilize the slope with trees and native plants.
3. **Little runoff reaches it → weak candidate.** The test is whether the upstream drainage area (the land whose surface water flows across the lot, the lot included) is less than **2 times** the lot's own area.
   - **What the ratio means:** it is not a flooding threshold. It measures how much water a bioretention practice on the lot would get to treat. A ratio of 1 means only rain falling on the lot itself. A ratio of 2 means as much water arrives from neighbors as falls on the lot. Below 2, most of what a practice would catch is the lot's own rain, which trees or a meadow absorb just as well.
   - **What the map uses now:** a stricter test, an **effective** drainage area (weighted by runoff) of at least **2 times** the lot (`MIN_EFFECTIVE_DRAINAGE_RATIO`), about 5 times in plain area, except that lots inside a FEMA flood zone are exempt (see [flow_tracing_plan.md](flow_tracing_plan.md)). The 2 here, and the counts in this plan, are from before that choice.
   - **Why 2 and not 1.5:** no design manual sets this number. 2 is the point where upstream water at least equals the lot's own, which is an easy rule to explain. At 1.5, about 160 fewer lots would be called weak. A better test would use the *paved* area upstream, since roofs and streets make most urban runoff; that needs building and pavement outlines, which the project doesn't have yet.
   - **Better use:** trees or a meadow, which soak up that rain with no construction.
   - **Exception:** the elevation grid can't see curbs and storm drains. If a **curb cut** could bring street runoff onto the lot, it may still be a good site, so this is a field check rather than a final no.
4. **Form, from slope and size.**

   | Parcel slope | Under 5,000 sq ft | 5,000–20,000 sq ft | 20,000 sq ft or more |
   | --- | --- | --- | --- |
   | 0–5% | Rain garden | Bioretention cell | Bioretention basin: several cells and a forebay to settle sediment |
   | 5–15% | Terraced rain garden | Terraced bioretention cells | Terraced bioretention basin |
   | 15–25% | Bioswale with check dams | Bioswale with check dams | Bioswale with check dams |

   This follows the README's rule: basins on slopes up to 15%, bioswales on steeper ground. Above 25%, step 2 has already set the lot aside.
5. **Variant, from soil and contamination.** The infiltration class comes from step 3 of the method above.

   | Condition | Variant |
   | --- | --- |
   | Likely brownfield | **Lined, with an underdrain.** No infiltration, whatever the soil |
   | Infiltration feasible | **Infiltrating**, with no underdrain |
   | Partial infiltration | **Underdrain with internal water storage.** A raised underdrain outlet, so the bottom layer still soaks in |
   | Not recommended, or unknown | **Underdrain.** It works whether or not the soil drains, and can be capped if field tests show good infiltration. Make it **lined** where the highest LEP is 6% or more within 10 ft of a building or pavement |
   | Possible brownfield | Choose as above, but test the soil before building anything that infiltrates |

   On bioretention basins whose soil is "not recommended", a **dry detention basin with a planted forebay** is an alternative if the lot needs more storage than filtration can give.

**Each lot ends at exactly one box.** Add a check that fails the build if any lot in or upstream of a flood risk area has no outcome.

**Expected counts** for the 2,491 lots now marked Bioretention Suggested, estimated during planning from each lot's point, parcel slope, size, and the flow results:

| Outcome | Lots |
| --- | --- |
| Not bioretention: floodplain wetland (FEMA zone, 20,000 sq ft or more) | 33 |
| Not bioretention: flood-tolerant planting (FEMA zone, smaller lots) | 433 |
| Not bioretention: too steep | 0 |
| Weak candidate: little runoff reaches it | 932 |
| Bioswale | 0 |
| Rain garden (13 of them terraced) | 47 |
| Bioretention cell (344 of them terraced) | 927 |
| Bioretention basin (33 of them terraced) | 119 |

That is **1,093 good candidates, 932 weak ones, and 466 better used as floodplain wetland or planting**. No lot is wet by soil alone; all 466 are inside a FEMA flood zone. 22 likely brownfields are spread across the outcomes; any that stay bioretention get the lined variant.

### 4a. Lots that aren't bioretention sites go to other uses

A lot that ends at a red or amber box (floodplain, too steep, or weak) is **released**. It no longer counts as a bioretention lot, so it goes through the park and housing rules like any other blighted lot. Each lot's suggested use is the first of these that fits:

1. Priority park site (with a rain garden only if the lot is a good bioretention candidate)
2. Bioretention (good candidates only)
3. Housing or park
4. Pocket park
5. The flowchart's alternative: floodplain wetland, flood-tolerant planting, slope stabilization, or trees and meadow
6. None yet

The housing rule's own checks still apply, so a released lot inside a FEMA flood zone can become a park, wetland, or planting, but not housing. To keep that consistent, the floodplain rule and the housing rule must use the same flood zone test. Today flow tracing uses the 5 m grid and housing uses the parcel point, so a lot on the edge of a zone can be counted inside by one and outside by the other.

**Expected effect**, estimated during planning with 100 priority parks:

| | Now | With released lots |
| --- | --- | --- |
| Bioretention Suggested | 2,491 | 1,093 |
| Housing or Park Suggested | 240 | about 559 (318 of the new ones are weak bioretention lots) |
| Pocket Park Suggested | 25 | about 48 |
| Priority park sites with a rain garden | 78 of 100 | 34 of 100 (the same 100 sites) |
| Released lots with no park or housing use | | about 559 trees or meadow, about 452 floodplain wetland or planting |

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
| Floodplain permit | Any excavation or grading inside a FEMA flood zone |
| Curb cut or street runoff | Weak candidate (little runoff reaches the lot) |
| Outlet for the underdrain | Any variant with an underdrain: a storm drain or ditch lower than the underdrain must be nearby |

### 6. Confidence

Report confidence as **High**, **Medium**, or **Low**:
- **High**: a mapped soil, one map unit, and no Urban land.
- **Medium**: an Urban land complex, or mixed soils.
- **Low**: pure Urban land, no horizon data, or a lot smaller than the map's level of detail. Most blighted lots will be Medium.

## Outputs

- **`data/lot_soils.csv`**, one row per blighted lot:
  - Soil: map unit, dominant component, Urban land %, group, limiting Ksat (µm/s and in/hr), surface and limiting textures, drainage class, water table depth, restrictive layer kind and depth, flooding frequency, and LEP class.
  - Site: parcel slope and upstream drainage area.
  - Recommendation: the flowchart outcome, form, variant, infiltration class, limiting properties, field checks, and confidence.
- **Map popups**: keep the existing rule that the suggested use and why come first.
  - **Suggested use**: the first use that fits, in the order of section 4a, e.g. "Bioretention cell: underdrain with internal water storage", "Housing or park", "Floodplain wetland", or "Trees or meadow".
  - **Why**: the answers that led there, e.g. "Water flows 140 m downhill into a FEMA flood zone. 8,500 sq ft on a 3% slope. Loring silt loam: water table at 46 cm above a fragipan, so it needs an underdrain."
  - **New fields**: "Soil" (e.g. "Loring silt loam, group D, water table 46 cm, fragipan 46 cm") and "Field checks".
  - The rain garden at a priority park site gets the same practice treatment.
- **Map layers**:
  - Bioretention Suggested keeps only the good candidates.
  - Released lots that become housing, pocket parks, or priority parks appear in those existing layers.
  - The rest get two new layers, styled to match the scheme: "Floodplain Wetland or Planting" (blue family) and "Trees or Meadow" (green family).
- **Optional layer, off by default**: SSURGO map units shaded by infiltration class, for context.

## Implementation steps

1. **`soils.py`** (new):
   - Run the SDA queries above for the study area box and cache them as `data/ssurgo_mupolygons.geojson` and `data/ssurgo_soils.json`.
   - Build one summary per map unit with the 0–150 cm horizon rules.
   - `lot_soils(lot_shapes)` returns each lot's profile, mixed-soil flag, and confidence.
2. **`parcels.py`**: split the parcel-merging step out of `area_sqft` into `parcel_shapes(lot_parcels, parcel_layer)`, so `area_sqft` and `soils.py` both use it.
3. **`flow.py`**:
   - Add `upstream_area(parcel_shapes)`, the flow accumulation over the existing flow direction grid.
   - Add `parcel_slope(parcel_shapes)`, the median grade inside each parcel.
4. **`gsi.py`** (new):
   - `infiltration_class(profile)`.
   - `decide(lot)`, one function whose `if` steps mirror the five flowchart questions in order. It returns the outcome, form, variant, the reasons for each answer, and field checks.
   - Keeping the rules apart from the data keeps them easy to read, tune, and compare against the diagram.
5. **`settings.py`**: the soil thresholds above, plus the flowchart's:
   - steep cutoff (25%), swale cutoff (15%), and terrace cutoff (5%);
   - lot size breaks (5,000 and 20,000 sq ft);
   - upstream area ratio (2);
   - wet-soil water table depth (30 cm);
   - the 150 cm evaluation depth, the practice depth, the 61 cm separation, and the 10 ft shrink-swell setback.
6. **`map.py`**:
   - Put the flowchart outcome in "Suggested use" and its reasons in "Why".
   - Add the "Soil" and "Field checks" popup fields.
   - Pass only good bioretention candidates to `parks.suggest_uses` as `needs_bioretention`, so released lots can become housing, pocket parks, or rain-garden-free priority parks.
   - Add the suggested-use order from section 4a to `suggested_uses`, and add the two new layers.
   - Write `data/lot_soils.csv`.
   - Optionally add the soil layer.
7. **Docs**: turn this plan into a built record, as the other plans are, with the actual results and limitations.

## Verification

- **Spot-check 5 lots** against Web Soil Survey (one each on Loring, Siwell, Byram, Riedtown, and pure Urban land). Their map unit, group, water table, and restrictive layer should match.
- **Coverage**: every lot in or upstream of a flood risk area, and every rain garden park site, ends at exactly one flowchart box. The build fails otherwise.
- **Flowchart matches the code**: walk 6 hand-picked lots through the diagram on paper and compare with `gsi.decide`: one floodplain lot of each size, one weak lot, one terraced cell, one basin, and one likely brownfield.
- **Cross-check against NRCS**: lots rated "Infiltration feasible" should not be "Very limited" in the NRCS Shallow Infiltration Systems rating. List any disagreements and explain them.
- **Sanity checks**:
  - Counts by infiltration class should roughly follow the planning figures above.
  - No likely brownfield is recommended for infiltration.
  - Lots with a water table under 61 cm get no infiltration.
  - Outcome counts roughly follow the expected counts table.
- **Released lots behave as planned**:
  - The 100 priority park sites and the residents they reach stay the same; only their rain garden flags change.
  - Housing and pocket park counts rise roughly as in the section 4a table.
  - No released lot inside a FEMA flood zone is suggested for housing.

## Known limitations

- **SSURGO is a neighborhood-scale map.** Soil surveys are usually mapped at 1:12,000 to 1:24,000, and a map unit often covers several acres, while the median blighted lot is about 10,600 sq ft. A lot's soil is an estimate from its surroundings.
- **Urban soils differ from the survey.** Grading, fill, demolition debris, and compaction from past buildings often lower infiltration well below the mapped Ksat. The Urban land share of a complex has no soil data at all.
- **Contamination isn't in SSURGO.** It comes from the brownfield screening (see [brownfield_plan.md](brownfield_plan.md)), which is itself screening, not an assessment.
- **Perched water tables vary by season.** Fragipan water tables are often highest in winter and spring, so a summer boring can miss them.
- **Thresholds are proposed, not adopted.** They follow common practice, but they should be confirmed against the design manual the city uses.
- **Practice sizing isn't modeled.** This plan picks practice *types*; sizing needs drainage area and design storm calculations.

## Open questions

Decided on 2026-12-14: lots that aren't bioretention sites are released to housing, parks, and other uses (section 4a).

1. Which stormwater design manual and thresholds should the project adopt? For example, a minimum design infiltration rate, the water table separation, and the shrink-swell setback.
2. What minimum lot sizes should apply to infiltration basins, detention basins, wet ponds, and constructed wetlands?
3. Should soil profiles show on every blighted lot's popup, or only on lots with a stormwater suggestion?
4. Should SSURGO flooding frequency become a third flood risk area for flow tracing, alongside FEMA zones and drainage report clusters?
5. Are the flowchart thresholds right? The steep cutoff is 25%, the upstream area ratio is 2 times the lot (see step 3 for why), and the size breaks are 5,000 and 20,000 sq ft.
6. Should the floodplain rule apply to drainage report clusters too? It currently applies only inside FEMA zones, since the clusters mark local ponding that bioretention handles well.

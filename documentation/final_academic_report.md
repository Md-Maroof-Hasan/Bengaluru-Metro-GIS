# Network-Based Last-Mile Accessibility and Population Coverage Analysis of Bengaluru Metro Using GIS

**Academic report draft**
[Institution and department] · [Course and section] · [Instructor]
[Team member names and identifiers] · [Submission date]

## Abstract

This GIS study compares straight-line and pedestrian-network accessibility for three stations on Bengaluru Metro’s Purple Line. A 21.96 km² evaluation area around Halasuru, Indiranagar and Swami Vivekananda Road contains an estimated 432,704 people based on the 2025 GHS-POP projection. Matched-origin straight-line coverage is 36.67% at 800 m and 56.35% at 1,200 m. Modelled walking coverage is 23.61% and 41.98%, respectively. Population-weighted agreement is 86.56% and 85.94% among origins with a known network classification. An unverified 5.74 m Halasuru link accounts for much of the model’s threshold coverage. Removing it makes the only mapped Halasuru gate unreachable from the sampled origins. A larger routing extent improves general reachability but leaves the two threshold estimates unchanged. The results identify where model assumptions and field observations matter most.

## Introduction, problem and objectives

A proximity buffer is easy to draw and communicate. A pedestrian journey must follow permitted links and reach a station entrance. Missing crossings, separated levels, incomplete mapping and detours can change who appears to be within a convenient walking distance. This project measures the difference between geometric proximity and walking on a prepared pedestrian graph, allocates accessibility estimates to population cells, and assesses which modelling choices drive the findings.

The objectives are to construct and validate a pedestrian network, compare straight-line and walking distances at 800 m and 1,200 m, estimate population coverage without counting overlapping station catchments twice, use agreement metrics with explicit denominators, and test sensitivity to origin links, provisional connectors and routing extent. The scope covers these three stations and walking to their mapped gates. Ridership, feeder services, journey times and causal effects are outside the analysis.

## Study area, datasets and tools

The study boundary is the union of 2 km station buffers. There are nine mapped gates across the three stations. EPSG:32643 gives distances in metres and projected areas in square metres. Geographic coordinates and native source rasters retain their original CRS in the archived records.

| Dataset | Provenance | Use |
| --- | --- | --- |
| Streets, paths, stations and entrances | OpenStreetMap contributors, Karnataka snapshot 27 November 2026 at 00:46:35 UTC, retrieved 28 November 2026 | Geometric and directed pedestrian analysis |
| Wider walking roads | Reference-complete highway clip from the same checksum-matched Karnataka PBF | 500 m, 1,000 m and 2,000 m routing extensions |
| Population | European Commission JRC GHS-POP R2023A V1.0, 2025 projection, tile R8_C26, native 100 × 100 m grid, retrieved 3 December 2026 | Estimated residents per raster cell, area-weighted to the study |
| Gate corroboration | OSM stop-area relations, BMRCL schematic network and CSTEP survey where applicable | Station association and field review context |

Python, NetworkX and OSMnx represent and route the pedestrian graph. GeoPandas, Shapely and Rasterio process spatial geometry and counts. Jupyter displays reproducible evidence, Matplotlib generates figures and QGIS displays the portable map project. [Data sources and licences](data_sources.md) · [Population manifest](../data/raw/population/source_metadata.json)

## Preprocessing and workflow

Raw OSM features are screened for retained pedestrian ways, direction, access and valid geometry. The v2 handoff replays three explicitly provisional gate links as reverse arc pairs. The native population pixel counts are retained. Each cell footprint is transformed to the metric CRS and clipped to the study boundary. The model estimates the population in a clipped portion using its area fraction. A point representing the clipped portion is matched to an eligible mapped surface node within 100 m. Separate statuses record valid zeros, missing population, unlinked origins and linked origins with no route. [Preparation audit](T1_T2_Final_Audit.md) · [Population methodology](teammate3_methodology.md)

```mermaid
flowchart TD
    A[Public OSM and GHS-POP datasets] --> B[Preprocess and validate geometry and provenance]
    B --> C[Map station entrances and pedestrian links]
    C --> D[Construct directed pedestrian network]
    D --> E[Compute shortest paths to gates]
    B --> F[Project and clip population cells]
    E --> G[Classify network and straight-line accessibility]
    F --> G
    G --> H[Estimate combined and station population coverage]
    H --> I[Evaluate model agreement and walking detours]
    I --> J[Test connectors, origin linkage and routing extent]
    J --> K[Report findings and publish final GIS maps]
```

## Methods and mathematical formulations

For an origin $q_c$ and a set of gates $G$, define matched straight-line distance as $e_c=\min_{g\in G}\lVert q_c-g\rVert_2$ in the projected CRS. The routing estimate $n_c=s_c+\min_{g\in G}d^+(v_c,g)$ adds the assumed origin-to-node distance $s_c$ to the shortest directed path from matched node $v_c$. The path cost $d^+$ is the minimum sum of edge lengths in metres. Multi-source Dijkstra runs from the gates on the reversed graph to compute inbound distances. An absent route has no finite distance.

A matched origin is accessible under a method if its distance is at most threshold $t$. Let $p_c$ be the native estimated count and let $w_c=p_c A(c\cap S)/A(c)$ be its known population inside study area $S$. Coverage for a set of accessible cells $C_t$ is $100\sum_{c\in C_t}w_c/\sum_{c\,\mathrm{known}} w_c$. The area-weighted Euclidean alternative instead allocates $p_c A(c\cap S\cap B_t)/A(c)$ using the dissolved gate buffer $B_t$. Station results can overlap. The combined calculation uses a dissolved buffer or the nearest reachable gate.

For paired classifications with known network linkage, let $A,B,C,D$ be the cell counts or population weights for both accessible, direct-only, network-only and neither, respectively. Agreement is $(A+D)/(A+B+C+D)$. Jaccard overlap is $A/(A+B+C)$. Unknown linkage is reported separately. A known, linked origin with no graph route is modelled as outside the walking threshold. Reduction relative to Euclidean coverage is $100(E-W)/E$, where $E$ and $W$ use the same reported denominator and $E>0$. Circuity is $n/e$ for the same sampled road node and gate with $e>0$. The walking detour is $n-e$ in metres for that pair. Zero-denominator metrics remain missing. [Evaluation methodology](teammate4_methodology.md)

## Pedestrian network, Euclidean and walking accessibility

The baseline has 11,986 nodes, 27,324 directed edges and 393.91 km of physical road geometry after reciprocal-edge deduplication. It has 129 weak components. All nine gates lie in the largest baseline component, which has 10,831 nodes. Of 520 sampled road nodes, 300 have a graph route to some gate. At 800 m, 61 can reach any gate within the threshold and 58 can reach their nearest straight-line gate within it. At 1,200 m both counts are 99. The combined reachable road lengths are 98.65 km and 148.53 km, including only the reachable parts of partially traversable edges. These are road and sampled-node measures with separate denominators. The sample median same-gate circuity is 1.328 and the median detour is 356 m. [Network and study area](../outputs/final_analysis/maps/study_and_components.png) · [Accessibility map panels](../outputs/final_analysis/maps/walking_and_straight_line.png) · [Circuity](../outputs/final_analysis/charts/circuity.png)

## Population coverage and model agreement

The 2,313 evaluated population cells include 84 valid zeros and no missing population values. The total estimated population is 432,704.40. Model linkage succeeds for 416,768.35 estimated people. About 377,358.21 have a route to any included gate, and 39,410.14 are linked without a graph route. Another 15,936.05 have unknown network access because the closest eligible node exceeded the link cap.

| Threshold | Area-weighted Euclidean | Matched Euclidean | Walking | Matched gap |
| --- | ---: | ---: | ---: | ---: |
| 800 m | 158,590 (36.65%) | 158,691 (36.67%) | 102,153 (23.61%) | 56,538 people, 13.07 percentage points |
| 1,200 m | 244,876 (56.59%) | 243,816 (56.35%) | 181,645 (41.98%) | 62,170 people, 14.37 percentage points |

Relative to matched Euclidean coverage, the reductions are 35.63% and 25.50%. In the 800 m matrix, 299 cells fall within both thresholds, 240 within the direct threshold only, zero within walking only, and 1,367 outside both. At 1,200 m the counts are 517, 404, zero and 985. The 407 cells with failed links are excluded from both matrices. Population-weighted agreement is 86.56% and 85.94%, and Jaccard similarity is 0.646 and 0.756. Cell-weighted agreement is 87.41% and 78.80%, respectively. These are agreement statistics between two models. No observed reference labels or measured routes were available for prediction accuracy or error metrics. [Coverage maps](../outputs/final_analysis/maps/population_coverage.png) · [Weighted and cell matrices](../outputs/final_analysis/evaluation/agreement_heatmaps.png) · [Full tables](../data/results/final_analysis/)

## Station-wise results and sensitivity

| Station | 800 m matched direct / walking | 1,200 m matched direct / walking |
| --- | ---: | ---: |
| Halasuru | 117,862 / 69,785 | 205,290 / 141,233 |
| Indiranagar | 49,678 / 29,737 | 111,667 / 59,314 |
| Swami Vivekananda Road | 9,562 / 3,277 | 24,597 / 5,950 |

Halasuru has the largest baseline walking estimate, and it is sensitive to the provisional link. Swami Vivekananda Road has the largest matched relative gap, 65.73% and 75.81%. Its nearby estimated population is smaller, and 86 of 178 sampled origins with a closest direct gate at that station lie outside the weak component containing gates. The separation can arise from the completeness and topology of the mapped network, including clipping. [Station comparison](../outputs/final_analysis/maps/station_comparison.png)

The eight connector scenarios keep origin links fixed. Removing the Halasuru arc pair alone isolates its only mapped entrance and leaves route existence to at least one station unchanged. Combined coverage falls to 32,368 and 59,770 because replacement routes to other stations can exceed the thresholds. Removing all three pairs gives 7.48% and 13.81% coverage. The two Swami Vivekananda Road connectors have much smaller individual effects on combined coverage. Their gate locations and levels still merit local review. [Halasuru detail](../outputs/final_analysis/sensitivity/halasuru_detail.pdf) · [Evidence and exact field coordinates](halasuru_connector_review.md)

Nearest-node link limits of 50–150 m give 22.46–23.62% coverage at 800 m and 38.63–42.03% at 1,200 m. Nearest-edge origin projection with a 100 m limit gives 24.03% and 42.32%, preserving directed travel from the projected point. The expanded routing case keeps the population area, gates, provisional edits and accepted origin links fixed. At +500 m, 335 rather than 300 sampled road nodes can route, and an additional 2,124 estimated people have a route. No origin changes either distance-threshold population estimate across +500, +1,000 or +2,000 m. The checked snapshot and fixed-link scenarios define the scope of this result. [Linking and connector plots](../outputs/final_analysis/sensitivity/connector_and_linking.png) · [Boundary experiment](../outputs/final_analysis/sensitivity/boundary_sensitivity.pdf)

## Validation, limits and improvement priorities

A clean offline run regenerated the source preparation, curated graph, T2 routing, population analysis and final audit. Tests and independent numerical checks validate inputs, population weights, completeness of matrices, coverage counts and directed shortest paths. The final audit verifies that each baseline arc is present with identical metric geometry and length in every expanded graph. GIS and code correctness do not establish local physical access. [Completion audit](final_completion_audit.md)

The population raster is a projection with a uniform within-cell assumption. Origin links are approximations. OSM can omit walkable connections or contain outdated or incomplete access and level information. Prioritize a field visit to the Halasuru sidewalk-to-gate gap, document operating gates and grade-separated routes, and then revisit populated disconnected or failed-link cells. Include the baseline and conservative scenarios in the presentation. The coverage figures estimate population near modelled routes and cannot establish ridership or the benefit of a particular intervention. [Field and interpretation limits](final_project_limitations.md)

## Conclusion

The walking graph estimates substantially lower coverage than matched straight-line distance for both thresholds. The result is most defensible when combined with the model agreement denominators, plausible alternative scenarios and explicit gate uncertainty. Local geographic verification is particularly important before using the Halasuru estimate beyond this academic study.

## References, reproducibility and contributions

- OpenStreetMap contributors. Archived Karnataka snapshot of 27 November 2026. ODbL. [Source archives and feature evidence](data_sources.md) · [OSM attribution and licence](https://www.openstreetmap.org/copyright)
- European Commission Joint Research Centre. GHS-POP R2023A V1.0, 2025 population projection. CC BY 4.0. [Official dataset](https://human-settlement.emergency.copernicus.eu/ghs_pop2023.php) · [Source manifest](../data/raw/population/source_metadata.json)
- CSTEP infrastructure integration field survey, SV Road gate maps and descriptions. BMRCL’s schematic route map supplies station context. [CSTEP survey](https://web.cstep.in/drupal/sites/default/files/2020-06/2_Infrastructure_Integration_KEA_Addressed.pdf#page=42) · [BMRCL schematic route map](https://english.bmrc.co.in/schematic-route-map/)

Install the project requirements and run `python -m scripts.reproduce_project --output-root ./submission-run` from the checkout. The executed master notebook, individual notebooks and offline HTML report are in the repository. [Reproduction and notebooks](../README.md) · [Demonstration guide](project_demo_guide.md)

| Teammate | Repository scope |
| --- | --- |
| 1 | Source acquisition, GIS preparation, station and entrance records, graph construction |
| 2 | Directed Dijkstra routing, Euclidean buffers, traversable edge portions, origin comparisons |
| 3 | GHS-POP preprocessing, area weights, population linkage and coverage |
| 4 | Integrated analysis, model agreement, sensitivity experiments, final maps and validation |

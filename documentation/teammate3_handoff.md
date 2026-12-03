# Teammate 4 handoff

## Which files to use

Use the population results from the Teammate 3 branch and the same three stations and nine entrances from the inherited processed handoff. Open the GeoPackages in QGIS, choose the named layers, and use **EPSG:32643** as the project CRS. Add the T1 study boundary, linked entrances and station points. Add `walking_edges` from `walking_network_snapped.gpkg` as low-contrast context. The accessibility layers contain clipped population-cell polygons. [T1 input layers](../data/processed/) · [T3 geographic files and tables](../data/results/population/)

| GeoPackage | QGIS layer | Geometry and purpose |
| --- | --- | --- |
| `population_grid.gpkg` | `population_grid` | Full source cell footprints for cells that overlap the study area |
| `population_grid.gpkg` | `study_cell_portions` | Cell polygons clipped to the study boundary |
| `population_origins.gpkg` | `population_origins` | Representative points and combined distances, linkage and reachability |
| `population_accessibility_800m.gpkg` | `population_accessibility_800m` | Clipped cells classified against the 800 m threshold |
| `population_accessibility_1200m.gpkg` | `population_accessibility_1200m` | Clipped cells classified against the 1,200 m threshold |
| `potential_accessibility_gaps.gpkg` | `potential_accessibility_gaps` | Positive-population cells flagged for review, with one feature per cell and threshold |

- Use `cell_id` to join cells or origins. Join `population_origin_distances.csv` on `cell_id` after filtering to one `station_id`, or use both keys in a database view. `all_stations` represents the combined selection. Join station summaries to the station layer on `station_id` after filtering to one `threshold_m`.
- Field `raster_value` is the native value. `population_original` is the estimated people in the full source cell. `study_area_fraction` is a share between 0 and 1. `population_in_study_area` is a fractional estimate of people within the clipped cell.
- `candidate_node_id` and `candidate_component_id` identify the closest eligible node. `node_id` and `component_id` are populated when the link passes the cap. `origin_snap_offset_m`, `straight_line_m`, `network_distance_m`, and `estimated_total_walk_m` are metres. The last field includes the link offset. `nearest_station_id` and `nearest_entrance_id` identify the walking destination for that scope.
- `mapping_status` distinguishes accepted links, links outside the cap and unknown population. `reachability_status` distinguishes reachable, linked with no route, unlinked and unknown populations. A null `covered_800m` or `covered_1200m` indicates an unresolved link or unknown population. A false flag on a linked cell means its modelled route fails the threshold or no graph route exists.
- Use Categorized symbology on `accessibility_class`. For the gap layer, filter `threshold_m` before summarizing or drawing and colour by `gap_type`. Use `high_population_priority` to highlight cells in the upper quartile. Avoid summing the same gap cells across thresholds.
- `combined_population_coverage.csv` and `station_population_coverage.csv` provide coverage in estimated people, percents, percentage points and relative differences. `population_linkage_summary.csv`, `accessibility_gap_summary.csv` and `sensitivity_analysis.csv` report the model assumptions and their effects. `population_run_summary.json` records the provenance and configuration.

## Verified baseline results

Within the three-station study area, this run estimates **432,704.40 people** in 2,313 cells. Using the 100 m cap, **416,768.35** are linked, including **39,410.14** linked with no route in the graph. A further **15,936.05** are unlinked. Every intersecting cell has valid raster data. The totals below are estimated people rounded to whole numbers.

| Threshold | Area-weighted straight-line | Matched straight-line | Modelled walking | Matched difference |
| --- | ---: | ---: | ---: | ---: |
| 800 m | 158,590 (36.65%) | 158,691 (36.67%) | 102,153 (23.61%) | 56,538 (13.07 pp) |
| 1,200 m | 244,876 (56.59%) | 243,816 (56.35%) | 181,645 (41.98%) | 62,170 (14.37 pp) |

The matched reduction is 35.63% at 800 m and 25.50% at 1,200 m relative to the corresponding straight-line coverage. Without the six provisional arcs at the same link limit, combined walking coverage is **32,353.23** people at 800 m and **59,763.30** at 1,200 m. Halasuru loses all its baseline modelled coverage in that scenario. Surviving routes to other stations can still serve some of those cells. [Coverage tables](../data/results/population/) · [Published maps](../outputs/population/)

## Suggested final figures and interpretation

- Use `population_distribution.png` for the study-area and population context. Show `network_population_coverage_800m.png` and `network_population_coverage_1200m.png` as paired panels with the same legend.
- Use `population_coverage_comparison.png` for station and combined comparison. In a summary chart, label area-weighted and matched straight-line methods separately. Show `sensitivity_comparison.png` beside the baseline estimates when discussing robustness.
- Visualize `potential_accessibility_gaps` by category to guide site review. The 800 m layer contains 58 priority straight-line-only cells, 51 priority cells on disconnected components and 14 priority failed-link cells. At 1,200 m the respective counts are 57, 51 and 14.
- The model supports fewer people meeting the walking thresholds than the straight-line thresholds in this sample. The output cannot establish household-level access, observed ridership, individual travel choices, socioeconomic inequality, or citywide coverage. A failed link represents unknown modelled network accessibility. Review disconnected mapping and assumed origin links before making claims about barriers.
- In credits, use European Commission JRC GHS-POP R2023A V1.0, 2025 projected population, CC BY 4.0, and © OpenStreetMap contributors. [Population licence](https://human-settlement.emergency.copernicus.eu/GHSLhowToCite.php) · [OSM attribution](https://www.openstreetmap.org/copyright)

## Field verification

Check all nine gates for pedestrian access and current opening conditions. Prioritize the Halasuru connector given its influence on the estimates. Check all three synthetic connections for walkable crossings and barriers. Review the two Swami Vivekananda Road connections even where removing them has only a small aggregate effect. Inspect high-population failed-link and disconnected-component cells for missing streets, crossings or grade-separated features. Use current evidence before updating any route assumption. [Station and connector evidence](T1_T2_Final_Audit.md)

## Viva questions

**Why do population coverage and road coverage differ?** A road line describes where a route may pass. A population raster estimates the distribution of people. Coverage counts derive from weighted population cells.

**Why can the people totals have decimals?** Raster values are estimated counts, and allocating part of a cell to a study or buffer boundary yields fractional estimated population.

**Why reverse the directed graph?** Starting Dijkstra at the gates on the reversed graph gives distances *towards* the gates in the original graph. This handles one-way edges and alternative entrances.

**Why is the origin link included in the distance?** A cell origin is usually off the road graph. Its distance to the accepted node is part of the modelled trip, subject to the link limit.

**Why are the two straight-line estimates different?** The first weights intersected polygon area. The second uses one point and its study-area cell weight, which makes it directly comparable with the walking estimate.

**Can station populations be added together?** Individual coverage can overlap. Use the combined row, which dissolves polygon overlaps or selects one minimum walking distance per cell.

**What does the connector test show?** Halasuru is sensitive to one provisional graph connection in this snapshot. The result supports prioritizing a site check. It does not establish whether access is possible on the ground.

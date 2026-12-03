# Teammate 3 methodology

## What is measured

Teammate 2 measured distances on mapped road lines. Teammate 3 estimates how many people may fall within distance thresholds of the nine mapped entrances for Indiranagar, Halasuru and Swami Vivekananda Road. The study area remains the union of 2,000 m buffers around the three stations. The denominator is the estimated population inside that area with valid raster data. The 520 previously sampled road nodes carry no population weights. Reachable road lines provide network context.

## Data and area weighting

GHS-POP R2023A V1.0 uses census-derived GPWv4.11 inputs and GHSL built-up data to distribute population. The verified 2025 epoch is a model projection. The native 100 × 100 m raster in ESRI:54009 contains estimated people per cell. We downloaded tile R8_C26 from the European Commission JRC on 3 December 2026 and retained a lossless native-grid crop and the original XLSX metadata. The checked manifest contains the download URL, licence, checksums, native dimensions and tags. [Raw population source](../data/raw/population/) · [JRC product](https://human-settlement.emergency.copernicus.eu/ghs_pop2023.php)

Each cell has an ID based on its year and original tile row and column. The script transforms cell polygons to EPSG:32643 without resampling their values. It adds vertices along native cell sides before the transformation to approximate the projected footprint. The portion inside the study area and the full footprint are both saved. Estimated people inside the study area equal the original cell count multiplied by the share of its footprint inside the boundary. This assumes uniform population density within each cell. A local density raster in people per square kilometre is supported by first converting each value to a cell count using the projected cell area. Valid zeros remain zeros. Masked values, invalid values and areas outside the input raster are reported separately. The default raster covers the full study area with valid data.

## Two ways to estimate straight-line coverage

1. **Area-weighted (A).** For each threshold, intersect the clipped cells with Teammate 2's `station_buffers` and `combined_buffer` layers. Allocate each intersected cell's population in proportion to its covered area. The combined polygon is checked against the dissolved union of the station polygons to prevent double counting.
2. **Matched origins (B).** Place a representative point inside each cell's study-area portion. Use the nearest mapped entrance by straight-line distance within each station or across all stations. A cell contributes its whole study-area population when its point meets the cutoff. This uses the same points, population weights and denominator as the walking estimate.

## Walking estimates

Choose the nearest eligible mapped surface-road node by projected distance, excluding entrances and synthetic nodes. An eligible candidate is a native positive OSM node incident to a surface-matched, non-connector walking edge. Connectivity does not affect the choice. If the closest eligible node's offset exceeds the allowed distance, the access link remains unresolved. The baseline limit is 100 m. The model does not check barriers along the assumed origin link.

Teammate 2's `distances_to_entrances` uses multi-source Dijkstra on the reversed directed graph to find inbound paths in the original walking graph. Edge costs use `length_m` and preserve directions and parallel edges. Station-level routing uses that station's gates as alternative destinations. Combined routing uses all nine gates. A gate-level check identifies the entrance behind a shortest path. If gate distances tie, the lower alphabetical entrance ID wins. Add the off-network offset to the network path length. Keep missing routes null. Report failed links separately from linked nodes without a route.

For inclusive 800 m and 1,200 m thresholds, a qualifying cell contributes its study-area population once to the combined estimate. Station estimates can overlap. All percentages use the known study-area population as the denominator. Differences take the straight-line estimate minus the walking estimate. Percentage-point differences use the study-area denominator. Relative reductions use the corresponding straight-line estimate, when positive. Method A shows an area allocation alongside a representative-point walking estimate. Method B isolates the change in distance model for the same weighted origins.

Cells are classified as both, straight-line only, network only, neither, network link unknown, or unknown population. For mapping potential gaps, link failures and origins on disconnected road components receive their own categories before the remaining straight-line-only cells. The priority map highlights positive-population cells at or above the 75th percentile of estimated study-area population per cell. Those categories locate sites for investigation.

## Sensitivity and limitations

- Reapply 50 m, 100 m and 150 m link limits to the same nearest candidates and record linked and unlinked population and walking coverage.
- Remove the six `source=manual_snap` directed arcs in a separate graph copy. Retain candidate links, node IDs and gate locations. Recalculate all shortest paths and check that removing edges cannot improve a distance.
- The conservative scenario quantifies dependency on modelled links. Actual footpaths, current gate availability and barriers at those entrances still require verification. Entrance association evidence and the pedestrian field checklist are in the inherited audit. [T1/T2 audit](T1_T2_Final_Audit.md)
- Residents may be distributed unevenly within cells. A representative point and straight-line access offset cannot recover door-to-door routes. The clipped network can omit alternative routes outside the study area. The 2025 population projection and 27 November 2026 OSM network have different reference dates. Estimates apply to this three-station selection.

See the repository instructions for installation and CLI options. [Run the population module](../README.md#teammate-3--population-coverage) · [Validation](teammate3_validation.md) · [Teammate 4 handoff](teammate3_handoff.md)

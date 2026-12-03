# Final project viva

**Why use GIS?** GIS brings stations, roads, entrances and population onto a common spatial reference. It lets us compare service areas against the estimated distribution of people.

**Why is Euclidean distance insufficient?** A circle ignores streets, network direction, crossings and barriers. Two points can be near each other in a straight line and require a long pedestrian route.

**Why use Dijkstra?** Walking length is a nonnegative edge cost. Dijkstra finds the least-cost path. Running it from several entrances on the reversed network returns the nearest valid inbound distance.

**Why model population coverage?** Kilometres of reachable roads do not tell us how many residents live near an origin that can use them. Population weights account for a non-uniform spatial distribution.

**Why link population cells to network nodes?** Raster locations are generally off the graph. We use one origin per clipped cell and include an estimated link distance before routing. A spare edge-based model tests how choosing nodes affects results.

**What does the confusion matrix-style table show?** It measures how often the Euclidean and walking models assign the same category to matched origins. Failed links are displayed separately.

**Why omit accuracy, precision and recall?** Those usually require independently verified reference outcomes. Here the walking model is a comparison method, with unresolved data and modelling assumptions.

**What does Jaccard similarity mean?** It divides the accessible overlap by the accessible union among evaluated cells or people. This avoids rewarding agreement on places outside both thresholds.

**What is circuity?** It is walking distance divided by straight-line distance to the same gate. A ratio of 1.33 means the modelled same-gate route is about one-third longer than the direct distance.

**Why are population estimates fractional?** Original counts are projected estimates and a fraction of a cell can lie inside the study boundary or a buffer. The estimated population assigned to that fraction need not be an integer.

**What does a disconnected component mean?** It is isolated within the current mapped graph. It can reflect true barriers, omitted links or clipping. Inspect the geographic setting before assigning a cause.

**Why run connector scenarios?** One small geometric link can unlock routes for many cell origins. Removing one pair at a time and then testing combinations identifies where estimates depend most on unverified assumptions.

**What is the main finding?** Walking reaches a smaller estimated population than matched straight-line distance at both thresholds. Halasuru has the largest baseline walking coverage and the greatest dependence on a provisional connector. Swami Vivekananda Road has the largest relative gap and a much smaller nearby population. [Final findings](final_project_findings.md)

## Implementation and interpretation questions

**Why use EPSG:32643?** Bengaluru falls in UTM zone 43N. It lets the project compute local metre distances and square-metre intersection areas consistently across the graph and GIS layers.

**Where do we use vector and raster data?** Stations and gates are point vectors, roads are line vectors and the study area is a polygon. GHS-POP is a count raster. We use each cell's full and clipped polygon to allocate counts without resampling them.

**Why use a directed graph?** The paths towards a destination depend on usable edge directions. A reverse multi-source search computes this inbound cost without separately routing every origin. A weak component ignores direction.

**What is a physically short but topologically important link?** The Halasuru link is 5.73843 m and gives the only mapped Halasuru gate access to the larger graph. Removing it isolates the gate. Alternative routes to other stations may still exist and be longer than the acceptance threshold.

**Does expansion fix accessibility gaps?** In this data, +500 m recovers routes for 35 road sample nodes and about 2,124 estimated people. The 800 m and 1,200 m population coverage totals stay unchanged at all tested extents. We retained the population boundary, accepted origin links, gate records and mapped graph costs.

**How are roads and people prevented from being counted twice?** Opposite directed representations of a physical line count once in length calculations. Dissolved buffer geometry or minimum gate distance allocates each population cell once to the combined estimate. Station-specific coverage can overlap.

**Why isn't 23.61% a share of the road sample?** It is a percentage of known estimated residents. The road sample uses 520 road nodes as its denominator, and the road-length percentage uses the physical graph length.

**What does an unknown origin mean?** The nearest eligible node exceeded the requested link cap. Unknown network status is separate from a linked origin with no directed route. Agreement matrices exclude the unknown links.

**What evidence would permit a stronger real-world accuracy claim?** Independent and current route measurements with comparable origins and gates, observations of public entry and verified access across barriers. Agreement of two Dijkstra implementations on the same graph checks computation.

**How do you reproduce it and what did each teammate do?** Run the offline command in the README. T1 prepares the source data and graph, T2 calculates routing and road accessibility, T3 adds population weighting and coverage, and T4 integrates and audits the study. [Workflow and responsibilities](final_academic_report.md)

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

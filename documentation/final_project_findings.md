# Final project findings

The three-station study area covers 21.96 km² and contains an estimated 432,704 people, or about 19,705 people per km². At a 100 m maximum nearest-node link distance, 96.32% of weighted population links to the graph. Of that linked estimate, 90.54% can route to at least one gate. That is 87.21% of the known study-area population, before applying a walking threshold.

| Threshold | Area-weighted direct | Matched direct | Estimated walking | Matched difference |
| --- | ---: | ---: | ---: | ---: |
| 800 m | 158,590 (36.65%) | 158,691 (36.67%) | 102,153 (23.61%) | 56,538 people; 13.07 pp |
| 1,200 m | 244,876 (56.59%) | 243,816 (56.35%) | 181,645 (41.98%) | 62,170 people; 14.37 pp |

The matched reductions are 35.63% and 25.50% of the respective straight-line covered groups. Among origins with known graph classifications, population-weighted agreement is 86.56% and 85.94%. The weighted Jaccard similarities are 0.646 and 0.756. The matrices exclude 407 unlinked cells representing 15,936 estimated people. No network-only classifications occur.

## Where the gap comes from

The graph has 129 weak components. All nine gates are in component 1, which contains 10,831 of 11,986 nodes. Of 520 sampled road nodes, 300 route to a gate. The nearest reachable gate is within 800 m for 61 and within 1,200 m for 99. The original T2 table reports 58 at 800 m to the *closest direct gate*. Both measures give 99 at 1,200 m. The pooled median same-gate circuity is 1.328. Twenty-nine sampled routes exceed the upper Tukey fence (1.947), and the median same-gate detour is about 356 m.

Halasuru has the largest baseline modelled population at both thresholds. Swami Vivekananda Road has the largest relative matched gap, 65.73% and 75.81%, along with a smaller straight-line population. Of the 178 sample road origins nearest to one of its gates by direct distance, 86 are outside the component with gates. At 1,200 m, around 922 estimated people in its matched direct zone are linked to disconnected components. This explains one portion of its gap. The data cannot distinguish the contribution of omitted paths from actual barriers.

## Sensitivity

| Provisional connector removed | Change in estimated walking population at 800 m | At 1,200 m |
| --- | ---: | ---: |
| Halasuru, node 3820147040, 5.74 m | −69,785 | −121,875 |
| Swami Vivekananda Road, node 3370456537, 14.87 m | 0 | −4 |
| Swami Vivekananda Road, node 12329959736, 17.22 m | −15 | −3 |
| All three pairs | −69,800 | −121,882 |

Without the three provisional connections the combined walking fractions are 7.48% and 13.81%. The 5.74 m Halasuru connection is the predominant dependency. Its source audit found a sidewalk near the entrance and no mapped footway reaching the gate. Current access remains unresolved.

With all provisional connectors enabled, increasing the nearest-node linking limit from 50 to 150 m changes coverage from 22.46% to 23.62% at 800 m and from 38.63% to 42.03% at 1,200 m. At the 100 m limit, the exploratory nearest-edge result estimates 24.03% and 42.32%. Exact line projection still leaves an assumed pedestrian connection from the cell point.

The priority cells for field review cover a range of mechanisms. At 800 m, one Halasuru cell with an estimated 1,562 people is 750 m away in a straight line and 986 m along the modelled network. Another Halasuru cell with 948 estimated people is 580 m away directly and connects to component 52, with no graph path to a gate. Use the top site table and map panels to inspect nearby OSM geometry and plan observations. The gap categories overlap and must be interpreted separately. [Final tables and GIS layers](../data/results/final_analysis/) · [Final map plates](../outputs/final_analysis/maps/) · [Field verification limits](final_project_limitations.md)

# Halasuru connector and entrance evidence

## Walk to these two points for a field check

Coordinates below use **longitude, latitude in WGS 84**. The projected coordinates are in metres in **EPSG:32643**.

| Endpoint | Longitude | Latitude | Easting, northing |
| --- | ---: | ---: | --- |
| Mapped Halasuru entrance, OSM node 3820147040 | 77.626333900 | 12.976205900 | 784920.664, 1435971.496 |
| Modelled junction on the mapped sidewalk | 77.626377658 | 12.976176819 | 784925.448, 1435968.326 |

The reconstructed line is **5.73843 m**. The gate has `railway=subway_entrance`, `operator=BMRCL` and `wheelchair=yes` in the archived OSM data. Way 1355380616 is tagged `highway=footway` and `footway=sidewalk`. The modelled junction lies directly on it. No way in the repository’s walking-data clip references the gate. No retained barrier feature falls within 30 m of the connector. The clip retains a subset of OSM features, and missing tags or geometry do not resolve whether the gap is walkable. The stop-area relation supports the gate’s station association. [OSM gate](https://www.openstreetmap.org/node/3820147040) · [OSM sidewalk](https://www.openstreetmap.org/way/1355380616) · [Halasuru stop area](https://www.openstreetmap.org/relation/9479562) · [Source audit](../data/results/final_analysis/halasuru_source_evidence.json)

## Why a short edge has a large model effect

The original snap split a mapped bidirectional sidewalk edge at a shared junction and added a two-arc link from that junction to the only mapped Halasuru gate. Removing both arcs detaches the gate while keeping the sidewalk geometry, all other edges, population origins and their link costs. The gate becomes an isolated one-node component. In the baseline it belongs to the 10,831-node component. The largest component retains 10,830 nodes after the exclusion. The graph has 129 weak components in scenario A and 130 in scenario B.

| Measure | A · all provisional connectors | B · Halasuru pair excluded |
| --- | ---: | ---: |
| Road sample origins with a route to any gate | 300 of 520 | 300 of 520 |
| Road sample origins with a route to Halasuru | 300 of 520 | 0 of 520 |
| Estimated population with a route to any gate | 377,358 | 377,358 |
| Estimated population with a route to Halasuru | 377,358 | 0 |
| Estimated population within 800 m of any gate | 102,153 | 32,368 |
| Estimated population within 1,200 m of any gate | 181,645 | 59,770 |

The same origins can still reach another station, but many trips exceed the walking thresholds. Combined estimated coverage falls by 69,785 people at 800 m and 121,875 at 1,200 m. These are changes under an edge-exclusion scenario. Short gate approaches warrant review because they can determine access to a large network.

The nine mapped gates and their three station centres matched the coordinates in the original XML. The entrance CSV records mapped evidence from OSM and the inherited survey corroboration where available, plus baseline graph IDs, tags and unresolved access for each gate. None of the nine has verified current public access in this study. [Entrance audit](../data/results/final_analysis/entrance_audit.csv) · [Scenario table](../data/results/final_analysis/halasuru_scenarios.csv) · [Close-up map](../outputs/final_analysis/sensitivity/halasuru_detail.pdf)

## Field instructions

1. Open the Halasuru print layout in the QGIS project or load the gate and sidewalk endpoints in a permitted field-mapping app.
2. From a public sidewalk, record the date and time and check whether a continuous public pedestrian path actually reaches the mapped gate at street level. Check kerbs, fences, gates, grade changes, steps, access signs, hours and wheelchair continuity. Retain uncertainty if an observation is obstructed or the area is restricted.
3. Record the observed accessible line, direction and gate identity using a location or photo only where permitted. Check whether another entrance operates and record its public evidence.
4. Keep the published baseline and exclusions. If evidence supports a corrected geometry or access rule, add a separate documented scenario and rerun the same metrics.

# Final audit for Teammates 1 and 2

Audit date **2026-12-03**. The review started from GitHub `main` at [`4a402b7`](https://github.com/Md-Maroof-Hasan/Bengaluru-Metro-GIS/commit/4a402b7fc70312633b2cf7d5eb3f0ed12070cb1e), the same revision as the prior review. Both modules and their real-data outputs were already committed. The changes add evidence, reproducibility, validation and clearer reporting.

## Checklist

| Task | Initial status | Final status | Evidence and tests | Remaining issue | Field check needed? |
| --- | --- | --- | --- | --- | --- |
| T1 base station, gate, study area, graph and export | Implemented and previously validated | Independently verified | Offline `src.prepare_data` regenerated the base GeoPackages, GraphML, preview PNG and quality CSV. T1 inputs use EPSG:32643. | The geographic data retain the source's mapping and clipping limits. | No |
| T1 entrance association review | Nine proximity assignments required evidence | Source-confirmed for all nine in OSM | Checked snapshot tags, coordinates and direct gate and station node membership in the three named stop areas. Checked public OSM relation versions. The CSTEP survey corroborates the SV Road gate layout and E. [Entrance evidence CSV](../data/processed/entrance_evidence_review.csv) | Current field access and exact gate positions remain unverified. Gate E retains the 100.61 m review flag. | Yes |
| T1 three geometric connectors | Implemented with provisional status | Graph topology verified. Access remains provisional. | Reviewed actual gate points, target ways, level and access tags, and crossings in the upstream OSM extract. Added reverse-pair and street-junction validation and tests. [Connector evidence CSV](../data/processed/manual_connector_evidence_review.csv) | Field-check all three real paths, including the two plan-view crossings of elevated rail. | Yes |
| T1 v2 archive and replay | Defect. README linked v1 and v2 depended on one-off curation. | Corrected and verified | All three existing ZIPs passed CRC checks. v2 is the latest geographic archive. Replayed the three recorded snaps and all gate associations into a new folder. [Replay instructions](../README.md#reproduce-the-curated-v2-handoff) | The archive remains a historic handoff. Use the repository for current evidence tables. | No |
| T1 notebook | Missing | Implemented. Local execution verified. | Executed every code cell in Jupyter using the real handoff, replayed layers and two generated maps. [Notebook](../notebooks/01_Data_Preparation.ipynb) | Hosted Colab execution remains unverified. | No |
| T2 directed Dijkstra and sample routes | Implemented | Independently verified | Ran forward weighted Dijkstra from all 520 origins and compared with the reverse-graph method. Reconstructed all three sample routes from their keyed directed edges. Synthetic tests cover one-way links, parallel arcs, multiple gates and unreachable nodes. | The Halasuru route example uses a provisional connector. The SV Road example ends at flagged gate E. | Yes, gate and connector access |
| T2 service areas and straight-line buffers | Implemented | Independently verified | Confirmed that each station's 800 m lines lie within its 1,200 m lines. Rechecked length fields, partial line coverage, station IDs and union lengths. Independently dissolved metric gate buffers and verified combined areas. | Walking lines describe the prepared network and its study boundary. | Yes, network assumptions |
| T2 distance comparison | Defect. Per-origin alternate distance existed, but the summary exposed only selected-gate reachability. | Corrected and verified | Added `nearest_walking_status` and independent any-gate totals. A regression case verifies the selected entrance can be unreachable while another is reachable. [Summary](../data/results/distance_summary.csv) | The sample is made of mapped road nodes. | No |
| T2 notebook and maps | Implemented with saved outputs | Local execution and outputs verified | Clean Jupyter execution displayed the routing, buffers, comparisons and maps. Four regenerated map images matched the committed pixels. [Notebook](../notebooks/02_Walking_Accessibility.ipynb) | Hosted Colab execution remains unverified. | No |
| T1–T2 integration and T3 handoff | Implemented | Verified for the current modelling assumptions | Verified stable station, gate, node and directed edge identifiers. Original and replayed inputs produced identical comparison and service summaries. [T3 instructions](teammate2_methodology.md#outputs-for-teammate-3) | Grid-to-network access assumptions and population estimates belong to T3. | Yes, public access and network linkage |

## Reproduced results

The original unsnapped graph has **11,980 nodes and 27,312 directed edges**. The snapped graph has **11,986 nodes and 27,324 directed edges**, including six manual connector arcs. It has **129 weak components** and **10,831 nodes** in component 1, including all nine gate nodes. The replay matched all snapped directed keys, geometries and metre weights. The committed GraphML, original GIS layers, raw snapshot and archived handoffs retain their input bytes.

All 520 sampled comparisons reproduced the previous distance values. **300** had a walk to the straight-line-selected gate. **220** lacked a route to that gate. Independently checking every other gate also gave **220** unreachable to any selected entrance in this graph, with **0** alternate-only cases. Among the 300 reachable pairs, **66** had a different fastest gate. The median paired walking excess was **355.97176 m**, and median circuity was **1.328194×**.

| Station | Sample route origin node | Destination gate node | Walking distance | Uses manual connector |
| --- | ---: | ---: | ---: | --- |
| Halasuru | 631853251 | 3820147040 | 1,133.24 m | Yes |
| Indiranagar | 14305771069 | 3369890781 | 1,110.87 m | No |
| Swami Vivekananda Road | 4467762320 | 3370456528 | 1,056.11 m | No |

The independently dissolved combined Euclidean zones cover **5,667,616.59 m²** at 800 m and **10,326,178.52 m²** at 1,200 m. Road lengths use geometry unions to account for direction and overlap. All prior result geometry and distance attributes reproduced. Only the reachability report fields and the origin-layer attribute schema were republished.

## Commands and outcomes

Ran with Python **3.12.14** in a new virtual environment. `pip check` found no broken requirements. Package versions were OSMnx **2.1.2**, NetworkX **3.7**, GeoPandas **1.2.1**, Shapely **2.2.0**, pandas **3.1.2**, PyProj **3.8.0**, Pyogrio **0.13.0**, Matplotlib **3.11.2**, and pytest **9.2.0**. Local notebook execution used nbclient **0.11.0**, nbformat **5.11.1**, and ipykernel **7.4.0**.

```text
$ python -m pytest -q
22 passed
0 failed, 0 errors

$ python -m src.prepare_data --mode sample --offline --osm-xml data/raw/downloaded_source_data/osm_bengaluru_2026-11-27.osm.gz --output-root /tmp/metro-audit-raw
Prepared GIS files in /tmp/metro-audit-raw/data/processed.

$ python -m src.reproduce_handoff --output-root /tmp/metro-final-replayed
Replayed 9 entrance links and 3 provisional connectors.

$ python -m src.accessibility.run_analysis --results-dir /tmp/metro-final-results --maps-dir /tmp/metro-final-maps
Validated 3 stations, 9 entrances, 11,986 nodes and 27,324 directed edges.
Exported 520 origin comparisons and 3 sample routes.
220 lack a route to their closest straight-line entrance and 220 lack a route to any selected entrance.
```

A second T2 run used `--input-dir /tmp/metro-final-replayed/data/processed` and produced identical comparison and service-area CSVs. QGIS 3.40.6 reopened 18 layers in EPSG:32643, including the baseline and snapped GeoPackages and all ten T2 result layers. All geometries were valid and nonempty. Local execution completed all 8 T1 code cells with two maps and all 7 T2 code cells with four maps. The Colab setup cells use a GitHub checkout and the project requirements.

## Field-verification checklist

### Gates

Record current gate labels, position, legal public access, and any level or accessibility restriction. The OSM relation membership supports the station association. The older survey supports SV Road gate E's association in particular. [Indiranagar stop area](https://www.openstreetmap.org/relation/9479561) · [Halasuru stop area](https://www.openstreetmap.org/relation/9479562) · [SV Road stop area](https://www.openstreetmap.org/relation/9479560) · [CSTEP E survey](https://web.cstep.in/drupal/sites/default/files/2020-06/2_Infrastructure_Integration_KEA_Addressed.pdf#page=44)

- [ ] Indiranagar gates A, B and C. Verify entrances at nodes 3369890781, 9950846471 and 3369890774.
- [ ] Halasuru mapped gate. Confirm node 3820147040 and look for a current station plan listing any additional public gates.
- [ ] SV Road gates A–D. Verify nodes 3370456537, 12329959736, 3370456530 and 12136946731 and their public approaches.
- [ ] SV Road E: 80 Feet Road. Verify node 3370456528, the signed gate and its approach. Its modelled distance to the station point is 100.61 m.

### Geometric connectors

No direct mapped pedestrian way joined the three gates to their selected edges in the reviewed snapshot. No explicitly tagged barrier was found within the audited 30 m corridors. That search leaves the actual walking surface and untagged restrictions unknown. [Connector-specific tag and access evidence](../data/processed/manual_connector_evidence_review.csv)

- [ ] **Halasuru, 5.74 m.** Check the gate landing and connection to the mapped sidewalk. [Gate](https://www.openstreetmap.org/node/3820147040) · [Sidewalk](https://www.openstreetmap.org/way/1355380616)
- [ ] **SV Road A, 14.87 m.** The gate has elevator levels 0/1. Check the ground-level public approach and any divider, wall or change in level between the gate and the covered street. [Gate A](https://www.openstreetmap.org/node/3370456537) · [Covered street](https://www.openstreetmap.org/way/575099755)
- [ ] **SV Road B, 17.22 m.** Locate the actual stair or escalator landing and check the public route to the covered street. The plan-view rail crossing is tagged as elevated. [Gate B](https://www.openstreetmap.org/node/12329959736) · [Covered street](https://www.openstreetmap.org/way/575099755)

The T3 files are ready for explicitly modelled comparisons and documented population-grid linkage. Field findings that change an entrance or connector should trigger a new T1 version, a T2 rerun, and a comparison with the version above.

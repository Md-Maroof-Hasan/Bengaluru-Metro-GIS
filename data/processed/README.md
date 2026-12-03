# Bengaluru Metro GIS handoff for T2, T3 and T4

The study covers the **Purple Line** at Indiranagar, Halasuru, and Swami Vivekananda Road (SV Road). The source is the **2026-11-27** OpenStreetMap snapshot. GIS geometries are in **EPSG:32643 (WGS 84 / UTM zone 43N)** and distances are in metres. The study area is the union of **2,000 m buffers** around the three station points. Data and map © OpenStreetMap contributors, available under the Open Database License. [OpenStreetMap attribution and license](https://www.openstreetmap.org/copyright)

## Open the files in QGIS

Set the project CRS to EPSG:32643. Load the study area, station and linked entrance GeoPackages, then load both layers from `walking_network_snapped.gpkg` for the v2 network. Use `metro_entrances_linked.gpkg` for the new station join and use `station_id` to join entrances to `metro_stations`. The GitHub repository preserves the original entrance GeoPackage at `../original/metro_entrances.gpkg`.

| File / layer | Key fields and use |
| --- | --- |
| `study_area.gpkg` / `study_area` | `area_id`, `buffer_m`, `station_count`. Buffered sample extent. |
| `metro_stations.gpkg` / `metro_stations` | `station_id`, `station_name`, `corridor`, `source_id`. Purple Line is the corridor supplied for this handoff. `longitude` and `latitude` carry EPSG:4326 coordinates. |
| `metro_entrances_linked.gpkg` / `metro_entrances` | `entrance_id`, `station_id`, `distance_to_station_m`, `approx`, `station_match_method`, `verification_status`. The inherited `nearest_edge_id` and `nearest_edge_m` refer to the original surface-filtered check. |
| `walking_network.gpkg` / `walking_nodes` | `osmid`, `x`, `y`, `component_id`. OSM nodes and projected coordinates. |
| `walking_network.gpkg` / `walking_edges` | `edge_id`, `u`, `v`, `key`, `osmid`, `length_m`, `component_id`. Directed walking edges and OSM tags. |
| `walking_network.graphml` | The same directed network, with OSM node IDs and edge keys. |

## Entrance assignments

Each entrance was assigned to the station with the smallest straight-line distance in EPSG:32643. The linked layer has 3 entrances for Indiranagar, 1 for Halasuru, and 5 for SV Road. Distances range from 25.39 to 100.61 m. The rule sets `approx=yes` above 150 m, so all nine have `approx=no`. The historical `verification_status=needs_review` field records how the links were created. The subsequent source audit gives all nine a separate `source_confirmed_station_association` rating because their OSM stop-area relations contain both the gate and the corresponding station. **Current physical access is unverified for all nine.** [Entrance evidence](entrance_evidence_review.csv)

## Original connectivity and known gaps

The closest line was selected from all `walking_edges` for each entrance. Equal-distance edges were resolved by sorting `edge_id`, and tied component IDs are recorded. All nine nearest edges lie in **component 1**, the largest weakly connected component with **10,825 nodes**. Six mapped entrance nodes are also present in that component. Three entrance points lie off a walking line. The `on_nearest_edge` flag uses a 0.01 m tolerance.

| Entrance ID | Assigned station | Nearest edge in component 1 | Geometry gap from entrance |
| --- | --- | --- | ---: |
| `entrance-node-3820147040` | Halasuru | `12543779126:12543779128:0` | 5.74 m |
| `entrance-node-3370456537` | Swami Vivekananda Road | `14135098899:3370456534:0` | 14.87 m |
| `entrance-node-12329959736` | Swami Vivekananda Road | `14135098899:5519076234:0` | 17.22 m |

Inspect these three gate locations and their pedestrian connections in QGIS and OSM. The gaps are point-to-line distances. An official path, a level change, or restricted access can affect how a gate is reached. The supplied walking network and GraphML are unchanged from the source ZIP.

## Fixes applied

Three entrance points were connected to the closest point on their respective component 1 edges. Each target edge was split in both directions at one shared snap node. Each connector is two directed edges with `source=manual_snap`, `component_id=1`, and a measured `length_m`.

| Entrance ID | Original target edge | Snap node ID | Before gap | After gap |
| --- | --- | ---: | ---: | ---: |
| `entrance-node-3820147040` | `12543779126:12543779128:0` | `-1` | 5.74 m | 0.00 m |
| `entrance-node-3370456537` | `14135098899:3370456534:0` | `-2` | 14.87 m | 0.00 m |
| `entrance-node-12329959736` | `14135098899:5519076234:0` | `-3` | 17.22 m | 0.00 m |

All nine entrance OSM node IDs are now graph nodes in component 1. The component contains 10,831 nodes after adding three entrance nodes and three synthetic snap nodes. The station IDs remain `indiranagar`, `halasuru`, and `swami-vivekananda-road`.

### New files

- [walking_network_snapped.gpkg](walking_network_snapped.gpkg) contains `walking_nodes` and `walking_edges`. Negative node IDs identify synthetic snap nodes. `parent_edge_id` traces split edges to their originals. The synthetic connectors carry `surface_match=False` for surface-filtered checks.
- [walking_network_snapped.graphml](walking_network_snapped.graphml) contains the same directed network and preserves the OSM edge IDs on unmoved input segments.
- [entrance_network_connectivity_snapped.csv](entrance_network_connectivity_snapped.csv) records graph-node membership, component, and nearest-edge distances before and after snapping for all nine entrances.
- [entrance_station_review.csv](entrance_station_review.csv) lists the assigned and nearest alternative station distances and the review flags for an alternative within 1.3 times the assigned distance, an assigned distance above 75 m, or the named E: 80 Feet Road entrance.
- [halasuru_osm_entrance_search.csv](halasuru_osm_entrance_search.csv) records the tagged nodes and ways found within 200 m of the station in the supplied snapshot.

### Remaining manual review

- Verify public pedestrian access, gates, and levels along the three geometric connectors before relying on them as walkable links. A zero after-gap shows graph attachment.
- Check current signage and access for **E: 80 Feet Road** (`node/3370456528`). It is 100.61 m from the SV Road station point, so it retains its distance flag. OSM relation 9479560 and the CSTEP access survey support the station association. [OSM stop area](https://www.openstreetmap.org/relation/9479560) · [CSTEP access survey](https://web.cstep.in/drupal/sites/default/files/2020-06/2_Infrastructure_Integration_KEA_Addressed.pdf#page=44)
- The Halasuru search found the known entrance `node/3820147040` at 50.15 m and the subway station marker `node/6400857552` at 0.00 m. Within 200 m in the 2026-11-27 snapshot, **no additional entrance mapped in OSM**. Check a station plan or field observations for any other public gates. [OSM entrance node](https://www.openstreetmap.org/node/3820147040) · [OSM station marker](https://www.openstreetmap.org/node/6400857552)

## Reports

- [entrance_network_connectivity.csv](entrance_network_connectivity.csv) has all nine entrance IDs, linked station IDs, nearest edge IDs and distances, `component_id`, `off_largest_component`, and `needs_connection_review`. The graph-node columns identify a mapped entrance node when present in the walking graph.
- [entrance_gaps.csv](entrance_gaps.csv) lists flagged entrances, `review_reason`, `largest_component_edge_id`, and `gap_from_entrance_m`.
- [validation_report.md](validation_report.md) records the CRS, geometry, duplicate, and key checks. [field_blank_counts.csv](field_blank_counts.csv) lists every attribute field and its blank count.

## Audit evidence and replay

- [Entrance evidence](entrance_evidence_review.csv) records the snapshot positions, gate tags, station and gate relation memberships, and current-access questions.
- [Manual connector evidence](manual_connector_evidence_review.csv) records each target OSM way and mapped level context. The projected SV Road connectors intersect elevated rail lines in plan view. Verify actual levels, footpaths, barriers and gate landings in person.
- Use [the v2 archive](../../Bengaluru-Metro-GIS-T1-handoff-v2.zip?raw=true) for the latest geographic files. The repo also includes a deterministic replay command that saves the v2 data, a preview PNG, and a quality CSV to a new folder. [Reproduction commands](../../README.md#reproduce-the-curated-v2-handoff)

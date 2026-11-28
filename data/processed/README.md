# Bengaluru Metro GIS handoff for T2, T3 and T4

The study covers the **Purple Line** at Indiranagar, Halasuru, and Swami Vivekananda Road (SV Road). The source is the **2026-11-27** OpenStreetMap snapshot. GIS geometries are in **EPSG:32643 (WGS 84 / UTM zone 43N)** and distances are in metres. The study area is the union of **2,000 m buffers** around the three station points. Data and map © OpenStreetMap contributors, available under the Open Database License. [OpenStreetMap attribution and license](https://www.openstreetmap.org/copyright)

## Open the files in QGIS

Set the project CRS to EPSG:32643 and add the four GeoPackages in this folder. The walking-network file contains two layers. Use `metro_entrances_linked.gpkg` for the new station join and use `station_id` to join entrances to `metro_stations`. The original entrance GeoPackage is preserved at `../original/metro_entrances.gpkg`.

| File / layer | Key fields and use |
| --- | --- |
| `study_area.gpkg` / `study_area` | `area_id`, `buffer_m`, `station_count`. Buffered sample extent. |
| `metro_stations.gpkg` / `metro_stations` | `station_id`, `station_name`, `corridor`, `source_id`. Purple Line is the corridor supplied for this handoff. `longitude` and `latitude` carry EPSG:4326 coordinates. |
| `metro_entrances_linked.gpkg` / `metro_entrances` | `entrance_id`, `station_id`, `distance_to_station_m`, `approx`, `station_match_method`, `verification_status`. The inherited `nearest_edge_id` and `nearest_edge_m` refer to the original surface-filtered check. |
| `walking_network.gpkg` / `walking_nodes` | `osmid`, `x`, `y`, `component_id`. OSM nodes and projected coordinates. |
| `walking_network.gpkg` / `walking_edges` | `edge_id`, `u`, `v`, `key`, `osmid`, `length_m`, `component_id`. Directed walking edges and OSM tags. |
| `walking_network.graphml` | The same directed network, with OSM node IDs and edge keys. |

## Entrance assignments

Each entrance was assigned to the station with the smallest straight-line distance in EPSG:32643. The linked layer has 3 entrances for Indiranagar, 1 for Halasuru, and 5 for SV Road. Distances range from 25.39 to 100.61 m. The rule sets `approx=yes` above 150 m, so all nine have `approx=no`. **All nine assignments remain proximity estimates and carry `verification_status=needs_review`.** Check the gate locations and station names against OpenStreetMap before using the links. [OpenStreetMap sample area](https://www.openstreetmap.org/#map=16/12.978/77.636)

## Connectivity and known gaps

The closest line was selected from all `walking_edges` for each entrance. Equal-distance edges were resolved by sorting `edge_id`, and tied component IDs are recorded. All nine nearest edges lie in **component 1**, the largest weakly connected component with **10,825 nodes**. Six mapped entrance nodes are also present in that component. Three entrance points lie off a walking line. The `on_nearest_edge` flag uses a 0.01 m tolerance.

| Entrance ID | Assigned station | Nearest edge in component 1 | Geometry gap from entrance |
| --- | --- | --- | ---: |
| `entrance-node-3820147040` | Halasuru | `12543779126:12543779128:0` | 5.74 m |
| `entrance-node-3370456537` | Swami Vivekananda Road | `14135098899:3370456534:0` | 14.87 m |
| `entrance-node-12329959736` | Swami Vivekananda Road | `14135098899:5519076234:0` | 17.22 m |

Inspect these three gate locations and their pedestrian connections in QGIS and OSM. The gaps are point-to-line distances. An official path, a level change, or restricted access can affect how a gate is reached. The supplied walking network and GraphML are unchanged from the source ZIP.

## Reports

- [entrance_network_connectivity.csv](entrance_network_connectivity.csv) has all nine entrance IDs, linked station IDs, nearest edge IDs and distances, `component_id`, `off_largest_component`, and `needs_connection_review`. The graph-node columns identify a mapped entrance node when present in the walking graph.
- [entrance_gaps.csv](entrance_gaps.csv) lists flagged entrances, `review_reason`, `largest_component_edge_id`, and `gap_from_entrance_m`.
- [validation_report.md](validation_report.md) records the CRS, geometry, duplicate, and key checks. [field_blank_counts.csv](field_blank_counts.csv) lists every attribute field and its blank count.

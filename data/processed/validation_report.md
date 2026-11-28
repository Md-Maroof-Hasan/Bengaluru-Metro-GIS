# GIS handoff validation

The four active GeoPackages were re-opened with GeoPandas. All five layers use EPSG:32643 and contain valid, nonempty geometries. The preserved entrance copy passed the same CRS and geometry checks. QGIS 3.40.6 also opened all six layers.

| File / layer | Features | Rows with duplicate keys | Exact duplicate records | Rows sharing a geometry | Required blanks | Optional fields with blanks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `study_area.gpkg` / `study_area` | 1 | 0 | 0 | 0 | 0 | 0 |
| `metro_stations.gpkg` / `metro_stations` | 3 | 0 | 0 | 0 | 0 | 0 |
| `metro_entrances_linked.gpkg` / `metro_entrances` | 9 | 0 | 0 | 0 | 0 | 6 |
| `walking_network.gpkg` / `walking_nodes` | 11,980 | 0 | 0 | 0 | 0 | 11 |
| `walking_network.gpkg` / `walking_edges` | 27,312 | 0 | 0 | 27,312 | 0 | 27 |
| `metro_entrances.gpkg` / `metro_entrances` | 9 | 0 | 0 | 0 | 0 | 7 |

- Walking edge keys `edge_id` and `(u, v, key)` are unique. All 13,656 distinct line geometries are represented by two opposite directions with matching OSM way IDs.
- The GraphML and GeoPackage agree on node IDs, directed edge keys, and component membership. Largest component 1 contains 10,825 of 11,980 nodes across 129 weakly connected components.
- All nine linked entrances have a valid station ID and station distance. Their point geometries match the original entrance layer exactly.
- The original entrance file has nine blank station IDs by design. The linked layer carries the same source evidence and review status. Optional OSM tags may be blank, and the complete field inventory is in `field_blank_counts.csv`.
- The original entrance file, study-area file, walking GeoPackage, and GraphML are byte-for-byte copies from the source ZIP.
- Source ZIP SHA-256 `908fe7875fcb322cb839ff29b6c8b5593c6975fed6069a7c8d9f1aa23180a78e`.

## Snapped network validation (v2)

GeoPandas and QGIS 3.40.6 opened both layers in `walking_network_snapped.gpkg`. All geometries are valid, nonempty, and in EPSG:32643.

| Layer | Features | Duplicate keys | Exact duplicate records |
| --- | ---: | ---: | ---: |
| `walking_nodes` | 11,986 | 0 | 0 |
| `walking_edges` | 27,324 | 0 | 0 |

- OSMnx and NetworkX reloaded the GraphML. Node IDs, directed edge keys, and component memberships agree with the GeoPackage.
- Geometry endpoints coincide with the declared graph nodes. The six directed manual connector edges form three reverse pairs. The twelve split-edge records replace six original directed edges.
- Component 1 expanded from 10,825 to 10,831 nodes. The walking graph has 129 weakly connected components, and all nine entrances are nodes with incoming and outgoing edges in component 1.
- SHA-256 checks confirm that the original walking GeoPackage, GraphML, entrance layers, station and study-area files, baseline connectivity and gap CSVs, and OSM snapshot retain their input bytes.
- The station review reproduced the nine assigned distances and flagged E: 80 Feet Road at 100.61 m. The Halasuru snapshot search identified the known entrance and the station marker within 200 m.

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

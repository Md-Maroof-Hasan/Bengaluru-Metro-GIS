# Data sources and provenance

## OpenStreetMap

Station and entrance features are read by OSMnx. Live mode queries Overpass for relevant station tags and mapped railway entrances, and requests the pedestrian network with OSMnx’s `network_type="walk"`. The raw successful Overpass responses, when available, are cached under `data/raw/downloaded_source_data/osmnx_cache/`. The report records timestamps provided by new API responses. Cached JSON keeps its own `osm3s.timestamp_osm_base` field. [OpenStreetMap](https://www.openstreetmap.org/) · [Overpass API](https://wiki.openstreetmap.org/wiki/Overpass_API) · [OSMnx 2.1.2 documentation](https://osmnx.readthedocs.io/en/stable/)

The delivered real-data sample uses the public Karnataka PBF from OpenStreetMap France. The PBF was retrieved on **2026-11-28** and its replication snapshot timestamp is **2026-11-27T00:46:35Z**. The delivered `data/raw/downloaded_source_data/osm_bengaluru_2026-11-27.osm.gz` is an OSM XML clip of that PBF. The bounding rectangle is west 77.595°, south 12.943°, east 77.680°, north 13.007°. The clip preserves highway ways with a node in the rectangle, tagged station and entrance features, and their referenced OSM nodes and ways. The snapshot is the source for all four delivered GeoPackages. [Karnataka PBF download](https://download.openstreetmap.fr/extracts/asia/india/karnataka.osm.pbf) · [OpenStreetMap France extracts](https://download.openstreetmap.fr/extracts/)

| Snapshot item | SHA-256 |
| --- | --- |
| Delivered Bengaluru OSM XML clip | `56cedf2b5bc8253ce515dfb7f24f2157d7cff1ed45feade423fcc45bfb59dee6` |
| Upstream Karnataka PBF retrieved for this run | `ad166a6c7b24e863f4c6b230bb6e000563567ed047056ae07f1221752ace8f55` |

The default Overpass live run returned HTTP 502 at its status endpoint in the verification environment. The public snapshot supplied a separate real-data run with local OSMnx parsing. Its geographic coverage is the sample area plus surrounding streets. Use a wider extract or a reachable Overpass instance for expanded station selections.

Data and map © OpenStreetMap contributors. OpenStreetMap data is available under the Open Database License (ODbL). Keep attribution with derived maps and data shared with the team. [OpenStreetMap attribution and license](https://www.openstreetmap.org/copyright)

## OpenCity Bengaluru Metro Stations

Use a KML downloaded from OpenCity as a local station input. The pipeline reads spatial KML layers and matches their names to the configured stations. A selected record, its source feature ID, and original geographic coordinates are retained. Keep the KML and record its download date and resource details when using it. The dataset page and API returned HTTP 403 during verification on 2026-11-28. The sample therefore uses OSM station locations, and the KML reader was tested against a synthetic KML. [OpenCity Bengaluru Metro Stations](https://data.opencity.in/dataset/bengaluru-metro-stations)

## Station and connector evidence review

The final review checked the three named OSM `public_transport=stop_area` relations in the upstream Karnataka snapshot dated 2026-11-27T00:46:35Z, whose PBF hash is recorded above. This broader source retains stop-area relations and non-road features that may be absent in the repository's walking-data clip. The public OSM API was checked on 2026-12-03. All nine gate nodes and their respective station nodes are direct members of the same named stop area in both sources. [Swami Vivekananda Road, relation 9479560 v7](https://www.openstreetmap.org/relation/9479560/history) · [Indiranagar, relation 9479561 v7](https://www.openstreetmap.org/relation/9479561/history) · [Halasuru, relation 9479562 v4](https://www.openstreetmap.org/relation/9479562/history)

The CSTEP field survey maps SV Road gates A–E in Figure 45 and describes E in Figures 53–54. Its gate layout corroborates the station association of the mapped 80 Feet Road exits. The operator's network diagram provides station and corridor context. These sources establish mapped or historical evidence, and current gate access remains a field task. [CSTEP survey, Figures 45 and 53–54](https://web.cstep.in/drupal/sites/default/files/2020-06/2_Infrastructure_Integration_KEA_Addressed.pdf#page=42) · [BMRCL network diagram](https://english.bmrc.co.in/schematic-route-map/)

The final boundary experiment uses a wider walking-only clip of the same Karnataka PBF. Its bounds are 77.580° E minimum longitude, 12.930° N minimum latitude, 77.690° E maximum longitude and 13.032° N maximum latitude. Referenced nodes and tags are preserved. The archived wider clip SHA-256 is `bc5d86ed7f46a5e285e1eee17f9532f73295ae38ba8c411418730ed03c7bcde4`. The original sample clip is retained. To recreate the wider clip, pass the pinned PBF to `python -m scripts.prepare_boundary_extract SOURCE.pbf DESTINATION.osm.gz` with the optional `osmium` Python package installed. The offline project run uses the checked-in clip. [Wider clip](../data/raw/downloaded_source_data/osm_bengaluru_boundary_2026-11-27.osm.gz)

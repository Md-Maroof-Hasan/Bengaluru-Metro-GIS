# Teammate 2 · Walking accessibility

The analysis compares straight-line distance to a metro entrance with shortest walking distance along the mapped pedestrian network. The sample covers Indiranagar, Halasuru, and Swami Vivekananda Road on the Purple Line. The source is the OpenStreetMap snapshot dated **2026-11-27**. All analysis geometries use **EPSG:32643**, with distances in metres. [OpenStreetMap attribution and license](https://www.openstreetmap.org/copyright)

## Run the analysis

From the repository root with Python 3.11 or 3.12, create a virtual environment. Activate it before using the commands below.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m src.accessibility.run_analysis
python -m pytest -q
```

On Windows PowerShell, activate the environment with `.\.venv\Scripts\Activate.ps1`, or use `.\.venv\Scripts\python.exe` in place of `python` for installation, analysis and tests. The analysis uses the files already in GitHub and requires no live OpenStreetMap downloads. Use `--input-dir`, `--results-dir`, and `--maps-dir` for different input and output directories. `--origin-grid-m` changes the spacing of the comparison sample.

The notebook can regenerate the analysis in a temporary folder or display the saved outputs. [Open the notebook in Colab](https://colab.research.google.com/github/Md-Maroof-Hasan/Bengaluru-Metro-GIS/blob/main/notebooks/02_Walking_Accessibility.ipynb)

## Input checks and assumptions

| Teammate 1 file | Role |
| --- | --- |
| `metro_stations.gpkg` | Station names, stable IDs, and map markers |
| `metro_entrances_linked.gpkg` | Entrance positions, OSM node references, and provisional station assignments |
| `walking_network_snapped.graphml` | Directed multigraph used for routing |
| `walking_network_snapped.gpkg` | Node and edge geometries checked against GraphML, with roads used as the map background |
| `study_area.gpkg` | Boundary used for map context |
| `entrance_network_connectivity_snapped.csv` | Entrance node IDs, components, and manual-snap flags |
| `entrance_station_review.csv` | Station-link review flags, including E: 80 Feet Road |
| `README.md` and `validation_report.md` | Handoff provenance, input checks, and field-verification notes |

These files are under `data/processed/`. The loader checks the CRS, geometry, edge direction, positive metre lengths, graph and GeoPackage identifiers, and entrance components. The real handoff contains 11,986 walking nodes and 27,324 directed edges. All nine entrance nodes are in component 1.

The analysis retains the original provisional association flags. The subsequent OSM evidence review supports all nine station associations. The graph includes three geometric connectors, represented by six directed edges tagged `source=manual_snap`. Check their pedestrian access and levels before interpreting them as walkable. The station review also flags **E: 80 Feet Road** at 100.61 m from its assigned station. [Teammate 1 handoff README](../data/processed/README.md) · [Entrance evidence](../data/processed/entrance_evidence_review.csv)

## Walking distances and thresholds

A graph node is a mapped location. Each directed edge represents permitted travel in the encoded direction. Parallel edges are kept, and their `length_m` values are the routing costs. Dijkstra finds the lowest summed cost because the weights are positive.

For a station with several entrances, the algorithm starts at all of them on a reversed view of the directed graph. The distance it returns for an origin is the shortest walk **from that origin to any of the station’s entrances in the original graph**. The same helper accepts one entrance. The sample route exporter puts the returned path back in the original direction and attaches the exact directed edge keys, route geometry, distance and a manual-connector flag.

For a directed edge from `u` to `v`, consider someone starting partway along the edge. Their remaining cost is the length of the remainder to `v` plus the shortest distance from `v` to an entrance. For budget `T` and distance `d(v)`, the included suffix has a cost of at most `T - d(v)`. The implementation interpolates that suffix along the line. Opposite directions and exact coincident edges are merged as intervals. Summary kilometres are computed from a spatial union of the included lines, which also removes overlaps between differently segmented or station-specific geometries. The same road can legitimately appear for two different stations in the geographic layers.

## Straight-line and walking comparison

Straight-line zones are 800 m and 1,200 m buffers around the entrance points. Individual buffers are dissolved by station and then combined across all stations. The Euclidean area is reported in square metres and the walking service area is exported as road lines measured in metres.

The origin sample uses actual mapped road nodes. For each occupied 250 m grid cell in each network component, it selects the ordinary road node closest to that cell's centre, excluding entrance and synthetic snap nodes. This samples disconnected components separately. The counts describe these selected road nodes and should not be interpreted as percentages of residents or all street locations.

Each origin is paired with its closest entrance by straight-line distance. Both distances, their difference, and the circuity ratio use that same entrance. The `nearest_walking_entrance_id`, `nearest_walking_station_id`, and `nearest_walking_m` fields give the best reachable alternative across all entrances. The walking comparison remains blank for an unreachable pair. A zero straight-line distance has no ratio. `nearest_walking_status` independently reports reachability to any selected entrance. In the summary, `unreachable_count` describes the straight-line-selected entrance, `unreachable_to_any_entrance_count` describes all entrances, and `alternate_only_count` counts origins that can reach a different gate when their selected one is unreachable.

Forward Dijkstra checks reproduced all 520 saved origin comparisons. In this sample, 300 origins reached their straight-line-selected entrance. The other 220 were also unreachable to every selected entrance under the same graph assumptions, so `alternate_only_count` is 0. Among the 300 reachable origins, 66 had a different fastest walking entrance. The median walking distance was **355.97 m longer** than the straight-line distance for reachable pairs, and the median circuity was **1.33×**. At 800 m, 139 sampled origins met the straight-line threshold and 58 met the walking threshold for the same entrance. Three mapped routes illustrate the differences. The Halasuru example uses a manual connector, and the SV Road example ends at E: 80 Feet Road. [Distance summary](../data/results/distance_summary.csv) · [Comparison map](../outputs/accessibility/accessibility_comparison.png)

All ten result layers were opened and checked in QGIS 3.40.6. The three route geometries, direction sequences, and lengths were checked against their source edges in the walking GeoPackage. In the notebook’s real-data validation, the 800 m lines lie within the 1,200 m lines for each station.

## Outputs for Teammate 3

Open GeoPackages in QGIS at EPSG:32643. The following files are under `data/results/`.

| Output | Layers or fields |
| --- | --- |
| `reachable_roads_800m.gpkg`, `reachable_roads_1200m.gpkg` | `reachable_roads` lines with `station_id`, `threshold_m`, `min_network_m`, `segment_length_m`, `coverage_status`, and `is_manual_connector`. The minimum is the lowest reachable cost anywhere on the exported line. The connector field describes the line itself. |
| `reachable_nodes.gpkg` | `reachable_nodes` points with `station_id`, `threshold_m`, `node_id`, `network_m`, and `component_id` |
| `buffers_800m.gpkg`, `buffers_1200m.gpkg` | `station_buffers` and `combined_buffer` polygons with `threshold_m` and union-based `area_m2` |
| `station_accessibility.gpkg` | `metro_stations` points with stable station IDs, corridor, and entrance count |
| `sample_routes.gpkg` | Three `sample_routes` lines with directed edge IDs and `uses_manual_snap`, plus `sample_origins` points for the distance comparisons |
| `distance_comparison.csv`, `distance_summary.csv` | Origin-level distances and ratios, with summary statistics by station and for the sample |
| `service_area_summary.csv`, `entrance_review.csv`, `run_summary.json` | Union road lengths, input review flags, thresholds, CRS, and run metadata |

Use the following helper with an origin already associated with an appropriate walking graph node. For a population-grid handoff, retain an origin ID, the chosen graph node ID, how the location was linked, and a separate off-network offset if applicable. A missing graph distance should remain unreachable. A nearest-node link requires a separate access assumption before adding its offset to a network distance.

```python
from pathlib import Path
from src.accessibility.load_network import load_study
from src.accessibility.shortest_paths import distances_to_entrances

study = load_study(Path("data/processed"))
distance_by_node = distances_to_entrances(study.graph, study.entrances.graph_node_id)
# Example road node from sample_routes.gpkg
distance_m = distance_by_node.get(631853251)
```

Reachable segments are lines, and the buffers measure Euclidean proximity. The saved results describe the encoded network within the supplied study area. Field checks of gates, crossings, levels and access remain necessary, and paths outside the clipped input may change accessibility near the boundary.

### Using a population grid

1. Read either threshold's `combined_buffer` for an all-station Euclidean estimate. Use `station_buffers` with `station_id` and `threshold_m` for station-specific estimates. Overlapping station areas can count the same residents more than once if summed.
2. Align the GHSL grid footprint and GIS layers in a suitable projected CRS and record the GHSL release, year, original grid and any resampling. Preserve population totals when changing grids. For partly covered cells, document the inclusion rule and any within-cell uniformity assumption.
3. For a walking estimate, assign grid origins to appropriate public network locations using a documented access rule. Persist `origin_id`, `node_id`, `origin_snap_offset_m`, and mapping status. Use the node-distance helper above and apply the 800 m or 1,200 m threshold after accounting for any supported access offset. Keep unreachable or unmapped cells visible as separate statuses.
4. Use reachable roads for network context and quality checks. Any exploratory corridor buffered from those lines needs a stated buffer width and an explicit proxy label. Its area does not establish exact residential walking-distance coverage.

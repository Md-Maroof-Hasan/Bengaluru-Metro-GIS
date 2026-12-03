# Network-Based Last-Mile Accessibility and Population Coverage Analysis of Bengaluru Metro Using GIS

This GIS study follows four stages: acquire and validate the pedestrian network and metro entrance data, measure directed walking and straight-line accessibility, estimate population coverage, and integrate the results with model agreement, sensitivity and field-review priorities. The sample covers three Purple Line stations and the union of their 2 km buffers.

## Workflow and research objectives

How much estimated population is within 800 m or 1,200 m of a metro gate by straight-line distance and by walking the mapped graph? The study evaluates Halasuru, Indiranagar and Swami Vivekananda Road within the union of their 2 km buffers. It quantifies the gap between methods and tests whether model assumptions change the result.

```mermaid
flowchart LR
    A[Public OSM and GHS-POP datasets] --> B[Preprocessing]
    B --> C[Metro entrances and walking links]
    C --> D[Directed network construction]
    D --> E[Inbound shortest paths and entrance buffers]
    E --> F[Accessibility classification]
    F --> G[Population coverage]
    G --> H[Agreement evaluation]
    H --> I[Connector, linkage and boundary sensitivity]
    I --> J[Final maps and conclusions]
```

Use OpenStreetMap for streets and gates and European Commission JRC GHS-POP for the 2025 population projection. EPSG:32643 supports metric distances and areas. See the methods and formulas in the report. [Data provenance](documentation/data_sources.md) · [Academic report](documentation/final_academic_report.md)

## Reproduce the full study

After installing the requirements, run these from a complete repository checkout. The offline reproduction writes raw preparation, curated replay, routing, population coverage, evaluation and geographic experiments into a new destination.

```bash
python -m pip install -r requirements.txt
python -m pytest -q
python -m scripts.reproduce_project --output-root ./submission-run
```

Open `qgis/Bengaluru_Metro_Accessibility.qgz` from the checkout to use the published layers and two print layouts. The offline HTML shows the executed master notebook for a classroom presentation. [QGIS instructions](qgis/README.md) · [HTML report](outputs/final_analysis/Final_Integrated_Analysis.html) · [Presentation outline](documentation/final_presentation_outline.md) · [Demo guide](documentation/project_demo_guide.md)

## Notebooks and Google Colab

| Notebook | Contents | Open |
| --- | --- | --- |
| 01 Data Preparation | Sources, study area and the curated OSM handoff | [Open in Colab](https://colab.research.google.com/github/Md-Maroof-Hasan/Bengaluru-Metro-GIS/blob/feature/final-project-completion/notebooks/01_Data_Preparation.ipynb) |
| 02 Walking Accessibility | Directed shortest paths, road coverage and sample comparisons | [Open in Colab](https://colab.research.google.com/github/Md-Maroof-Hasan/Bengaluru-Metro-GIS/blob/feature/final-project-completion/notebooks/02_Walking_Accessibility.ipynb) |
| 03 Population Coverage | GHS-POP, population weighting and link sensitivity | [Open in Colab](https://colab.research.google.com/github/Md-Maroof-Hasan/Bengaluru-Metro-GIS/blob/feature/final-project-completion/notebooks/03_Population_Coverage.ipynb) |
| 04 Final Integrated Analysis | Recomputed final measurements, agreement, gate audit, maps and scenarios | [Open in Colab](https://colab.research.google.com/github/Md-Maroof-Hasan/Bengaluru-Metro-GIS/blob/feature/final-project-completion/notebooks/04_Final_Integrated_Analysis.ipynb) |

After opening in Colab, use **Runtime → Run all**. The setup cell checks out the repository and installs its dependencies. Local Jupyter runs use the checked-out files. The master notebook can also replay all upstream stages with `REBUILD_ALL = True`. [Manual verification steps](documentation/project_demo_guide.md#exact-manual-colab-check)

## Repository layout

| Path | Contents |
| --- | --- |
| `data/raw/`, `data/original/`, `data/processed/` | Archived sources, preserved original handoff and curated graph and gates |
| `data/results/` | T2 network results, T3 population results and final metrics and GIS layers |
| `src/`, `scripts/`, `tests/` | Analysis stages, offline reproduction scripts and automated checks |
| `notebooks/`, `outputs/` | Four executed notebooks, final figures and the offline report |
| `qgis/`, `documentation/` | Teaching project and print layouts, methodology, report, presentation and viva |

## Teammate 1 · Data preparation and handoff

The current T1 archive is **Bengaluru-Metro-GIS-T1-handoff-v2.zip**. It contains the linked stations and entrances, the snapped walking graph, and the processed layers. The three-station sample has 9 entrances, 11,986 snapped graph nodes, and 27,324 directed edges in EPSG:32643. Named OSM stop-area relations support all nine station associations. The entrances and the three provisional connections still need current pedestrian-access checks. [T1 v2 ZIP](Bengaluru-Metro-GIS-T1-handoff-v2.zip?raw=true) · [Handoff and evidence](data/processed/README.md) · [T1 notebook](https://colab.research.google.com/github/Md-Maroof-Hasan/Bengaluru-Metro-GIS/blob/feature/final-project-completion/notebooks/01_Data_Preparation.ipynb)

## Teammate 2 · Walking accessibility

The committed analysis uses the T1 v2 network. It exports 800 m and 1,200 m reachable road lines, Euclidean buffer polygons, sample routes, results tables, and four maps. The comparison distinguishes walking to the closest straight-line entrance from walking to any of the nine entrances. [T2 methodology and T3 handoff](documentation/teammate2_methodology.md) · [T2 notebook](https://colab.research.google.com/github/Md-Maroof-Hasan/Bengaluru-Metro-GIS/blob/feature/final-project-completion/notebooks/02_Walking_Accessibility.ipynb) · [Results](data/results/) · [Maps](outputs/accessibility/)

## Teammate 3 · Population coverage

Teammate 3 estimates 2025 population near the nine mapped entrances for the same three stations. It reports area-weighted straight-line coverage and compares straight-line and modelled walking distances for matched population-cell origins at 800 m and 1,200 m. A lossless 100 m window from the European Commission JRC GHS-POP R2023A V1.0 raster is included for offline use. The product is a population projection. [Source and cache](data/raw/population/) · [Official product](https://human-settlement.emergency.copernicus.eu/ghs_pop2023.php)

After installing the dependencies below, verify the checked-in raster, then run into fresh output directories.

```bash
python -m src.population.download_population --offline
python -m src.population.run_analysis --offline --results-dir ./population-run/results --maps-dir ./population-run/maps
python -m pytest -q
```

To obtain a fresh copy from the official JRC tile, pass a new cache directory.

```bash
python -m src.population.download_population --cache-dir ./ghsl-cache
python -m src.population.run_analysis --offline --cache-dir ./ghsl-cache --results-dir ./population-run-fresh/results --maps-dir ./population-run-fresh/maps
```

Use `--population-raster`, `--population-year`, and `--population-units` for local inputs. Use `--input-dir` for an alternative T1 handoff, `--teammate2-dir` for matching T2 results, and `--max-link-m` to change the 100 m baseline link limit. Sensitivity runs by default. Use `--no-sensitivity` to skip it. The command requires fresh output paths or explicit `--overwrite` when results already exist. See `python -m src.population.run_analysis --help` for details.

The baseline estimates **432,704** people in the study area and modelled walking coverage of **23.61%** at 800 m and **41.98%** at 1,200 m. The results depend on representative points, assumed origin links, a clipped walking network and three provisional entrance connections. Confirm current gate access and local walking links before treating modelled access as verified. [Results](data/results/population/) · [Maps](outputs/population/) · [Methodology](documentation/teammate3_methodology.md) · [Validation](documentation/teammate3_validation.md) · [Teammate 4 handoff](documentation/teammate3_handoff.md) · [Colab notebook](https://colab.research.google.com/github/Md-Maroof-Hasan/Bengaluru-Metro-GIS/blob/feature/final-project-completion/notebooks/03_Population_Coverage.ipynb)

## Teammate 4 · Final integrated analysis

The final notebook recomputes the project indicators from the saved handoffs. It covers network structure, population coverage, agreement matrices, same-gate circuity, priority locations, and sensitivity to each provisional connector and to origin placement. The study estimates modelled walking coverage of 23.61% at 800 m and 41.98% at 1,200 m. Excluding only the provisional Halasuru connection isolates its gate and reduces those counts by about 69,785 and 121,875. Wider routing adds some routes without changing the two threshold estimates. [Final completion audit](documentation/final_completion_audit.md) · [Halasuru field verification](documentation/halasuru_connector_review.md)

```bash
python -m pytest -q
python -m src.final_analysis.run_analysis --results-dir ./final-run/results --figures-dir ./final-run/figures
```

Start with the executed notebook or HTML report. For GIS review, open the relative-path QGIS project from a complete checkout. [Executed notebook](notebooks/04_Final_Integrated_Analysis.ipynb) · [Colab](https://colab.research.google.com/github/Md-Maroof-Hasan/Bengaluru-Metro-GIS/blob/feature/final-project-completion/notebooks/04_Final_Integrated_Analysis.ipynb) · [HTML report](outputs/final_analysis/Final_Integrated_Analysis.html) · [QGIS](qgis/) · [Final findings](documentation/final_project_findings.md) · [Validation](documentation/teammate4_validation.md) · [Viva](documentation/project_viva_questions.md)

## Install

Use 64-bit Python 3.11 or 3.12. The module was tested with Python 3.12 and OSMnx 2.1.2. Install QGIS separately to view the exported layers. Run the commands below from the `Bengaluru-Metro-GIS` folder.

**Ubuntu/Linux**

```bash
# On Ubuntu, install these once if Python or venv is missing.
sudo apt install python3 python3-venv
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
```

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

In the examples below, use `.venv/bin/python` on Linux or `.\.venv\Scripts\python.exe` on Windows in place of `python`, unless your virtual environment is already active. [Python downloads](https://www.python.org/downloads/) · [QGIS downloads](https://qgis.org/download/)

## Run the sample

For a fresh download using OpenStreetMap Overpass, choose an unused output folder.

```bash
python -m src.prepare_data --mode sample --output-root ./results-fresh
```

To rerun data preparation from the saved OpenStreetMap snapshot, use this command. It can run offline after installing dependencies.

```bash
python -m src.prepare_data --mode sample --offline --osm-xml data/raw/downloaded_source_data/osm_bengaluru_2026-11-27.osm.gz --output-root ./results-reproduced
```

A GitHub checkout includes the validated handoff and the raw sample snapshot. Use an explicit output root for new preparation runs. A new output root gives each run its own `data/processed`, `data/raw/downloaded_source_data`, and `outputs` folders. Use `--overwrite` to update those same files after a complete run, and close any GeoPackages open in QGIS if Windows has locked them. An incomplete overwrite attempt keeps the prior GIS files and marks that in the new CSV. The command exits with code 1 if station or walking-network data is incomplete. A first incomplete run saves the available layers and a quality report. Entrance data can be missing in a complete run, with details in the report.

### Reproduce the curated v2 handoff

The offline data preparation command above recreates the base GIS export. Replay the recorded station links and three provisional connectors from the preserved input files into a new folder. The replay also generates the T1 preview map and quality CSV.

```bash
python -m src.reproduce_handoff --output-root ./handoff-replayed
python -m src.accessibility.run_analysis --input-dir ./handoff-replayed/data/processed --results-dir ./handoff-replayed/results --maps-dir ./handoff-replayed/maps
```

Run T2 against the committed v2 data with `python -m src.accessibility.run_analysis`. It writes to `data/results/` and `outputs/accessibility/`. The `--results-dir` and `--maps-dir` options let you compare a new run in isolation.

### Local inputs

- For OpenCity, download a KML from its dataset page and pass `--stations-kml path/to/stations.kml`. The pipeline also discovers a file named `bengaluru_metro_stations.kml` in the output root’s `data/raw/downloaded_source_data` folder. A local station GeoPackage or GeoJSON can be supplied with `--stations-file`. Use a `station_name` or `name` column with a known CRS. [OpenCity Bengaluru Metro Stations](https://data.opencity.in/dataset/bengaluru-metro-stations)
- Use `--osm-xml path/to/extract.osm.gz` for a new OSM extract that covers the whole study area. For a regional `.osm.pbf`, clip and convert it to OSM XML with a tool such as Osmium. Preserve way-node references and tags during clipping. The bundled snapshot covers the sample only. [Osmium Tool documentation](https://osmcode.org/osmium-tool/)
- Use `--walk-graphml path/to/walk.graphml` to reuse an OSMnx walking graph covering the study area. Use `--entrances-file path/to/entrances.gpkg` for a dedicated layer of mapped entrance points. Add a `station_name` column with the exact configured name for entrances whose association has been confirmed. Use `--stations-layer` or `--entrances-layer` to select a named layer in a GeoPackage.
- Add `--offline` to disable Overpass. Sources that cannot be read appear in the CSV. If a source is slow or unavailable, use the saved extract or configure another Overpass API base URL in `config/settings.yaml`. [Public Overpass instances](https://wiki.openstreetmap.org/wiki/Overpass_API#Public_Overpass_API_instances)

## Change the station selection

Edit [config/settings.yaml](config/settings.yaml). Add one record per station with its display `name`, a unique lower-case `id`, and any known name variants in `aliases`. Keep existing IDs stable so joins continue to work. Adjust `station_search_bbox` in west, south, east, north order if the selected stations span a wider area, and set `buffer_m` for the study boundary. The pipeline joins overlapping buffers into one geometry and preserves separate parts where buffers do not overlap. A wider selection may benefit from a saved extract that covers all the stations and their buffers. You can pass an alternate file with `--config path/to/settings.yaml`.

## Files from a pipeline run

The paths below are relative to the output root for a new run. For the curated teammate handoff, use the [handoff README](data/processed/README.md).

| File | Contents |
| --- | --- |
| `data/processed/study_area.gpkg` | `study_area` multipolygon with the buffer size and station count |
| `data/processed/metro_stations.gpkg` | `metro_stations` point locations with stable `station_id`, source IDs, and source coordinates |
| `data/processed/metro_entrances.gpkg` | `metro_entrances` points with mapped entrance IDs, station association status, and nearest eligible edge distance |
| `data/processed/walking_network.gpkg` | `walking_nodes` points and `walking_edges` directed lines with OSM attributes and `component_id` |
| `data/processed/walking_network.graphml` | Full directed OSMnx graph with OSM node IDs, edge keys, weights, geometries, and projection |
| `outputs/station_road_map.png` | Preview with stations, the boundary, walking links, and source-verified entrances when available |
| `outputs/data_quality_report.csv` | Counts, source information, run status, and review items |

1. In QGIS, drag the four GeoPackages into the map and select both layers in `walking_network.gpkg`. Set the project CRS to **EPSG:32643 (WGS 84 / UTM zone 43N)**. The station longitude and latitude fields are EPSG:4326.
2. Use `station_id` to join entrance points to stations. Use confirmed entrance points as walking origins and the station layer as a location reference.
3. Use `walking_edges.length_m` for projected line lengths. The `u`, `v`, and `key` fields identify directed edges and match the GraphML. Opposite directions can share a geometry. Use `component_id` to identify disconnected groups and check bridges, tunnels, and barriers before applying snapping or topology tools. In Python, load the GraphML with `osmnx.io.load_graphml("data/processed/walking_network.graphml")`.
4. Open the CSV and inspect the `review` and `error` rows. The [quality notes](documentation/data_quality_notes.md) explain how to read them and document what remains to check.

## Data and tests

The delivered sample uses an OpenStreetMap snapshot dated **2026-11-27**, retrieved from OpenStreetMap France on **2026-11-28**. The unsnapped export contains 11,980 walking nodes and 27,312 directed edges across 129 weakly connected components. Its largest component has 10,825 nodes. See the [source record](documentation/data_sources.md) for attribution and reproducibility details.

Run the automated tests with `python -m pytest -q`. The final audit passed all 22 tests in a clean Python 3.12 environment. It also executed both notebooks in local Jupyter and independently reproduced the real routing, service area and buffer results. The linked notebook pages open in Google Colab. Hosted runtime execution remains unverified. [Final audit and field-verification checklist](documentation/T1_T2_Final_Audit.md)

Map and OSM data © OpenStreetMap contributors, available under the Open Database License. [OpenStreetMap attribution and license](https://www.openstreetmap.org/copyright)

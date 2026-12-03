# Teammate 3 validation

Validation used the real three-station handoff inherited from commit `9a6b5a423f41fab12da04be7c66677136e3bb549` on `fix/t1-t2-final-validation`. PR #3 was open during delivery. The study boundary covers 21,958,953.27 m² and uses a 2,000 m station buffer. Inputs contain three stations, nine linked entrances, 11,986 graph nodes, 27,324 directed edges and six provisional connector arcs. The T2 comparison has 520 sampled road origins, of which 300 can reach at least one selected entrance.

## Commands and outcomes

Run from the project root. Use a fresh results and map directory for each verification run.

```bash
python -m pip install -r requirements.txt
python -m pip check
python -m pytest -q
python -m src.population.download_population --offline
python -m src.population.download_population --cache-dir ./ghsl-check
python -m src.population.run_analysis --offline --cache-dir ./ghsl-check --results-dir ./validation/results --maps-dir ./validation/maps
python -m src.population.run_analysis --offline --population-raster data/raw/population/ghs_pop_2025_bengaluru.tif --max-link-m 50 --no-sensitivity --results-dir ./validation-local/results --maps-dir ./validation-local/maps
```

- Before changes, `python -m pytest -q` reported **22 passed in 2.54s**. The final clean virtual environment run reported **32 passed in 2.22s**, with zero failures. `pip check` reported no broken requirements.
- The tests cover count and density inputs, valid zeros, unknown values, partial overlaps, CRS, unique native cell IDs, count preservation and deterministic preprocessing, dissolved station overlap, inclusive routing thresholds, parallel and directed edges, offset accounting, rejected links, disconnected nodes, minimum gate distances, sensitivity, GeoPackage output and overwrite protection.
- Both live acquisition into an empty cache and offline extraction from the original ZIP recreated the checked-in TIFF SHA-256 `1a6c63b19737854d9182dd88016109c01a18d242ca23a05403c3c859e17568b4`. The analysis reproduced the published totals in independent output directories. All seven CSV/JSON outputs were byte-identical. Six GIS layers matched by CRS, attributes and geometry, and all eight decoded map images matched. Running against existing outputs without `--overwrite` returned code 1 before writing.
- The local-raster run with 50 m linking produced **353,582.18** linked people, **79,122.22** unlinked, and walking coverage of **97,164.62** and **167,166.45**. These values agree with the 50 m baseline sensitivity rows. Sensitivity files are omitted in that run.
- Python 3.12.14, Rasterio 1.5.2, GeoPandas 1.2.1, Shapely 2.2.0, PyProj 3.8.0, OSMnx 2.1.2 and NetworkX 3.7 were used. The manifest lists the remaining versions and input checksums. [Run summary](../data/results/population/population_run_summary.json) · [Source checksums](../data/raw/population/source_metadata.json)

## Independent real-data checks

| Check | Result |
| --- | --- |
| Raster extraction and totals | All 2,313 values match their exact native tile rows and columns. 84 are valid zeros. There were no NoData or invalid intersecting cells and no area outside valid data. Recomputing clipped areas gave 432,704.39882235 estimated people. |
| GIS layer validation | GeoPandas and the QGIS 3.40.6 OGR provider opened all six EPSG:32643 layers. Features were non-empty and valid. The five grid/origin/accessibility layers contain 2,313 features each, and the gap layer contains 1,856 features unique on cell and threshold. All representative points are covered by their clipped cell polygons. This used the QGIS application provider in offscreen mode. |
| Directed routing | Forward Dijkstra on the original graph independently checked 10 origins, including two disconnected origins, across all four station scopes. Gate labels, reachability, offset-inclusive distances and coverage flags agreed for the 40 origin/scope pairs. Rejected origins have null accepted node IDs and offsets above 100 m. |
| Euclidean population coverage | Independently unioned the station buffer geometries and summed raster counts weighted by intersections. Results were 158,590.09243041 at 800 m and 244,875.82605531 at 1,200 m. |
| Coverage hierarchy and counting | The 800 m combined walking cell set is a subset of the 1,200 m set. Coverage stays within known population, and combined results are at least as large as each station result. Classified people and linkage states reconcile within 0.000001 people. No network-only cells occurred. |
| Connector sensitivity | The 48 sensitivity rows enumerate three link limits, two graph scenarios, two thresholds and four station scopes. Removing six directed arcs did not improve routes or increase anyone's modelled coverage. Candidate node choices and offsets were fixed. |
| Notebook | All 12 code cells executed in local Jupyter against the real data and the eight figures were saved in the notebook. A second execution from an empty directory cloned the published feature branch and ran all 12 cells. The Colab-specific runtime remains untested. |

The model does not resolve physical access at the nine gates, grade separation and barriers along assumed origin links, or current walkability of the three provisional connectors. Halasuru's estimate depends strongly on its provisional connector. Teammate 4 can present the scenario comparison and use the unresolved locations for field checks. [T1/T2 audit](T1_T2_Final_Audit.md) · [Teammate 4 handoff](teammate3_handoff.md)

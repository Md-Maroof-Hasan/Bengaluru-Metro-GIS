# Final analysis validation

## Revisions and commands

The integrated analysis uses Teammate 3 commit `1ebe9ee3e1997b80d6eebb1f7cd0e0e3e69b3166` from open PR #4. PR #4 incorporates the T1/T2 validation branch at `9a6b5a423f41fab12da04be7c66677136e3bb549`. The baseline graph, population raster, input GIS files and preceding notebooks are inherited in place. The final work was submitted in PR #5 against the open Teammate 3 branch.

```bash
python -m pip install -r requirements.txt
python -m pip check
python -m pytest -q
python -m src.final_analysis.run_analysis --results-dir ./final-check/results --figures-dir ./final-check/figures
python -m pip install "nbconvert>=7,<8" ipykernel
python -m nbconvert --to html --template classic --no-input --output-dir ./final-check notebooks/04_Final_Integrated_Analysis.ipynb
QT_QPA_PLATFORM=offscreen /usr/bin/python3 qgis/build_project.py
```

Before implementation, **32 inherited tests passed**. The final run reported **39 passed in 4.20s** and no broken Python dependencies. The seven new tests cover weighted and cell-based matrices, unknown and missing observations, zero denominators, Jaccard and agreement formulas, population overlap, inclusive thresholds, directed partial-edge linking, reciprocal connectors and coverage invariants. The test environment used Python 3.12.14. The final run's manifest records library versions and upstream provenance. [Run manifest](../data/results/final_analysis/final_summary.json)

## Verified computational results

| Check | Evidence |
| --- | --- |
| Vector integrity and CRS | Seventeen input layers have valid nonempty geometries in EPSG:32643. Explicit primary or composite keys were checked. Optional unknown fields remain reported. |
| Raster weights | All 2,313 known counts match their native raster positions. The count includes 84 valid zeros and excludes no NoData cells in this study. Every representative point lies in its clipped cell. Native-area fractions reproduce population weights. |
| Counts and population conservation | All known populations reconcile across status and agreement categories within 0.0001 people. Both thresholds contain the required populations; combined buffer validation uses dissolved polygons. Station coverage stays within combined coverage under the same method. |
| Directed routes | Forward Dijkstra and independent point distances agree for 15 deterministic origins and 60 station/combined checks. Examples cover short and long routes, high-population cells, disconnected and unlinked origins, near-threshold cases, and connector-sensitive origins. |
| Sensitivity | All eight connector subsets were computed. Removing edges did not improve fixed-origin routes. The original and all-removed population estimates agree with the inherited T3 results. |
| Road-origin threshold checkpoint | T2 reports 58 road origins within 800 m to their nearest direct gate. The final nearest reachable gate calculation yields 61. The methods both yield 99 at 1,200 m. The checkpoint counts for the 520 road origins and 300 finite routes to any entrance agree. |
| Geographic assessment | The graph and inset maps show the nearby sidewalk and path gap at Halasuru, and the geometric connections near the Swami Vivekananda Road crossings and viaducts. These observations do not establish current public access. |
| Isolated CLI rerun | All 24 CSV/JSON outputs matched byte for byte. All four final GeoPackage layers matched by feature, geometry and CRS. All 17 PNGs matched pixel for pixel at 300 DPI. |
| Notebook and HTML | All 14 code cells executed in local Jupyter using the real inputs, including a second run that cloned the published branch from an empty directory. Seventeen computed figures are embedded. The standalone HTML contains the saved tables, maps and conclusions. The notebook and saved results opened on hosted Colab. Selecting Run all presented Google's sign-in prompt, leaving hosted execution unverified. |
| Integrated QGIS | QGIS 3.40.6 saved and reopened the QGZ with 17 valid vector layers in eight groups. All 17 relative sources resolved again in a relocated GitHub checkout. The automated verification used the QGIS application offscreen. |

[Audit table](../data/results/final_analysis/validation_results.csv) · [Forward-route examples](../data/results/final_analysis/forward_validation_examples.csv) · [Geographic evidence and field checklist](final_project_limitations.md)

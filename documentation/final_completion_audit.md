# Final completion audit

## Repository state and integration

Remote main was `4a402b7fc70312633b2cf7d5eb3f0ed12070cb1e` at inspection. PRs #3, #4 and #5 were open and unmerged. Their heads were `9a6b5a423f41fab12da04be7c66677136e3bb549`, `1ebe9ee3e1997b80d6eebb1f7cd0e0e3e69b3166` and `9439c517e1f03951652a4700583b78a621f0a107`. Git ancestry confirmed that #5 already contained main and the earlier two heads. The integration branch therefore started at #5 and preserved the original lineage without merging any of those branches separately. The review target is `main`.

## Completion and follow-up

| Work item | Status | Evidence, impact and next action |
| --- | --- | --- |
| Integrate all four teammate implementations | Completed and verified | The final branch inherits the earlier code, data, notebooks, tests, figures and contribution history. The published baseline model assumptions remain available. |
| Merge into main | Blocked by external requirements | Main was left untouched. A repository maintainer can review the final integration PR and merge it with **Create a merge commit** to preserve the four stages' existing ancestry. Manual approval is required. |
| Structure, paths and ignore rules | Completed and verified | Paths for existing notebooks, data and QGIS layers were preserved. Notebook checkpoints and SQLite sidecars are ignored. |
| Raw source preparation and curated replay | Completed and verified | A fresh offline run prepared OSM sources and replayed nine gate links and the three provisional connectors under separate output paths. The raw rebuild reproduced all 11,980 nodes and 27,312 directed arcs in the archived unsnapped graph, preserving geometry, length and eligibility. The later stages use the curated graph. |
| Independent metric validation | Completed and verified | Recalculated the two agreement matrices, metric denominators, matched coverage and dissolved-buffer population; independently checked 15 origins across 60 route scopes in the final pipeline. All baseline coverage values reconcile. |
| Gate coordinate and identifier audit | Completed and verified | All three stations and nine mapped gate coordinates match the archived node coordinates. The OSM evidence and available survey corroboration establish mapped association. |
| Current public access at all nine gates | Blocked by external requirements | Current hours, signage, levels and barriers require independent observation. The final gate audit retains the unverified status. Manual field verification is required. |
| Halasuru model sensitivity | Completed and verified | The only mapped gate is detached when its 5.74 m arc pair is removed. Combined threshold population decreases by 69,785 and 121,875. All eight earlier connector scenarios are preserved. |
| Physical Halasuru link | Blocked by external requirements | The archived sidewalk and gate support the geometry only. Verify continuous legal pedestrian access between the exact coordinates and independently check any alternative gate. The dependency must be discussed alongside the baseline. Manual field verification is required. |
| Study boundary sensitivity | Completed and verified | Tested +500 m, +1,000 m and +2,000 m with identical baseline arcs, gate edits, population boundary and origin links. All three added extents recover routes for 35 sampled nodes and roughly 2,124 estimated people. Neither threshold population changes. |
| Final figures and layouts | Completed and verified | Nineteen 300 DPI PNGs reproduce pixel-for-pixel. Two new figures also have vector PDFs. PyQGIS exported two printable A4 layouts. |
| Automated tests | Completed and verified | Baseline 39 passed. The integration suite passed 41 tests. The pre-merge review passed 46 tests, with zero failures or skips. The added checks cover preserved arcs, gate isolation, and containment of generated population cache paths. |
| All notebooks in local Jupyter | Completed and verified | Fresh clone and freshly installed dependencies. Notebook 01 ran 8 cells, 02 ran 7, 03 ran 12, and 04 ran 15. The master notebook also ran all 15 cells with `REBUILD_ALL=True`. Figures and tables are saved. |
| Hosted Google Colab execution | Blocked by external requirements | The earlier master preview rendered on Colab and **Run all** reached Google sign-in. This integration is locally verified. Hosted execution needs a signed-in runtime. **Run all** steps are in the demo guide. |
| QGIS project portability | Completed and verified | QGIS 3.40.6 reopened 20 EPSG:32643 vector layers, eight groups and two print layouts in a relocated complete checkout. Both layouts exported to PDF. |
| Interactive QGIS desktop review | Completed but not independently verified | The offscreen QGIS application verified loading and layout export. The interactive canvas was not exercised. During classroom preparation, open the supplied QGZ and toggle the access and sensitivity groups. |
| Academic report, presentation, viva, demonstration | Completed and verified | The draft report covers the implementation, formulas, sources, findings and limits. It includes institution and team placeholders. The 15-slide outline uses real figures and includes speaker notes. The team should supply the institution-specific details before submission. |

## Commands, output and versions

The final Python environment was installed from `requirements.txt` with optional `ipykernel` and `nbconvert` for notebook execution and export. Python 3.12.14, OSMnx 2.1.2, GeoPandas 1.2.1, Shapely 2.2.0, NetworkX 3.7, Pandas 3.1.2, Rasterio 1.5.2 and Matplotlib 3.11.2 were used. `pip check` reported no broken requirements.

```bash
python -m pip install -r requirements.txt
python -m pip check
python -m pytest -q
python -m scripts.reproduce_project --output-root /tmp/metro-final-completion-repro
QT_QPA_PLATFORM=offscreen /usr/bin/python3 qgis/build_project.py
```

The offline run produced the raw T1 preparation under `source_preparation/`, curated T1 data under `data/processed`, and T2–T4 outputs under `data/results` and `outputs`. Recreated binary container hashes can differ because of metadata and write ordering. Geometry, graph costs, numeric results and map pixels are the comparison basis. Independent checks matched all combined and station coverage rows within $10^{-6}$ people and all 19 final PNGs pixel for pixel.

[Academic report](final_academic_report.md) · [Presentation outline](final_presentation_outline.md) · [Demo and manual Colab steps](project_demo_guide.md) · [Halasuru field audit](halasuru_connector_review.md) · [Published analysis tables](../data/results/final_analysis/)

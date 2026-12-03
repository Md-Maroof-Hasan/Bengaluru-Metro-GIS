# Project demonstration guide

## Before the demonstration

Use a complete checkout so the QGIS project can resolve its relative layer paths. Open the executed master notebook or download the offline HTML and open it in a browser. Preload the report so the demonstration can continue without a live runtime. Run the offline reproduction in a fresh destination if time allows.

```bash
python -m pip install -r requirements.txt
python -m pytest -q
python -m scripts.reproduce_project --output-root ./demo-run
```

## Eight-minute walkthrough

1. **Study area and inputs.** Open the study map and identify the three Purple Line stations, nine gates and 2 km station buffers. Explain the GHS-POP projection and EPSG:32643.
2. **Master notebook.** Start at the catalogue and show that the routing and evaluation functions rebuild the displayed outputs. The default uses validated repository inputs. Turning on `REBUILD_ALL` also reruns upstream steps.
3. **Walking versus straight-line.** Show the mapped gate, reachable edges and the corresponding entrance buffers. Explain inbound routing and circuity from one example.
4. **Population.** Show the clipped raster cell and its representative point. Compare the 23.61% and 41.98% baseline walking results with matched straight-line coverage.
5. **Agreement.** Show one cell-based and one population-weighted matrix. Describe the unknown-link group and explain which estimates the denominator includes.
6. **Sensitivity.** Show Halasuru scenarios A and B and the 500–2,000 m boundary test. Explain the effect on graph reachability and the separate threshold results.
7. **QGIS.** Open `qgis/Bengaluru_Metro_Accessibility.qgz`. Toggle the network and population agreement groups. Open the Halasuru layout under **Project → Layouts** and identify both endpoints. The print layout has a legend, metric scale and north marker.
8. **Conclusion.** Present the methodological result and the field work needed to establish current gate access. Use the priority sites as examples for follow-up. [Halasuru field checklist](halasuru_connector_review.md)

## Exact manual Colab check

1. Open the chosen notebook using its **Open in Colab** link in the repository README.
2. If Colab prompts for Google sign-in when you connect or run, sign in on the Colab page and return to that notebook.
3. Select **Runtime → Disconnect and delete runtime** only if you need a clean test and your current Colab session has no work to keep. Reconnect using the default Python CPU runtime.
4. Click **Runtime → Run all**. Review Colab’s GitHub-notebook warning if shown and continue only if you trust the project. The setup cell checks out the completed project and installs the declared packages. No API keys, Drive mount or data uploads are needed.
5. Wait for the last cell. Confirm the overview map, coverage and agreement tables, and sensitivity figures display without an error. On the master notebook, verify the 23.61% and 41.98% baseline walking percentages and the boundary sensitivity table.
6. To verify the full replay inside the master notebook, set `REBUILD_ALL = True` near the top and use **Runtime → Run all** again. Save results under your own copy if required for assessment.

[Notebook links](../README.md#notebooks-and-google-colab) · [QGIS instructions](../qgis/README.md)

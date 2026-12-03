# Integrated QGIS project

Open `Bengaluru_Metro_Accessibility.qgz` from this folder in a **complete repository checkout**. Use QGIS 3.40 or newer. It references the handoff GeoPackages and final review layers through relative paths. Keep the `qgis/` and `data/` directories in the same repository layout.

The project has 20 layers across eight groups and two printable layouts. Use **Project → Layouts** to open **Study area and mapped metro gates** or **Halasuru provisional connector evidence**. The latter uses the gate endpoints and archived features in the Sensitivity analysis group. The project opens with the study boundary, walking edges, stations and gates. Use the grouped buffers and reachable road layers for method comparisons. Enable one of the classified population layers at a time. Select cells to examine counts, candidate links and accessibility classes. The final review GeoPackage contains separate gap polygons, provisional connector lines and high-detour route examples. The gaps group initially filters to 800 m. Remove or change the layer filter to inspect 1,200 m. Population-cell geometry is a display unit for estimates.

Rebuild after regenerating the final results, using the Python interpreter that exposes PyQGIS:

```bash
QT_QPA_PLATFORM=offscreen /usr/bin/python3 qgis/build_project.py
```

The build script saves the layout and reopens it through QGIS to verify the paths, CRS and provider layers. Set `METRO_QGIS_LAYOUT_EXPORT` to a new directory when running the build script to export both layouts as PDFs. For presentation figures at 300 DPI, use the generated map plates. [Final maps](../outputs/final_analysis/maps/) · [Field review limits](../documentation/final_project_limitations.md)

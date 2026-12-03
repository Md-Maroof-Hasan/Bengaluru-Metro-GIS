"""Generate and reopen the relative-path integrated project using PyQGIS."""

import os
from pathlib import Path

from qgis.core import (
    Qgis, QgsApplication, QgsCategorizedSymbolRenderer, QgsCoordinateReferenceSystem,
    QgsLayoutExporter, QgsLayoutItemLabel, QgsLayoutItemLegend, QgsLayoutItemMap, QgsLayoutItemPage, QgsLayoutItemScaleBar,
    QgsLayoutPoint, QgsLayoutSize, QgsPrintLayout, QgsProject, QgsReferencedRectangle,
    QgsPalLayerSettings, QgsRendererCategory, QgsSymbol, QgsTextBufferSettings, QgsTextFormat,
    QgsVectorLayer, QgsVectorLayerSimpleLabeling,
)
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor, QFont

ROOT = Path(__file__).resolve().parents[1]

LAYERS = {
    "Study area": [("T1 study area (2 km station buffers)", "p/study_area.gpkg", "study_area")],
    "Metro infrastructure": [
        ("Purple Line stations", "p/metro_stations.gpkg", "metro_stations"),
        ("Mapped entrances", "p/metro_entrances_linked.gpkg", "metro_entrances"),
    ],
    "Pedestrian network": [
        ("Directed walking edges", "p/walking_network_snapped.gpkg", "walking_edges"),
        ("Walking nodes", "p/walking_network_snapped.gpkg", "walking_nodes"),
    ],
    "Euclidean accessibility": [
        (f"Combined entrance buffer {t:,} m", f"r/buffers_{t}m.gpkg", "combined_buffer") for t in (800, 1200)
    ],
    "Network accessibility": [
        (f"Reachable roads {t:,} m", f"r/reachable_roads_{t}m.gpkg", "reachable_roads") for t in (800, 1200)
    ],
    "Population": [
        ("Clipped population cell footprints", "r/population/population_grid.gpkg", "study_cell_portions"),
        ("Representative population origins", "r/population/population_origins.gpkg", "population_origins"),
        *((f"Population agreement {t:,} m", f"r/population/population_accessibility_{t}m.gpkg",
           f"population_accessibility_{t}m") for t in (800, 1200)),
    ],
    "Accessibility gaps": [
        ("Potential gaps at 800 m", "r/final_analysis/final_review.gpkg", "accessibility_gaps"),
    ],
    "Sensitivity analysis": [
        ("Modelled pedestrian connectors", "r/final_analysis/final_review.gpkg", "provisional_connectors"),
        ("800 m cells dependent on connectors", "r/final_analysis/final_review.gpkg", "accessibility_gaps"),
        ("High-detour route examples", "r/final_analysis/final_review.gpkg", "high_detour_routes"),
        ("Halasuru endpoint coordinates", "r/final_analysis/geographic_audit.gpkg", "halasuru_endpoints"),
        ("Halasuru archived sidewalk and rail", "r/final_analysis/geographic_audit.gpkg", "halasuru_osm_evidence"),
        ("Halasuru provisional connector", "r/final_analysis/geographic_audit.gpkg", "halasuru_connector"),
    ],
}


def categories(layer, field, colors):
    values = []
    for category, color in colors.items():
        symbol = QgsSymbol.defaultSymbol(layer.geometryType())
        symbol.setColor(QColor(color))
        values.append(QgsRendererCategory(category, symbol, category.replace("_", " ").capitalize()))
    layer.setRenderer(QgsCategorizedSymbolRenderer(field, values))


def add_print_layout(project, title, extent, layers, scale_m, note):
    layout = QgsPrintLayout(project)
    layout.initializeDefaults()
    layout.setName(title)
    layout.pageCollection().page(0).setPageSize("A4", QgsLayoutItemPage.Landscape)

    def label(text, x, y, size, width=None):
        item = QgsLayoutItemLabel(layout)
        item.setText(text)
        item.setFont(QFont("Sans Serif", size))
        layout.addLayoutItem(item)
        item.adjustSizeToText()
        if width:
            item.attemptResize(QgsLayoutSize(width, 13))
        item.attemptMove(QgsLayoutPoint(x, y))

    label(title, 10, 5, 20, width=275)
    label(note, 10, 190, 9)
    label("EPSG:32643 · © OpenStreetMap contributors · 27 November 2026 snapshot", 10, 197, 8)
    frame = QgsLayoutItemMap(layout)
    layout.addLayoutItem(frame)
    frame.attemptMove(QgsLayoutPoint(10, 20))
    frame.attemptResize(QgsLayoutSize(192, 165))
    frame.setCrs(project.crs())
    frame.setLayers(layers)
    frame.setKeepLayerSet(True)
    frame.zoomToExtent(extent)
    frame.setFrameEnabled(True)
    # Place the north marker after the map so its frame does not cover the label.
    label("↑ N", 191, 23, 13)
    key = QgsLayoutItemLegend(layout)
    key.setTitle("Map layers")
    key.setAutoUpdateModel(False)
    collection = key.model().rootGroup()
    collection.removeAllChildren()
    for layer in layers:
        collection.addLayer(layer)
    layout.addLayoutItem(key)
    key.attemptMove(QgsLayoutPoint(211, 30))
    scale = QgsLayoutItemScaleBar(layout)
    scale.setStyle("Single Box")
    scale.setLinkedMap(frame)
    scale.setUnits(Qgis.DistanceUnit.Meters)
    scale.setUnitsPerSegment(scale_m)
    scale.setNumberOfSegments(2)
    scale.setNumberOfSegmentsLeft(0)
    scale.setUnitLabel("m")
    layout.addLayoutItem(scale)
    scale.attemptMove(QgsLayoutPoint(211, 146))
    project.layoutManager().addLayout(layout)
    return layout


def main():
    os.environ.setdefault("OGR_SQLITE_JOURNAL", "DELETE")
    app = QgsApplication([], False)
    app.initQgis()
    project = QgsProject.instance()
    project.setTitle("Bengaluru Metro • Final integrated accessibility study")
    project.setCrs(QgsCoordinateReferenceSystem("EPSG:32643"))
    project.setFilePathStorage(Qgis.FilePathType.Relative)
    location = ROOT / "qgis/Bengaluru_Metro_Accessibility.qgz"
    project.setFileName(str(location))
    area = None
    by_name = {}
    active = {"T1 study area (2 km station buffers)", "Purple Line stations", "Mapped entrances", "Directed walking edges"}
    for group_name, items in LAYERS.items():
        group = project.layerTreeRoot().addGroup(group_name)
        group.setExpanded(group_name in {"Study area", "Metro infrastructure"})
        for label, key, name in items:
            base, path = key.split("/", 1)
            folder = ROOT / "data" / ("processed" if base == "p" else "results")
            layer = QgsVectorLayer(f"{folder / path}|layername={name}", label, "ogr")
            if not layer.isValid() or layer.crs().authid() != "EPSG:32643":
                raise RuntimeError(f"Could not open metric QGIS layer {label}.")
            if label in active and name == "study_area":
                area = layer.extent()
                area.scale(1.07)
                symbol = layer.renderer().symbol().symbolLayer(0)
                symbol.setBrushStyle(Qt.NoBrush)
                symbol.setStrokeColor(QColor("#304659"))
            elif name == "walking_edges":
                layer.renderer().symbol().setColor(QColor("#8595a1"))
                layer.renderer().symbol().setWidth(.16)
            elif name in {"provisional_connectors", "halasuru_connector"}:
                layer.renderer().symbol().setColor(QColor("#ac3d53"))
                layer.renderer().symbol().setWidth(.9)
            elif name == "halasuru_osm_evidence":
                categories(layer, "kind", {"railway": "#b88923", "sidewalk": "#187962", "barrier": "#ae3952"})
            elif name == "metro_stations":
                layer.renderer().symbol().setColor(QColor("#543c74"))
                layer.renderer().symbol().setSize(3.5)
                labels = QgsPalLayerSettings()
                labels.fieldName = "station_name"
                text = QgsTextFormat()
                text.setFont(QFont("Sans Serif"))
                text.setSize(9)
                text.setColor(QColor("#382c56"))
                halo = QgsTextBufferSettings()
                halo.setEnabled(True)
                halo.setSize(0.8)
                halo.setColor(QColor("white"))
                text.setBuffer(halo)
                labels.setFormat(text)
                layer.setLabeling(QgsVectorLayerSimpleLabeling(labels))
                layer.setLabelsEnabled(True)
            elif name in {"metro_entrances", "halasuru_endpoints"}:
                layer.renderer().symbol().setColor(QColor("#c55b3f"))
                layer.renderer().symbol().setSize(2.6)
            elif label.startswith("Population agreement"):
                categories(layer, "accessibility_class", {
                    "both": "#137d73", "euclidean_only": "#ebaa51", "network_only": "#8755a4",
                    "neither": "#d6dfe6", "network_link_unknown": "#ca6271", "unknown_population": "#857d7d",
                })
            elif name == "accessibility_gaps":
                if label.startswith("800 m cells"):
                    layer.setSubsetString('"threshold_m" = 800 AND "gap" = \'connector_dependent\'')
                else:
                    layer.setSubsetString('"threshold_m" = 800')
                categories(layer, "gap", {"euclidean_only": "#df983c", "disconnected_component": "#594ba2",
                                          "failed_network_link": "#c45164", "reachable_beyond_threshold": "#a3b4bc",
                                          "connector_dependent": "#137d73", "network_only_review": "#ba78ca"})
            by_name[label] = layer
            project.addMapLayer(layer, False)
            group.addLayer(layer).setItemVisibilityChecked(label in active)
    project.viewSettings().setDefaultViewExtent(QgsReferencedRectangle(area, project.crs()))
    overview = ["Purple Line stations", "Mapped entrances", "T1 study area (2 km station buffers)", "Directed walking edges"]
    add_print_layout(project, "Study area and mapped metro gates", area, [by_name[name] for name in overview], 500,
                     "Three Purple Line stations · mapped gates and directed pedestrian network")
    close = ["Halasuru endpoint coordinates", "Halasuru provisional connector",
             "Halasuru archived sidewalk and rail", "Directed walking edges"]
    extent = by_name[close[0]].extent()
    extent.grow(65)
    add_print_layout(project, "Halasuru provisional connector evidence", extent,
                     [by_name[name] for name in close], 25,
                     "The mapped gate and sidewalk are 5.74 m apart. Current physical access is unverified.")
    if not project.write():
        raise RuntimeError("The QGIS project could not be saved.")
    project.clear()
    if not project.read(str(location)) or not all(layer.isValid() for layer in project.mapLayers().values()):
        raise RuntimeError("The QGIS project could not be reopened with all sources.")
    layouts = project.layoutManager().printLayouts()
    if len(layouts) != 2:
        raise RuntimeError("Both print layouts must survive reopening.")
    directory = os.environ.get("METRO_QGIS_LAYOUT_EXPORT")
    if directory:
        Path(directory).mkdir(parents=True, exist_ok=True)
        for layout in layouts:
            target = Path(directory) / (layout.name().lower().replace(" ", "_") + ".pdf")
            if QgsLayoutExporter(layout).exportToPdf(str(target), QgsLayoutExporter.PdfExportSettings()) != QgsLayoutExporter.Success:
                raise RuntimeError(f"Could not export {target}.")
    print(f"Reopened {location.name}: {len(project.mapLayers())} valid layers, {len(LAYERS)} groups, {len(layouts)} print layouts.")
    project.clear()


if __name__ == "__main__":
    main()

"""Generate and reopen the relative-path integrated project using PyQGIS."""

import os
from pathlib import Path

from qgis.core import (
    Qgis, QgsApplication, QgsCategorizedSymbolRenderer, QgsCoordinateReferenceSystem,
    QgsProject, QgsReferencedRectangle, QgsRendererCategory, QgsSymbol, QgsVectorLayer,
)
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor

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
    ],
}


def categories(layer, field, colors):
    values = []
    for category, color in colors.items():
        symbol = QgsSymbol.defaultSymbol(layer.geometryType())
        symbol.setColor(QColor(color))
        values.append(QgsRendererCategory(category, symbol, category.replace("_", " ").capitalize()))
    layer.setRenderer(QgsCategorizedSymbolRenderer(field, values))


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
            elif name == "provisional_connectors":
                layer.renderer().symbol().setColor(QColor("#ac3d53"))
                layer.renderer().symbol().setWidth(.9)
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
            project.addMapLayer(layer, False)
            group.addLayer(layer).setItemVisibilityChecked(label in active)
    project.viewSettings().setDefaultViewExtent(QgsReferencedRectangle(area, project.crs()))
    if not project.write():
        raise RuntimeError("The QGIS project could not be saved.")
    project.clear()
    if not project.read(str(location)) or not all(layer.isValid() for layer in project.mapLayers().values()):
        raise RuntimeError("The QGIS project could not be reopened with all sources.")
    print(f"Reopened {location.name} with {len(project.mapLayers())} valid layers across {len(LAYERS)} groups.")
    project.clear()


if __name__ == "__main__":
    main()

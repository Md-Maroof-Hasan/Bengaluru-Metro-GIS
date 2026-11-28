"""Spatial checks and a CSV log of counts, source details and review items."""

from dataclasses import dataclass, field
from pathlib import Path

import geopandas as gpd
import pandas as pd
from pyproj import CRS
from shapely import STRtree

GEOGRAPHIC_CRS = "EPSG:4326"
PROJECTED_CRS = "EPSG:32643"
REPORT_COLUMNS = ("run_utc", "severity", "check", "feature_id", "value", "details")


@dataclass
class QualityReport:
    run_utc: str
    rows: list[dict] = field(default_factory=list)

    def add(self, severity, check, feature_id="", value="", details=""):
        self.rows.append(dict(zip(REPORT_COLUMNS, (
            self.run_utc, severity, check, feature_id, value, details,
        ))))

    def write(self, path: Path):
        pd.DataFrame(self.rows, columns=REPORT_COLUMNS).to_csv(path, index=False)


def frame(records, fields, crs=PROJECTED_CRS):
    """Keep the same attribute and geometry schema even with zero records."""
    data = pd.DataFrame(records, columns=[*fields, "geometry"]).astype(fields)
    return gpd.GeoDataFrame(data, geometry="geometry", crs=crs)


def source_crs(value, layer):
    if value is None:
        raise ValueError(f"{layer} has no CRS. Supply a correctly georeferenced dataset.")
    crs = CRS.from_user_input(value)
    if not (crs.is_geographic or crs.is_projected):
        raise ValueError(f"{layer} has an unsupported horizontal CRS ({crs.name}).")
    return crs


def require_projected(layer, label):
    if not source_crs(layer.crs, label).equals(CRS(PROJECTED_CRS)):
        raise ValueError(f"{label} must be transformed to {PROJECTED_CRS} for metre checks.")


def valid_geometry(geometry, types):
    return (
        geometry is not None and not geometry.is_empty and geometry.is_valid
        and geometry.geom_type in types
    )


def validate_layer(layer, name, types):
    require_projected(layer, name)
    invalid_count = sum(not valid_geometry(geometry, types) for geometry in layer.geometry)
    if invalid_count:
        raise ValueError(f"{name} contains {invalid_count} invalid or unexpected geometries.")


def check_entrance_distances(entrances, edges, limit_m, report):
    require_projected(entrances, "Entrances")
    if entrances.empty:
        return
    if edges is None:
        eligible = entrances.iloc[:0]
    else:
        require_projected(edges, "Walking edges")
        eligible = edges.loc[edges["surface_match"]].reset_index(drop=True)
    tree = STRtree(eligible.geometry.to_numpy())
    for index, entrance in entrances.iterrows():
        matches, distances = tree.query_nearest(entrance.geometry, return_distance=True)
        if not len(matches):
            entrances.at[index, "network_check"] = "unavailable"
            report.add("review", "entrance_network_unavailable", entrance.entrance_id,
                       details="No eligible surface walking edge was available for the distance check.")
            continue
        position = min(matches, key=lambda item: eligible.iloc[item].edge_id)
        edge = eligible.iloc[position]
        distance = float(distances[0])
        entrances.at[index, "nearest_edge_id"] = edge.edge_id
        entrances.at[index, "nearest_edge_m"] = round(distance, 2)
        entrances.at[index, "network_check"] = "review" if distance > limit_m else "within_threshold"
        if distance > limit_m:
            report.add("review", "entrance_far_from_network", entrance.entrance_id,
                       round(distance, 2),
                       f"Nearest eligible edge is {edge.edge_id}. Review access and grade in QGIS.")

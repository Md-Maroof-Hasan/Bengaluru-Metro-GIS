"""Calculate distinct area-weighted and representative-origin estimates."""

import geopandas as gpd
import numpy as np
import pandas as pd

from src.validation import validate_layer

from . import ALL_STATIONS, THRESHOLDS_M

PEOPLE_TOLERANCE = 1e-6
KNOWN_CATEGORIES = (
    "both", "euclidean_only", "network_only", "neither", "network_link_unknown",
)
CATEGORIES = (*KNOWN_CATEGORIES, "unknown_population")
GAP_TYPES = ("euclidean_only", "disconnected_component", "failed_network_link")


def load_buffer_zones(results_dir, station_ids):
    zones = {}
    for threshold in THRESHOLDS_M:
        source = results_dir / f"buffers_{threshold}m.gpkg"
        station_zones = gpd.read_file(source, layer="station_buffers")
        combined = gpd.read_file(source, layer="combined_buffer")
        for layer in (station_zones, combined):
            validate_layer(layer, str(source), {"Polygon", "MultiPolygon"})
            if not layer.threshold_m.eq(threshold).all():
                raise ValueError(f"Incorrect threshold in {source}.")
        if set(station_zones.station_id) != set(station_ids) or not station_zones.station_id.is_unique or len(combined) != 1:
            raise ValueError(f"{source} does not contain one zone per station and one combined union.")
        polygon = combined.geometry.iloc[0]
        union = station_zones.geometry.union_all()
        if polygon.symmetric_difference(union).area > 0.01:
            raise ValueError(f"The combined buffer in {source} disagrees with the station union.")
        zones[threshold] = {**station_zones.set_index("station_id").geometry.to_dict(), ALL_STATIONS: polygon}
    return zones


def area_weighted_population(study_cells, zone):
    """Intersect already clipped footprints and retain genuine missing values."""
    intersects = study_cells.geometry.intersection(zone).area
    share = (intersects / study_cells.study_area_m2).clip(0, 1)
    return study_cells.population_in_study_area * share


def classify_origins(rows, threshold):
    known = rows.population_status.eq("valid")
    euclidean = rows.straight_line_m.le(threshold)
    network = rows[f"covered_{threshold}m"].fillna(False).to_numpy(dtype=bool)
    categories = np.select(
        [~known, rows.mapping_status.ne("linked"), euclidean & network, euclidean, network],
        ["unknown_population", "network_link_unknown", "both", "euclidean_only", "network_only"],
        default="neither",
    )
    return pd.Series(categories, index=rows.index, name="accessibility_class")


def population_at(rows, mask):
    return float(rows.loc[mask, "population_in_study_area"].sum())


def percent(numerator, denominator):
    return 100 * numerator / denominator if denominator > 0 else None


def compare_coverage(study_cells, origins_by_scope, zones):
    total = float(study_cells.population_in_study_area.sum())
    records = []
    allocations = {}
    for threshold, polygons in zones.items():
        for station_id, rows in origins_by_scope.items():
            known = rows.population_status.eq("valid")
            area = area_weighted_population(study_cells, polygons[station_id])
            allocations[(station_id, threshold)] = area
            weight_area = float(area.sum())
            direct = population_at(rows, known & rows.straight_line_m.le(threshold))
            walking = population_at(rows, rows[f"covered_{threshold}m"].fillna(False))
            unlinked = population_at(rows, rows.mapping_status.eq("outside_link_limit"))
            unreachable = population_at(rows, rows.reachability_status.eq("linked_no_route"))
            beyond = population_at(rows, rows.estimated_total_walk_m.gt(threshold))
            if abs(total - (walking + unlinked + unreachable + beyond)) > PEOPLE_TOLERANCE:
                raise ValueError(f"Population status categories do not reconcile at {station_id}, {threshold} m.")
            categories = classify_origins(rows, threshold)
            record = {
                "station_id": station_id, "threshold_m": threshold, "known_study_population": total,
                "area_weighted_euclidean_population": weight_area,
                "matched_euclidean_population": direct, "network_population": walking,
                "area_weighted_euclidean_pct": percent(weight_area, total),
                "matched_euclidean_pct": percent(direct, total), "network_pct": percent(walking, total),
                "linked_no_route_population": unreachable, "unlinked_population": unlinked,
                "reachable_beyond_threshold_population": beyond,
                "network_only_cells": int(categories.eq("network_only").sum()),
                "unknown_population_cells": int(categories.eq("unknown_population").sum()),
            }
            for prefix, euclidean in (("area_weighted", weight_area), ("matched", direct)):
                difference = euclidean - walking
                record[f"{prefix}_difference_people"] = difference
                record[f"{prefix}_difference_pp"] = percent(difference, total)
                record[f"{prefix}_relative_reduction_pct"] = percent(difference, euclidean)
            for category in KNOWN_CATEGORIES:
                record[f"{category}_population"] = population_at(rows, categories.eq(category))
            if abs(sum(record[f"{c}_population"] for c in KNOWN_CATEGORIES) - total) > PEOPLE_TOLERANCE:
                raise ValueError("Matched comparison categories do not reconcile.")
            records.append(record)
    metrics = pd.DataFrame(records)
    validate_metrics(metrics)
    return metrics, allocations


def validate_metrics(metrics):
    fields = ("area_weighted_euclidean_population", "matched_euclidean_population", "network_population")
    for field in fields:
        if (metrics[field] > metrics.known_study_population + PEOPLE_TOLERANCE).any():
            raise ValueError(f"{field} exceeds known study-area population.")
        for _, group in metrics.groupby("station_id"):
            if (group.sort_values("threshold_m")[field].diff().dropna() < -PEOPLE_TOLERANCE).any():
                raise ValueError(f"{field} decreased as distance threshold increased.")
        for _, group in metrics.groupby("threshold_m"):
            combined = group.loc[group.station_id.eq(ALL_STATIONS), field].item()
            if (group[field] > combined + PEOPLE_TOLERANCE).any():
                raise ValueError(f"A station's {field} exceeds the combined value.")


def classified_cells(study_cells, all_origins, threshold, allocation, entrance_components):
    cells = study_cells.merge(
        all_origins[["node_id", "component_id", "origin_snap_offset_m", "network_distance_m",
                     "estimated_total_walk_m", "nearest_station_id", "nearest_entrance_id", "mapping_status",
                     "reachability_status", "straight_line_m", f"covered_{threshold}m"]],
        left_on="cell_id", right_index=True, validate="one_to_one",
    )
    cells["threshold_m"] = threshold
    cells["accessibility_class"] = cells.cell_id.map(classify_origins(all_origins, threshold))
    cells["area_weighted_euclidean_population"] = allocation
    known_positive = cells.population_in_study_area.gt(0)
    quartile = cells.loc[known_positive, "population_in_study_area"].quantile(0.75)
    cells["high_population_priority"] = known_positive & cells.population_in_study_area.ge(quartile)
    disconnected = (
        cells.reachability_status.eq("linked_no_route") & ~cells.component_id.isin(entrance_components)
    )
    cells["gap_type"] = np.select(
        [cells.mapping_status.eq("outside_link_limit"), disconnected, cells.accessibility_class.eq("euclidean_only")],
        ["failed_network_link", "disconnected_component", "euclidean_only"], default="",
    )
    return cells, quartile


def gap_summary(cells_by_threshold):
    records = []
    for threshold, cells in cells_by_threshold.items():
        for gap in GAP_TYPES:
            features = cells.loc[cells.gap_type.eq(gap) & cells.population_in_study_area.gt(0)]
            high = features.loc[features.high_population_priority]
            records.append({
                "threshold_m": threshold, "gap_type": gap, "positive_population_cells": len(features),
                "estimated_population": float(features.population_in_study_area.sum()),
                "priority_cells": len(high), "priority_population": float(high.population_in_study_area.sum()),
            })
    return pd.DataFrame(records)

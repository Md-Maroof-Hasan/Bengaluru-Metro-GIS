"""Produce the final analytical tables, GIS layers and publication figures."""

import argparse
from importlib.metadata import version
import json
from pathlib import Path
import sqlite3
import sys

import geopandas as gpd
import pandas as pd

from src.population import ALL_STATIONS, THRESHOLDS_M

from . import ROOT, UPSTREAM
from .accessibility_agreement import classify, percent, population_coverage
from .data_quality import WEIGHT, dataset_and_quality, load_inputs
from .network_analysis import circuity_analysis, network_summary, walking_summary
from .sensitivity_analysis import nearest_edge_experiment, scenario_table
from .validation import validate_integration


def gaps_and_station_tables(inputs, coverage, affected, connectors, roads, stats, circuity):
    study = inputs.study
    cells = inputs.layers["clipped population cells"].set_index("cell_id")
    combined = inputs.combined.reindex(cells.index)
    origin_points = inputs.layers["representative population origins"].set_index("cell_id")
    gates = set(study.entrances.component_id)
    summaries, layers, stations = [], [], []
    for threshold in THRESHOLDS_M:
        classes = classify(combined, threshold)
        selected = {
            "euclidean_only": classes.eq("euclidean_only"),
            "disconnected_component": combined.component_id.notna() & ~combined.component_id.isin(gates),
            "failed_network_link": classes.eq("network_link_unknown"),
            "reachable_beyond_threshold": combined.estimated_total_walk_m.gt(threshold),
            "connector_dependent": affected[threshold].reindex(cells.index),
            "network_only_review": classes.eq("network_only"),
        }
        for label, mask in selected.items():
            weights = cells.loc[mask, WEIGHT]
            summaries.append({"threshold_m": threshold, "gap": label, "cells": int(mask.sum()),
                              "positive_cells": int(weights.gt(0).sum()), "estimated_people": float(weights.sum())})
            layer = cells.loc[mask & cells[WEIGHT].gt(0), [WEIGHT, "geometry"]].join(combined[
                ["straight_line_m", "estimated_total_walk_m", "origin_snap_offset_m", "component_id"]
            ]).assign(threshold_m=threshold, gap=label)
            layer["closest_station_id"] = pd.DataFrame({
                s: rows.set_index("cell_id").straight_line_m
                for s, rows in inputs.origins.loc[inputs.origins.station_id.ne(ALL_STATIONS)].groupby("station_id")
            }).loc[layer.index].idxmin(axis=1)
            layer["uncertainty"] = layer.gap.map({
                "euclidean_only": "Review detours, existing crossings and boundary clipping",
                "disconnected_component": "Review OSM component breaks and potential barriers",
                "failed_network_link": "Closest eligible node exceeds cap; verify route to a mapped road",
                "reachable_beyond_threshold": "Graph route exceeds threshold under fixed assumptions",
                "connector_dependent": "Route classification depends on provisional arcs; check gate access",
                "network_only_review": "Review rounding, CRS and edge or gate geometry",
            })
            layer["origin_easting"] = origin_points.loc[layer.index].geometry.x
            layer["origin_northing"] = origin_points.loc[layer.index].geometry.y
            layers.append(layer.reset_index())
        for scope, rows in inputs.origins.loc[inputs.origins.station_id.ne(ALL_STATIONS)].groupby("station_id"):
            near = rows.straight_line_m.le(threshold) & rows.population_status.eq("valid")
            disconnected = rows.component_id.notna() & ~rows.component_id.isin(gates)
            stats_row = stats.loc[stats.station_id.eq(scope)].iloc[0]
            cohort = inputs.roads.loc[inputs.roads.station_id.eq(scope)]
            network = roads.loc[roads.station_id.eq(scope) & roads.threshold_m.eq(threshold)].iloc[0]
            extents = inputs.zones[threshold][scope].boundary
            counts = coverage.loc[coverage.station_id.eq(scope) & coverage.threshold_m.eq(threshold)].iloc[0].to_dict()
            stations.append({**counts, "station_name": study.stations.set_index("station_id").at[scope, "station_name"],
                             "entrances": len(study.entrance_nodes(scope)),
                             "provisional_connections": int(connectors.station_id.eq(scope).sum()),
                             "road_origin_median_walk_m_all_routable_sample": stats_row["median"],
                             "road_origin_median_walk_m_nearest_cohort": stats_row["median_nearest_straight_line_cohort_m"],
                             "road_origin_median_same_gate_circuity": circuity.loc[circuity.station_id.eq(scope), "median"].item(),
                             "road_origins_outside_gate_component": int((~cohort.component_id.isin(gates)).sum()),
                             "road_origins_cohort": len(cohort),
                             "reachable_road_length_m": network.reachable_road_length_m,
                             "within_direct_disconnected_population": float(rows.loc[near & disconnected, WEIGHT].sum()),
                             "within_direct_unlinked_population": float(rows.loc[near & rows.mapping_status.ne("linked"), WEIGHT].sum()),
                             "buffer_boundary_outside_study_m": extents.difference(study.boundary.geometry.union_all()).length})
    gap_layer = gpd.GeoDataFrame(pd.concat(layers, ignore_index=True), crs=cells.crs)
    top = gap_layer.sort_values([WEIGHT, "cell_id"], ascending=[False, True]).groupby(["threshold_m", "gap"]).head(3)
    return pd.DataFrame(summaries), gap_layer, top, pd.DataFrame(stations)


def analyze(root=ROOT):
    inputs = load_inputs(root)
    catalog, quality_checks, quality = dataset_and_quality(inputs)
    graph, components = network_summary(inputs)
    distance, roads, station_distances = walking_summary(inputs, graph["physical_road_length_m"])
    circuity, circuity_origins, detour_routes = circuity_analysis(inputs)
    coverage, matrices, evaluation = population_coverage(inputs)
    connectors, scenarios, link_settings, affected = scenario_table(inputs)
    linking = pd.concat([link_settings, nearest_edge_experiment(inputs)], ignore_index=True)
    gaps, gap_layer, sites, station = gaps_and_station_tables(
        inputs, coverage, affected, connectors, roads, distance, circuity,
    )
    station = station.merge(scenarios.loc[scenarios.scenario.eq("all removed"),
        ["station_id", "threshold_m", "network_population", "change_people"]].rename(
            columns={"network_population": "walking_population_no_connectors", "change_people": "connector_removal_change_people"}),
        on=["station_id", "threshold_m"], validate="one_to_one")
    checks, forward_checks = validate_integration(inputs, quality, quality_checks, coverage, matrices, scenarios, affected)
    return locals()


def write_results(report, destination):
    tables = {
        "dataset_summary": "catalog", "data_quality_summary": "quality_checks",
        "component_sizes": "components", "walking_distance_statistics": "distance",
        "reachable_road_coverage": "roads", "circuity_statistics": "circuity", "final_population_coverage": "coverage",
        "station_comparison": "station", "evaluation_metrics": "evaluation", "connector_sensitivity": "scenarios",
        "population_linking_sensitivity": "linking", "accessibility_gap_summary": "gaps",
        "validation_results": "checks", "forward_validation_examples": "forward_checks",
    }
    destination.mkdir(parents=True, exist_ok=True)
    for name, key in tables.items():
        report[key].to_csv(destination / f"{name}.csv", index=False, float_format="%.9f")
    pd.Series(report["graph"], name="value").rename_axis("metric").to_csv(destination / "network_statistics.csv")
    pd.Series(report["quality"], name="value").rename_axis("metric").to_csv(destination / "population_quality.csv")
    report["sites"].drop(columns="geometry").to_csv(destination / "priority_gap_sites.csv", index=False)
    for threshold, table in report["matrices"].items():
        table.to_csv(destination / f"agreement_categories_{threshold}m.csv")
        for field, prefix in (("cells", ""), ("people", "weighted_")):
            a, b, c, d = table[field].iloc[:4]
            pd.DataFrame([[a, b], [c, d]], index=["Euclidean accessible", "Euclidean outside"],
                         columns=["Network accessible", "Network outside"]).to_csv(
                             destination / f"{prefix}agreement_matrix_{threshold}m.csv")
    path = destination / "final_review.gpkg"
    for name, key in (("provisional_connectors", "connectors"), ("accessibility_gaps", "gap_layer"),
                      ("priority_gap_sites", "sites"), ("high_detour_routes", "detour_routes")):
        report[key].to_file(path, layer=name, driver="GPKG", engine="pyogrio")
    # Finalize a portable GeoPackage before QGIS opens several layers together.
    connection = sqlite3.connect(path)
    try:
        connection.execute("PRAGMA journal_mode=DELETE")
    finally:
        connection.close()
    known = report["quality"]["known_population"]
    combined = report["coverage"].loc[lambda d: d.station_id.eq(ALL_STATIONS)]
    summary = {
        "upstream_commit": UPSTREAM, "analysis_crs": report["inputs"].study.boundary.crs.to_string(),
        "study_area_km2": report["inputs"].study.boundary.geometry.union_all().area / 1e6,
        "population_source": report["inputs"].source, "population_quality": report["quality"],
        "graph": report["graph"], "combined_coverage": combined.to_dict(orient="records"),
        "input_sha256": report["inputs"].inherited["population"]["input_sha256"],
        "software": {name: version(name) for name in ("geopandas", "shapely", "networkx", "rasterio", "pandas")},
        "linkage_pct": percent(report["quality"]["linked_population"], known),
        "validation_checks": len(report["checks"]), "forward_route_scope_checks": len(report["forward_checks"]),
        "limitations": ["Computational checks use the same OSM snapshot.",
                        "Current pedestrian access and origin links require independent observation.",
                        "The separate geographic audit tests wider routing extents with population area and origin links fixed."],
    }
    (destination / "final_summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")


def main(argv=None):
    from .visualization import export_figures
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--results-dir", type=Path, default=ROOT / "data/results/final_analysis")
    parser.add_argument("--figures-dir", type=Path, default=ROOT / "outputs/final_analysis")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args(argv)
    try:
        if not args.overwrite and (any(args.results_dir.glob("*.csv")) or any(args.figures_dir.rglob("*.png"))):
            raise ValueError("Choose fresh output directories or explicitly use --overwrite.")
        report = analyze(args.root)
        write_results(report, args.results_dir)
        count = export_figures(report, args.figures_dir)
        print(report["coverage"].loc[lambda d: d.station_id.eq(ALL_STATIONS), [
            "threshold_m", "matched_euclidean_population", "network_population", "network_pct"]].to_string(index=False))
        print(f"{len(report['checks'])} integrated checks passed; {count} figures saved.")
    except (ValueError, OSError) as error:
        print(f"Final analysis failed. {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

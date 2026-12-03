"""Estimate population coverage for the existing three-station Metro handoff."""

import argparse
from importlib.metadata import version
import json
from pathlib import Path
import platform
import sys
from tempfile import TemporaryDirectory

import geopandas as gpd
import pandas as pd
import pyogrio
from rasterio.errors import RasterioError
import requests

from src.accessibility.load_network import load_study
from src.validation import validate_layer

from . import ALL_STATIONS, DEFAULT_LINK_LIMIT_M, DEFAULT_POPULATION_YEAR, LINK_LIMITS_M, PROJECT_ROOT, UPSTREAM_SHA
from .coverage_analysis import classified_cells, compare_coverage, gap_summary, load_buffer_zones, population_at
from .download_population import SOURCE_METADATA, acquire_population, sha256_file, source_metadata
from .link_population_network import direct_distances, network_distances, origin_distances, select_nearest_nodes
from .preprocess_population import COUNT, DENSITY, preprocess_population
from .sensitivity_analysis import sensitivity_analysis
from .visualization import render_maps

RESULT_FILES = (
    "population_grid.gpkg", "population_origins.gpkg", "population_accessibility_800m.gpkg",
    "population_accessibility_1200m.gpkg", "potential_accessibility_gaps.gpkg", "population_origin_distances.csv",
    "station_population_coverage.csv", "combined_population_coverage.csv", "population_linkage_summary.csv",
    "accessibility_gap_summary.csv", "sensitivity_analysis.csv", "population_run_summary.json",
)
MAP_FILES = (
    "population_distribution.png", "euclidean_population_coverage_800m.png", "euclidean_population_coverage_1200m.png",
    "network_population_coverage_800m.png", "network_population_coverage_1200m.png",
    "population_coverage_comparison.png", "potential_accessibility_gaps.png", "sensitivity_comparison.png",
)


def write_layer(frame, path, layer, geometry_type, source_label):
    types = {"Polygon", "MultiPolygon"} if geometry_type == "MultiPolygon" else {geometry_type}
    validate_layer(frame, layer, types)
    pyogrio.write_dataframe(
        frame, path, layer=layer, driver="GPKG", geometry_type=geometry_type,
        promote_to_multi=geometry_type == "MultiPolygon",
        layer_metadata={"population_source": source_label,
                        "review": "Modelled cell origins and unverified entrance and off-network connections."},
    )


def choose_raster(args):
    if args.population_raster is None:
        if args.population_units != COUNT:
            raise ValueError("The official GHS-POP option uses people_per_cell. Supply a local raster for density.")
        path = acquire_population(args.cache_dir, args.population_year, offline=args.offline)
        return path, source_metadata()
    path = Path(args.population_raster)
    metadata = {
        "product": "Caller-supplied population raster", "population_year": args.population_year,
        "units": args.population_units, "filename": path.name,
    }
    if sha256_file(path) == source_metadata()["subset"]["committed_tiff_sha256"]:
        metadata = source_metadata()
    return path, metadata


def validate_destination(args):
    if args.overwrite:
        return
    for directory, expected in ((args.results_dir, RESULT_FILES), (args.maps_dir, MAP_FILES)):
        present = [name for name in expected if (directory / name).exists()]
        if present:
            raise ValueError(f"Completed population outputs already exist under {directory}. "
                             "Choose fresh directories or explicitly use --overwrite.")


def linkage_summary(rows):
    return pd.DataFrame([{
        "status": status, "cells": int(rows.reachability_status.eq(status).sum()),
        "estimated_population": (None if status == "unknown_population"
                                 else population_at(rows, rows.reachability_status.eq(status))),
    } for status in ("reachable", "linked_no_route", "not_linked", "unknown_population")])


def input_hashes(args, raster):
    paths = {
        "processed/" + name: args.input_dir / name for name in (
            "study_area.gpkg", "metro_stations.gpkg", "metro_entrances_linked.gpkg",
            "walking_network_snapped.gpkg", "walking_network_snapped.graphml",
            "entrance_network_connectivity_snapped.csv", "entrance_station_review.csv",
        )
    }
    paths.update({"teammate2/" + name: args.teammate2_dir / name for name in ("buffers_800m.gpkg", "buffers_1200m.gpkg")})
    paths["population/" + raster.name] = raster
    return {key: sha256_file(path) for key, path in paths.items()}


def export_results(stage, map_stage, source_label, args, study, grid, by_scope, classified, metrics,
                   zones, sensitivity, summary):
    grids = stage / "population_grid.gpkg"
    write_layer(grid.footprints, grids, "population_grid", "MultiPolygon", source_label)
    write_layer(grid.study_cells, grids, "study_cell_portions", "MultiPolygon", source_label)
    rows = by_scope[ALL_STATIONS]
    origin_columns = list(rows.columns.difference(grid.origins.columns, sort=False))
    points = grid.origins.merge(rows[origin_columns], left_on="cell_id", right_index=True, validate="one_to_one")
    write_layer(points, stage / "population_origins.gpkg", "population_origins", "Point", source_label)
    for threshold, cells in classified.items():
        write_layer(cells, stage / f"population_accessibility_{threshold}m.gpkg",
                    f"population_accessibility_{threshold}m", "MultiPolygon", source_label)
    gaps = gpd.GeoDataFrame(pd.concat([
        cells.loc[cells.gap_type.ne("") & cells.population_in_study_area.gt(0)]
        for cells in classified.values()
    ], ignore_index=True), crs=grid.study_cells.crs)
    write_layer(gaps, stage / "potential_accessibility_gaps.gpkg", "potential_accessibility_gaps",
                "MultiPolygon", source_label)
    tables = {
        "population_origin_distances": pd.concat(by_scope.values()).reset_index(),
        "station_population_coverage": metrics.loc[metrics.station_id.ne(ALL_STATIONS)],
        "combined_population_coverage": metrics.loc[metrics.station_id.eq(ALL_STATIONS)],
        "population_linkage_summary": linkage_summary(rows),
        "accessibility_gap_summary": gap_summary(classified),
    }
    if sensitivity is not None:
        tables["sensitivity_analysis"] = sensitivity
    for name, table in tables.items():
        table.to_csv(stage / f"{name}.csv", index=False, float_format="%.8f")
    (stage / "population_run_summary.json").write_text(
        json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8",
    )
    render_maps(study, classified, zones, metrics, sensitivity, map_stage, source_label)


def run_analysis(args):
    validate_destination(args)
    raster, metadata = choose_raster(args)
    study = load_study(args.input_dir)
    zones = load_buffer_zones(args.teammate2_dir, study.stations.station_id)
    grid = preprocess_population(raster, study.boundary, args.population_year, args.population_units)
    candidates = select_nearest_nodes(grid.origins, study.graph, study.entrances.graph_node_id)
    nodes = candidates.candidate_node_id.dropna().unique()
    direct = direct_distances(grid.origins, study.entrances)
    network = network_distances(study.graph, study.entrances, nodes)
    by_scope = origin_distances(candidates, network, direct, args.max_link_m)
    metrics, allocated = compare_coverage(grid.study_cells, by_scope, zones)
    classified = {}
    quartile = None
    components = set(study.entrances.component_id)
    for threshold in zones:
        classified[threshold], quartile = classified_cells(
            grid.study_cells, by_scope[ALL_STATIONS], threshold, allocated[ALL_STATIONS, threshold], components,
        )
    sensitivity = None
    if args.sensitivity:
        sensitivity = sensitivity_analysis(
            study, candidates, network, direct, (*LINK_LIMITS_M, args.max_link_m),
        )
    rows = by_scope[ALL_STATIONS]
    source_label = f"{metadata['product']} · {args.population_year}"
    flagged = {
        str(threshold): cells.loc[cells.accessibility_class.eq("network_only"), "cell_id"].tolist()
        for threshold, cells in classified.items()
    }
    summary = {
        "upstream_commit": UPSTREAM_SHA, "analysis_crs": study.boundary.crs.to_string(),
        "population_source": metadata, "configuration": {
            "population_year": args.population_year, "population_units": args.population_units,
            "max_link_m": args.max_link_m, "thresholds_m": sorted(zones), "sensitivity": args.sensitivity,
            "link_limits_m": sorted(set((*LINK_LIMITS_M, args.max_link_m))) if args.sensitivity else [],
            "link_nodes": "Nearest positive OSM node incident to an eligible surface road, excluding entrance nodes",
            "population_weighting": "Uniform native-cell distribution. Walking uses a representative point of the clipped cell.",
        },
        "input_sha256": input_hashes(args, raster), "raster_quality": grid.quality,
        "stations": len(study.stations), "entrances": len(study.entrances),
        "network_nodes": len(study.graph), "directed_edges": study.graph.number_of_edges(),
        "manual_connector_edges": sum(tags.get("source") == "manual_snap" for _, _, tags in study.graph.edges(data=True)),
        "linked_population": population_at(rows, rows.mapping_status.eq("linked")),
        "unlinked_population": population_at(rows, rows.mapping_status.eq("outside_link_limit")),
        "linked_unreachable_population": population_at(rows, rows.reachability_status.eq("linked_no_route")),
        "priority_population_cutoff_people": None if pd.isna(quartile) else float(quartile),
        "network_only_cell_ids": flagged,
        "network_only_review": "Check node links and network cost against straight-line distance for the listed cells.",
        "warnings": [
            "Population origins are representative points, and links are assumed connections to the nearest eligible node.",
            "Current pedestrian access at the nine entrances and three provisional connectors is unverified.",
            "Off-network barriers were not assessed. The study network is clipped.",
            "Road-node sample percentages from Teammate 2 do not weight these population estimates.",
        ],
        "software_versions": {
            "python": platform.python_version(), **{name: version(name) for name in (
                "rasterio", "geopandas", "shapely", "pyproj", "osmnx", "networkx", "pandas", "pyogrio", "matplotlib",
            )},
        },
    }
    args.results_dir.mkdir(parents=True, exist_ok=True)
    args.maps_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.results_dir) as temp_results, TemporaryDirectory(dir=args.maps_dir) as temp_maps:
        stage, map_stage = Path(temp_results), Path(temp_maps)
        export_results(stage, map_stage, source_label, args, study, grid, by_scope, classified, metrics, zones,
                       sensitivity, summary)
        for temporary, destination in ((stage, args.results_dir), (map_stage, args.maps_dir)):
            for artifact in temporary.iterdir():
                artifact.replace(destination / artifact.name)
    if args.overwrite and not args.sensitivity:
        (args.results_dir / "sensitivity_analysis.csv").unlink(missing_ok=True)
        (args.maps_dir / "sensitivity_comparison.png").unlink(missing_ok=True)
    print(f"Known study-area population: {grid.quality['known_population']:,.2f} people, "
          f"{grid.quality['intersecting_cells']:,} cells.")
    print(f"Linked population: {summary['linked_population']:,.2f}. Unlinked: {summary['unlinked_population']:,.2f}.")
    for row in metrics.loc[metrics.station_id.eq(ALL_STATIONS)].itertuples():
        print(f"{row.threshold_m:,} m: area-weighted straight-line {row.area_weighted_euclidean_population:,.2f}, "
              f"matched straight-line {row.matched_euclidean_population:,.2f}, walking {row.network_population:,.2f}.")
    if any(flagged.values()):
        print("Review network-only modelled cells in population_run_summary.json.")
    print(f"Results: {args.results_dir}\nMaps: {args.maps_dir}")
    return summary


def options(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--population-raster", type=Path)
    parser.add_argument("--population-units", choices=[COUNT, DENSITY], default=COUNT)
    parser.add_argument("--population-year", type=int, default=DEFAULT_POPULATION_YEAR)
    parser.add_argument("--cache-dir", type=Path, default=SOURCE_METADATA.parent)
    parser.add_argument("--input-dir", type=Path, default=PROJECT_ROOT / "data/processed")
    parser.add_argument("--teammate2-dir", type=Path, default=PROJECT_ROOT / "data/results")
    parser.add_argument("--results-dir", type=Path, default=PROJECT_ROOT / "data/results/population")
    parser.add_argument("--maps-dir", type=Path, default=PROJECT_ROOT / "outputs/population")
    parser.add_argument("--max-link-m", type=float, default=DEFAULT_LINK_LIMIT_M)
    parser.add_argument("--sensitivity", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args(argv)


def main(argv=None):
    try:
        run_analysis(options(argv))
    except (OSError, ValueError, RasterioError, pyogrio.errors.DataSourceError,
            pyogrio.errors.DataLayerError, requests.RequestException) as error:
        print(f"Population analysis failed. {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

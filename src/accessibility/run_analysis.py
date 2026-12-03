"""Run Teammate 2's offline accessibility analysis."""

import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import geopandas as gpd
import pandas as pd
import pyogrio

from src.validation import PROJECTED_CRS, validate_layer

from . import MANUAL_CONNECTOR_SOURCE, REVIEW_NOTE, THRESHOLDS_M
from .buffers import entrance_buffers
from .comparison import compare_origins, summarize_comparison
from .load_network import load_study
from .service_areas import directed_geometries, reachable_nodes, reachable_segments, unique_road_length
from .shortest_paths import distances_to_entrances
from .visualization import make_maps

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def write_layer(data, path, name, kind):
    allowed = {"MultiPolygon": {"Polygon", "MultiPolygon"}}.get(kind, {kind})
    validate_layer(data, name, allowed)
    layer = data.assign(entrance_links="provisional", connector_access="unverified")
    pyogrio.write_dataframe(
        layer, path, layer=name, driver="GPKG", geometry_type=kind, promote_to_multi=kind == "MultiPolygon",
        layer_metadata={"review_note": REVIEW_NOTE, "distance_units": "metres"},
    )


def accessibility_layers(study):
    graph = study.graph
    geometries = list(directed_geometries(graph))
    road_parts = {threshold: [] for threshold in THRESHOLDS_M}
    node_parts, summary = [], []
    for station in study.stations.itertuples():
        distances = distances_to_entrances(
            graph, study.entrance_nodes(station.station_id), cutoff_m=max(THRESHOLDS_M)
        )
        for threshold in THRESHOLDS_M:
            roads = reachable_segments(geometries, distances, station.station_id, threshold)
            nodes = reachable_nodes(graph, distances, station.station_id, threshold)
            road_parts[threshold].append(roads)
            node_parts.append(nodes)
            summary.append({
                "station_id": station.station_id, "threshold_m": threshold, "reachable_nodes": len(nodes),
                "road_segments": len(roads), "partial_segments": int(roads.coverage_status.eq("partial").sum()),
                "unique_road_length_m": unique_road_length(roads),
            })
    roads_by_threshold = {
        threshold: gpd.GeoDataFrame(pd.concat(parts, ignore_index=True), crs=PROJECTED_CRS)
        for threshold, parts in road_parts.items()
    }
    nodes = gpd.GeoDataFrame(pd.concat(node_parts, ignore_index=True), crs=PROJECTED_CRS)
    for threshold, roads in roads_by_threshold.items():
        summary.append({
            "station_id": "all_stations", "threshold_m": threshold,
            "reachable_nodes": nodes.loc[nodes.threshold_m.eq(threshold), "node_id"].nunique(),
            "road_segments": None, "partial_segments": None,
            "unique_road_length_m": unique_road_length(roads),
        })
    return roads_by_threshold, nodes, pd.DataFrame(summary).astype({
        "road_segments": "Int64", "partial_segments": "Int64",
    })


def run_analysis(input_dir, results_dir, maps_dir, origin_grid_m=250):
    study = load_study(Path(input_dir))
    graph = study.graph
    print(f"Validated {len(study.stations)} stations, {len(study.entrances)} entrances, "
          f"{graph.number_of_nodes():,} nodes and {graph.number_of_edges():,} directed edges.", flush=True)
    print(REVIEW_NOTE, flush=True)

    buffers = {threshold: entrance_buffers(study.entrances, threshold) for threshold in THRESHOLDS_M}
    roads, nodes, service_summary = accessibility_layers(study)
    comparison, origins, routes = compare_origins(study, grid_m=origin_grid_m)
    statistics = summarize_comparison(comparison)
    warnings = study.entrances[[
        "entrance_id", "station_id", "verification_status", "manual_connector_added", "review_flag", "review_reason",
    ]]
    station_counts = study.entrances.groupby("station_id").size()
    station_metadata = study.stations.assign(entrance_count=study.stations.station_id.map(station_counts))
    summary = {
        "crs": PROJECTED_CRS, "distance_unit": "metres", "weight": "length_m", "thresholds_m": THRESHOLDS_M,
        "stations": len(study.stations), "entrances": len(study.entrances),
        "walking_nodes": graph.number_of_nodes(), "directed_edges": graph.number_of_edges(),
        "network_source": graph.graph.get("source"),
        "manual_connector_edges": sum(attrs.get("source") == MANUAL_CONNECTOR_SOURCE for _, _, attrs in graph.edges(data=True)),
        "origin_grid_m": origin_grid_m, "sample_origins": len(comparison), "sample_routes": len(routes),
        "unreachable_selected_entrance_origins": int(comparison.route_status.eq("unreachable").sum()),
        "unreachable_any_entrance_origins": int(comparison.nearest_walking_status.eq("unreachable").sum()),
        "alternate_only_origins": int((
            comparison.route_status.eq("unreachable") & comparison.nearest_walking_status.eq("reachable")
        ).sum()),
        "warnings": [REVIEW_NOTE, "Reachable roads are line features. The sampled origins are mapped road nodes."],
    }
    results_dir, maps_dir = Path(results_dir), Path(maps_dir)
    results_dir.mkdir(parents=True, exist_ok=True)
    maps_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=results_dir) as temp_data, TemporaryDirectory(dir=maps_dir) as temp_maps:
        stage, maps_stage = Path(temp_data), Path(temp_maps)
        for threshold, (station_zones, combined) in buffers.items():
            path = stage / f"buffers_{threshold}m.gpkg"
            write_layer(station_zones, path, "station_buffers", "MultiPolygon")
            write_layer(combined, path, "combined_buffer", "MultiPolygon")
            write_layer(roads[threshold], stage / f"reachable_roads_{threshold}m.gpkg", "reachable_roads", "LineString")
        write_layer(nodes, stage / "reachable_nodes.gpkg", "reachable_nodes", "Point")
        write_layer(station_metadata, stage / "station_accessibility.gpkg", "metro_stations", "Point")
        write_layer(routes, stage / "sample_routes.gpkg", "sample_routes", "LineString")
        write_layer(origins, stage / "sample_routes.gpkg", "sample_origins", "Point")
        for filename, table in (
            ("distance_comparison.csv", comparison), ("distance_summary.csv", statistics),
            ("service_area_summary.csv", service_summary), ("entrance_review.csv", warnings),
        ):
            table.assign(entrance_links="provisional", connector_access="unverified").to_csv(
                stage / filename, index=False, float_format="%.3f",
            )
        (stage / "run_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        make_maps(study, buffers, roads, routes, maps_stage)
        for source, destination in ((stage, results_dir), (maps_stage, maps_dir)):
            for artifact in source.iterdir():
                artifact.replace(destination / artifact.name)
    print(f"Exported {len(comparison)} origin comparisons and {len(routes)} sample routes. "
          f"{summary['unreachable_selected_entrance_origins']} lack a route to their closest straight-line "
          f"entrance and {summary['unreachable_any_entrance_origins']} lack a route to any selected entrance.",
          flush=True)
    print(f"GIS results and tables: {results_dir}\nMaps: {maps_dir}", flush=True)
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=PROJECT_ROOT / "data/processed")
    parser.add_argument("--results-dir", type=Path, default=PROJECT_ROOT / "data/results")
    parser.add_argument("--maps-dir", type=Path, default=PROJECT_ROOT / "outputs/accessibility")
    parser.add_argument("--origin-grid-m", type=int, default=250)
    args = parser.parse_args(argv)
    try:
        run_analysis(args.input_dir, args.results_dir, args.maps_dir, args.origin_grid_m)
    except (OSError, ValueError, pyogrio.errors.DataSourceError, pyogrio.errors.DataLayerError) as error:
        print(f"Accessibility analysis failed. {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

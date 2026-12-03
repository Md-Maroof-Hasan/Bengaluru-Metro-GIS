"""Reproduce the recorded T1 v2 curation in a new output directory."""

import argparse
from datetime import datetime, timezone
from math import isclose
from pathlib import Path
from shutil import copy2
import sys
from tempfile import TemporaryDirectory

import geopandas as gpd
import networkx as nx
import osmnx as ox
import pandas as pd
from shapely.geometry import LineString, Point
from shapely.ops import substring

from .prepare_data import preview_map, write_gpkg
from .validation import PROJECTED_CRS, QualityReport, validate_layer
from .walking_network import graph_layers, load_walk_graph, validate_manual_connectors

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TOLERANCE_M = 1e-7


def link_entrances(entrances, stations):
    """Replay the recorded nearest-station rule without promoting evidence status."""
    validate_layer(stations, "Station points", {"Point"})
    validate_layer(entrances, "Entrance points", {"Point"})
    for layer, key in ((stations, "station_id"), (entrances, "entrance_id")):
        if layer.empty or layer[key].isna().any() or not layer[key].is_unique:
            raise ValueError(f"{key} must contain unique nonempty IDs.")
    linked = entrances.copy()
    ordered = stations.set_index("station_id").sort_index()
    nearest = [ordered.geometry.distance(point).sort_values(kind="stable")
               for point in linked.geometry]
    linked["station_id"] = [result.index[0] for result in nearest]
    linked["distance_to_station_m"] = [round(result.iloc[0], 2) for result in nearest]
    linked["approx"] = ["yes" if result.iloc[0] > 150 else "no" for result in nearest]
    linked["station_match_method"] = "nearest_station"
    return linked


def insert_connector(graph, entrance, target, junction, expected_gap_m):
    """Split a planned two-way street at one shared point and attach the entrance."""
    u, v, key = target
    original = graph[u][v][key]
    line = original["geometry"]
    reverse_keys = [
        candidate for candidate, tags in graph[v][u].items()
        if tags["osmid"] == original["osmid"] and tags["geometry"].reverse().equals_exact(line, TOLERANCE_M)
    ] if graph.has_edge(v, u) else []
    if len(reverse_keys) != 1:
        raise ValueError(f"Expected one matching reverse street edge for {original['edge_id']}.")
    if graph.has_node(junction) or graph.has_node(int(entrance.source_id.removeprefix("node/"))):
        raise ValueError(f"Replay node ID already exists for {entrance.entrance_id}.")
    chainage = line.project(entrance.geometry)
    if not TOLERANCE_M < chainage < line.length - TOLERANCE_M:
        raise ValueError(f"{entrance.entrance_id} does not project to the street's interior.")
    front = substring(line, 0, chainage)
    rear = substring(line, chainage, line.length)
    junction_point = Point(front.coords[-1])
    connector = LineString([entrance.geometry, junction_point])
    if connector.length <= 0 or round(connector.length, 2) != expected_gap_m:
        raise ValueError(f"The measured gap for {entrance.entrance_id} differs from the replay plan.")

    gate_node = int(entrance.source_id.removeprefix("node/"))
    component = original["component_id"]
    graph.add_node(gate_node, x=entrance.geometry.x, y=entrance.geometry.y, source="OpenStreetMap",
                   railway="subway_entrance", component_id=component, entrance_id=entrance.entrance_id)
    graph.add_node(junction, x=junction_point.x, y=junction_point.y, source="manual_snap",
                   component_id=component, entrance_id=entrance.entrance_id)

    back_key = reverse_keys[0]
    opposite = graph[v][u][back_key]
    graph.remove_edge(u, v, key)
    graph.remove_edge(v, u, back_key)
    for tags, pieces in (
        (original, ((u, junction, front), (junction, v, rear))),
        (opposite, ((v, junction, rear.reverse()), (junction, u, front.reverse()))),
    ):
        for start, end, piece in pieces:
            graph.add_edge(start, end, key=0, **{
                **tags, "edge_id": f"{start}:{end}:0", "parent_edge_id": tags["edge_id"],
                "geometry": piece, "length_m": piece.length, "length": tags["length"] * piece.length / line.length,
            })

    for start, end, piece, backwards in (
        (gate_node, junction, connector, False), (junction, gate_node, connector.reverse(), True),
    ):
        graph.add_edge(start, end, key=0, geometry=piece, edge_id=f"{start}:{end}:0",
                       component_id=component, length=piece.length, length_m=piece.length,
                       source="manual_snap", entrance_id=entrance.entrance_id, oneway=False,
                       reversed=backwards, surface_match=False)
    return gate_node


def replay_network(baseline, entrances, original_roads, plan):
    if baseline.graph.get("crs") != PROJECTED_CRS or not isinstance(baseline, nx.MultiDiGraph):
        raise ValueError("The baseline must be a directed EPSG:32643 graph.")
    if not original_roads.edge_id.is_unique or not plan.entrance_id.is_unique:
        raise ValueError("The preserved road and snap plan IDs must be unique.")
    validate_layer(original_roads, "Baseline road geometries", {"LineString"})
    graph = baseline.copy()
    for _, _, tags in graph.edges(data=True):
        tags["source"] = "OpenStreetMap"
    indexed = original_roads.set_index("edge_id")
    gates = {row.entrance_id: row for row in entrances.itertuples()}
    manual = {}
    for number, row in enumerate(plan.sort_values(["gap_from_entrance_m", "entrance_id"]).itertuples(), start=1):
        gate, edge = gates[row.entrance_id], indexed.loc[row.largest_component_edge_id]
        if edge.component_id != row.largest_component_id:
            raise ValueError(f"Planned edge {edge.name} belongs to a different component.")
        nearest_m = original_roads.loc[original_roads.component_id.eq(edge.component_id)].geometry.distance(gate.geometry).min()
        if not isclose(edge.geometry.distance(gate.geometry), nearest_m, abs_tol=TOLERANCE_M):
            raise ValueError(f"Planned edge {edge.name} is no longer nearest in its component.")
        manual[row.entrance_id] = insert_connector(
            graph, gate, (int(edge.u), int(edge.v), int(edge.key)), -number, row.gap_from_entrance_m,
        )
    validate_manual_connectors(graph, manual)
    if nx.number_weakly_connected_components(graph) != nx.number_weakly_connected_components(baseline):
        raise ValueError("Replaying the planned snaps changed the network's component count.")
    graph.graph.update(
        manual_snap_links=len(manual),
        manual_snap_assumption="Provisional geometric connections requiring access and level review.",
    )
    return graph, manual


def connectivity_table(graph, roads, entrances, original_distances, manual):
    component_sizes = {}
    for group in nx.weakly_connected_components(graph):
        labels = {graph.nodes[n]["component_id"] for n in group}
        if len(labels) != 1 or labels & component_sizes.keys():
            raise ValueError("The output component labels disagree with the graph.")
        component_sizes[labels.pop()] = len(group)
    largest = max(component_sizes.values())
    records = []
    for gate in entrances.itertuples():
        node = int(gate.source_id.removeprefix("node/"))
        coordinate = graph.nodes[node]
        if gate.geometry.distance(Point(coordinate["x"], coordinate["y"])) > TOLERANCE_M:
            raise ValueError(f"Graph node {node} differs from {gate.entrance_id}.")
        distances = roads.geometry.distance(gate.geometry)
        near = roads.loc[distances <= distances.min() + 1e-8].sort_values("edge_id").iloc[0]
        records.append({
            "entrance_id": gate.entrance_id, "entrance_osm_id": gate.source_id, "station_id": gate.station_id,
            "graph_node_id": node, "is_graph_node": "yes", "component_id": coordinate["component_id"],
            "largest_component_nodes": largest,
            "off_largest_component": "no" if component_sizes[coordinate["component_id"]] == largest else "yes",
            "nearest_edge_id": near.edge_id, "nearest_edge_distance_m": round(distances.loc[near.name], 2),
            "original_nearest_edge_distance_m": original_distances.loc[gate.entrance_id],
            "manual_connector_added": "yes" if gate.entrance_id in manual else "no",
        })
    return pd.DataFrame(records)


def reproduce(project, target):
    if target.exists():
        raise ValueError(f"Replay output already exists. Choose a new directory ({target}).")
    baseline = project / "data/processed"
    stations = gpd.read_file(baseline / "metro_stations.gpkg", layer="metro_stations")
    raw_entrances = gpd.read_file(project / "data/original/metro_entrances.gpkg", layer="metro_entrances")
    area = gpd.read_file(baseline / "study_area.gpkg", layer="study_area")
    linked = link_entrances(raw_entrances, stations)
    roads = gpd.read_file(baseline / "walking_network.gpkg", layer="walking_edges")
    original_graph = load_walk_graph(baseline / "walking_network.graphml")
    plan = pd.read_csv(baseline / "entrance_gaps.csv")
    distances = pd.read_csv(baseline / "entrance_network_connectivity.csv").set_index(
        "entrance_id"
    )["nearest_edge_distance_m"]
    graph, manual = replay_network(original_graph, linked, roads, plan)
    nodes, edges = graph_layers(graph)
    edges["osmid"] = edges.osmid.astype("Int64")
    connectivity = connectivity_table(graph, edges, linked, distances, manual)
    review = pd.read_csv(baseline / "entrance_station_review.csv").set_index("entrance_id")["station_id"]
    if review.to_dict() != linked.set_index("entrance_id").station_id.to_dict():
        raise ValueError("Replayed station links differ from the preserved review table.")

    report = QualityReport(datetime.now(timezone.utc).isoformat(timespec="seconds"))
    for name, value in (
        ("stations", len(stations)), ("entrances", len(linked)),
        ("walking_nodes", len(nodes)), ("directed_walking_edges", len(edges)),
        ("weak_components", nx.number_weakly_connected_components(graph)),
    ):
        report.add("info", name, value=value)
    report.add("review", "provisional_entrance_associations", value=len(linked),
               details="Nearest-station assignments require station/gate confirmation.")
    for entrance_id in manual:
        report.add("review", "manual_walking_connector", feature_id=entrance_id,
                   details="Verify pedestrian path, levels, access, and barriers.")
    report.add("review", "walking_network_components", value=nx.number_weakly_connected_components(graph),
               details="Disconnected mapped road components are retained.")

    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent, prefix=".metro-replay-") as temporary:
        staged = Path(temporary) / "replay"
        data, outputs = staged / "data/processed", staged / "outputs"
        data.mkdir(parents=True)
        outputs.mkdir()
        for name in ("metro_stations.gpkg", "study_area.gpkg", "entrance_station_review.csv"):
            copy2(baseline / name, data / name)
        write_gpkg(linked, data / "metro_entrances_linked.gpkg", "metro_entrances", "Point")
        network = data / "walking_network_snapped.gpkg"
        write_gpkg(nodes, network, "walking_nodes", "Point")
        write_gpkg(edges, network, "walking_edges", "LineString")
        ox.io.save_graphml(graph, data / "walking_network_snapped.graphml")
        connectivity.to_csv(data / "entrance_network_connectivity_snapped.csv", index=False, float_format="%.2f")
        preview_map(outputs / "station_road_map.png", area, stations, linked, edges, False, show_handoff=True)
        report.write(outputs / "data_quality_report.csv")
        staged.rename(target)
    print(f"Replayed {len(linked)} entrance links and {len(manual)} provisional connectors. Outputs: {target}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", type=Path, default=Path("handoff-replayed"))
    args = parser.parse_args(argv)
    try:
        reproduce(PROJECT_ROOT, args.output_root.resolve())
    except (ValueError, OSError, KeyError) as error:
        print(f"Handoff replay failed. {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

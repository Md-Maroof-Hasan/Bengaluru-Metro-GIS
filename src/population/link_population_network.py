"""Associate cell origins with mapped surface nodes and route towards entrances."""

import numpy as np
import pandas as pd
from shapely import STRtree, distance
from shapely.geometry import Point

from src.accessibility.shortest_paths import distances_to_entrances

from . import ALL_STATIONS, THRESHOLDS_M


def select_nearest_nodes(origins, graph, entrance_nodes):
    """Select candidates by geometry before considering the linking limit or connectivity."""
    excluded = set(entrance_nodes)
    eligible = {
        node for u, v, tags in graph.edges(data=True)
        if tags.get("source") != "manual_snap" and tags.get("surface_match", False)
        for node in (u, v)
        if node > 0 and node not in excluded and graph.nodes[node].get("source") != "manual_snap"
    }
    nodes = sorted(eligible)
    if not nodes:
        raise ValueError("The graph has no ordinary surface road nodes eligible for population linking.")
    points = [Point(graph.nodes[node]["x"], graph.nodes[node]["y"]) for node in nodes]
    tree = STRtree(points)
    candidates = origins.drop(columns=origins.geometry.name).copy().set_index("cell_id")
    candidates["candidate_node_id"] = pd.Series(pd.NA, index=candidates.index, dtype="Int64")
    candidates["candidate_component_id"] = pd.Series(pd.NA, index=candidates.index, dtype="Int64")
    candidates["origin_snap_offset_m"] = np.nan
    valid = origins.loc[origins.population_status.eq("valid")]
    pairs, offsets = tree.query_nearest(valid.geometry.array, all_matches=True, return_distance=True)
    # query_nearest may return ties in tree order. Resolve ties by numeric node ID.
    for left, right, metres in sorted(zip(*pairs, offsets), key=lambda pair: (pair[0], pair[2], nodes[pair[1]])):
        cell_id = valid.iloc[left].cell_id
        if pd.notna(candidates.at[cell_id, "candidate_node_id"]):
            continue
        node = nodes[right]
        candidates.at[cell_id, "candidate_node_id"] = node
        candidates.at[cell_id, "candidate_component_id"] = graph.nodes[node]["component_id"]
        candidates.at[cell_id, "origin_snap_offset_m"] = metres
    return candidates


def gate_groups(entrances):
    grouped = {station: frame for station, frame in entrances.groupby("station_id", sort=True)}
    grouped[ALL_STATIONS] = entrances
    return grouped


def direct_distances(origins, entrances):
    return {
        name: np.min([distance(origins.geometry.array, gate) for gate in gates.geometry], axis=0)
        for name, gates in gate_groups(entrances).items()
    }


def network_distances(graph, entrances, candidate_nodes):
    """Reuse T2 inbound Dijkstra. Resolve named gates among equal-distance destinations."""
    nodes = pd.Index(sorted(set(candidate_nodes)), name="node_id")
    by_gate = {
        gate.entrance_id: distances_to_entrances(graph, [gate.graph_node_id])
        for gate in entrances.itertuples()
    }
    result = {}
    for station_id, entrances_at_station in gate_groups(entrances).items():
        ordered = entrances_at_station.sort_values("entrance_id").reset_index(drop=True)
        multi = distances_to_entrances(graph, ordered.graph_node_id)
        model = pd.Series(multi, dtype="float64").reindex(nodes)
        named = np.array([[by_gate[gate].get(node, np.inf) for node in nodes] for gate in ordered.entrance_id])
        best = named.argmin(axis=0)
        if not np.allclose(named.min(axis=0), model.fillna(np.inf), rtol=0, atol=1e-7):
            raise ValueError(f"Gate-specific routes disagree with multi-source routes for {station_id}.")
        labels = ordered.iloc[best].set_index(nodes)
        result[station_id] = pd.DataFrame({
            "network_distance_m": model,
            "nearest_station_id": labels.station_id.where(model.notna()),
            "nearest_entrance_id": labels.entrance_id.where(model.notna()),
        }, index=nodes)
    return result


def origin_distances(candidates, distance_by_node, direct_by_scope, max_link_m):
    if not np.isfinite(max_link_m) or max_link_m <= 0:
        raise ValueError("The maximum origin linking distance must be positive.")
    valid = candidates.population_status.eq("valid")
    linked = valid & candidates.origin_snap_offset_m.le(max_link_m)
    if candidates.loc[valid, "candidate_node_id"].isna().any():
        raise ValueError("Each valid population cell must have a nearest eligible network candidate.")
    base = candidates[[
        "population_in_study_area", "population_status", "candidate_node_id", "candidate_component_id",
        "origin_snap_offset_m",
    ]].copy()
    base["node_id"] = base.candidate_node_id.where(linked)
    base["component_id"] = base.candidate_component_id.where(linked)
    base["mapping_status"] = np.select(
        [~valid, linked], ["unknown_population", "linked"], default="outside_link_limit"
    )
    by_scope = {}
    for station_id, distances in distance_by_node.items():
        scoped = base.copy()
        scoped["station_id"] = station_id
        scoped["straight_line_m"] = direct_by_scope[station_id]
        for column in distances.columns:
            scoped[column] = scoped.node_id.map(distances[column])
        scoped["estimated_total_walk_m"] = scoped.network_distance_m + scoped.origin_snap_offset_m
        reachable = scoped.estimated_total_walk_m.notna()
        scoped["reachability_status"] = np.select(
            [~valid, ~linked, reachable], ["unknown_population", "not_linked", "reachable"],
            default="linked_no_route",
        )
        for threshold in THRESHOLDS_M:
            scoped[f"covered_{threshold}m"] = scoped.estimated_total_walk_m.le(threshold).astype("boolean").where(linked)
        by_scope[station_id] = scoped
    return by_scope

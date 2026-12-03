"""Keep cell origins fixed and test graph connectors and linking assumptions."""

from collections import defaultdict
from itertools import combinations
from math import inf

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely import STRtree, normalize
from shapely.geometry import Point

from src.accessibility.shortest_paths import distances_to_entrances
from src.population import ALL_STATIONS, THRESHOLDS_M

from .accessibility_agreement import TOLERANCE, percent, reconcile
from .data_quality import WEIGHT
from .network_analysis import physical_edge_key


def station_gates(study):
    return {ALL_STATIONS: tuple(study.entrances.graph_node_id),
            **{name: study.entrance_nodes(name) for name in study.stations.station_id}}


def connector_arcs(graph, gates):
    nodes = set(gates)
    found = defaultdict(list)
    for u, v, key, attrs in graph.edges(keys=True, data=True):
        if attrs.get("source") != "manual_snap":
            continue
        incident = nodes.intersection((u, v))
        if len(incident) != 1:
            raise ValueError("A provisional arc must touch exactly one mapped entrance.")
        found[incident.pop()].append((u, v, key))
    for group in found.values():
        if len(group) != 2 or group[0][:2] != group[1][:2][::-1]:
            raise ValueError("A provisional connector must be represented by a reverse arc pair.")
    return found


def scenario_table(inputs):
    study = inputs.study
    graph = study.graph
    entrances = study.entrances.set_index("graph_node_id")
    arcs = connector_arcs(graph, entrances.index)
    table = inputs.connectors.set_index("entrance_id")
    evidence = []
    for node, edges in sorted(arcs.items()):
        gate = entrances.loc[node]
        geometry = graph.edges[edges[0]]["geometry"]
        item = table.loc[gate.entrance_id].to_dict()
        reconcile(geometry.length, item["gap_m"], "Connector length", .011)
        evidence.append({**item, "entrance_id": gate.entrance_id, "graph_node_id": node,
                         "length_m": geometry.length, "geometry": geometry})
    connectors = gpd.GeoDataFrame(evidence, crs=study.boundary.crs)
    scopes = station_gates(study)
    origins = inputs.combined
    known = float(origins[WEIGHT].sum())
    linked = origins.mapping_status.eq("linked")
    stations = entrances.station_id.to_dict()
    variants, per_limit, affected, baseline = [], [], {}, {}
    nodes = sorted(arcs)
    for subset in (part for count in range(len(nodes) + 1) for part in combinations(nodes, count)):
        copy = graph.copy()
        removed = [arc for node in subset for arc in arcs[node]]
        copy.remove_edges_from(removed)
        scenario = "none removed" if not subset else "all removed" if len(subset) == len(nodes) else " + ".join(
            entrances.at[node, "entrance_id"] for node in subset)
        for station, destinations in scopes.items():
            network = distances_to_entrances(copy, destinations)
            candidate_walk = origins.candidate_node_id.map(network) + origins.origin_snap_offset_m
            walk = candidate_walk.where(linked)
            if not subset:
                baseline[station] = walk
            if (walk.fillna(inf) + TOLERANCE < baseline[station].fillna(inf)).any():
                raise ValueError("Removing connector edges improved a route.")
            for threshold in THRESHOLDS_M:
                selected = walk.le(threshold)
                population = float(origins.loc[selected, WEIGHT].sum())
                before = float(origins.loc[baseline[station].le(threshold), WEIGHT].sum())
                variants.append({
                    "scenario": scenario, "removed_connectors": len(subset), "removed_arcs": len(removed),
                    "removed_stations": ", ".join(sorted(set(stations[node] for node in subset))),
                    "station_id": station, "threshold_m": threshold, "network_population": population,
                    "network_pct": percent(population, known), "change_people": population - before,
                    "change_pp": percent(population - before, known),
                })
                if station == ALL_STATIONS and len(subset) == len(nodes):
                    affected[threshold] = baseline[station].le(threshold) & ~selected
                if station == ALL_STATIONS and (not subset or len(subset) == len(nodes)):
                    for limit in (50, 100, 150):
                        chosen = origins.origin_snap_offset_m.le(limit) & origins.population_status.eq("valid")
                        per_limit.append(link_metrics(origins, chosen, candidate_walk, threshold, limit, "nearest node", scenario))
    return connectors, pd.DataFrame(variants), pd.DataFrame(per_limit), affected


def link_metrics(origins, linked, walking_distance, threshold, limit, method, connectors):
    people = origins[WEIGHT]
    known, linked_people = float(people.sum()), float(people.loc[linked].sum())
    routable = linked & walking_distance.notna()
    covered = float(people.loc[routable & walking_distance.le(threshold)].sum())
    return {"method": method, "connectors": connectors, "link_limit_m": limit, "threshold_m": threshold,
            "known_population": known, "linked_population": linked_people, "unlinked_population": known - linked_people,
            "routable_population": float(people.loc[routable].sum()), "network_population": covered,
            "network_pct": percent(covered, known)}


def edge_cost(point, line, arcs, network):
    """Cost from closest point using only directions available on the selected physical line."""
    along = line.project(point, normalized=True)
    return min(
        network.get(head, inf) + length * (1 - along if forward else along)
        for head, length, forward in arcs
    )


def nearest_edge_experiment(inputs):
    graph = inputs.study.graph
    grouped = defaultdict(list)
    lines = {}
    for u, v, attrs in graph.edges(data=True):
        if attrs.get("source") == "manual_snap" or not attrs.get("surface_match", False):
            continue
        geometry = attrs["geometry"]
        key = physical_edge_key(u, v, geometry)
        canonical = normalize(geometry)
        lines[key] = canonical
        grouped[key].append((v, attrs["length_m"], geometry.wkb == canonical.wkb))
    keys = sorted(lines)
    tree = STRtree([lines[key] for key in keys])
    origins = inputs.layers["representative population origins"].set_index("cell_id")
    valid = origins.loc[origins.population_status.eq("valid")].sort_index()
    pairs, offsets = tree.query_nearest(valid.geometry.array, return_distance=True, all_matches=True)
    chosen = pd.DataFrame({"row": pairs[0], "edge": pairs[1], "offset_m": offsets}).sort_values(
        ["row", "offset_m", "edge"]).drop_duplicates("row")
    network = distances_to_entrances(graph, inputs.study.entrances.graph_node_id)
    costs, distances = {}, {}
    for row, edge, offset in chosen.itertuples(index=False, name=None):
        cell_id = valid.index[row]
        key = keys[edge]
        costs[cell_id] = edge_cost(valid.geometry.iloc[row], lines[key], grouped[key], network) + offset
        distances[cell_id] = offset
    offset = pd.Series(distances).reindex(origins.index)
    walk = pd.Series(costs).replace(inf, np.nan).reindex(origins.index)
    return pd.DataFrame([link_metrics(origins, offset.le(limit), walk, threshold, limit, "nearest edge", "none removed")
                         for limit in (50, 100, 150) for threshold in THRESHOLDS_M])

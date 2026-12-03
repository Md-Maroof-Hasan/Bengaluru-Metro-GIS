"""Summarize graph structure, road sampling, walking distances and detours."""

from collections import Counter

import geopandas as gpd
import networkx as nx
import numpy as np
import pandas as pd
from shapely import normalize
from shapely.geometry import Point

from src.accessibility.shortest_paths import distances_to_entrances, shortest_route
from src.population import ALL_STATIONS, THRESHOLDS_M

from .accessibility_agreement import percent


def physical_edge_key(u, v, line):
    # Match reciprocal copies without dissolving geometrically distinct parallel lines.
    return (min(u, v), max(u, v), normalize(line).wkb)


def describe(values):
    valid = values.loc[np.isfinite(values)]
    return {
        "n": len(valid), "excluded": len(values) - len(valid), "min": valid.min(), "p25": valid.quantile(.25),
        "median": valid.median(), "mean": valid.mean(), "p75": valid.quantile(.75), "max": valid.max(),
        "std": valid.std(), "p90": valid.quantile(.90), "iqr": valid.quantile(.75) - valid.quantile(.25),
    }


def network_summary(inputs):
    graph = inputs.study.graph
    largest = max(nx.weakly_connected_components(graph), key=len)
    gate_components = set(inputs.study.entrances.component_id)
    components = Counter(attrs["component_id"] for _, attrs in graph.nodes(data=True))
    strong = list(nx.strongly_connected_components(graph))
    physical = {
        physical_edge_key(u, v, attrs["geometry"]): attrs["geometry"].length
        for u, v, attrs in graph.edges(data=True)
    }
    network_length = sum(physical.values())
    directed_lengths = pd.Series([attrs["length_m"] for _, _, attrs in graph.edges(data=True)])
    graph_stats = {
        "nodes": len(graph), "directed_edges": graph.number_of_edges(), "physical_features": len(physical),
        "physical_road_length_m": network_length,
        "mean_directed_edge_m": directed_lengths.mean(), "median_directed_edge_m": directed_lengths.median(),
        "weak_components": len(components), "largest_component_nodes": len(largest),
        "largest_component_pct": percent(len(largest), len(graph)), "isolated_nodes": len(list(nx.isolates(graph))),
        "strong_components": len(strong), "largest_strong_component_nodes": max(map(len, strong)),
        "entrance_component_ids": ", ".join(map(str, sorted(gate_components))),
        "manual_connector_arcs": sum(attrs.get("source") == "manual_snap" for _, _, attrs in graph.edges(data=True)),
        "sampled_road_origins": len(inputs.roads), "road_origins_routable": int(inputs.roads.nearest_walking_m.notna().sum()),
        "road_origins_no_route": int(inputs.roads.nearest_walking_m.isna().sum()),
    }
    sizes = pd.DataFrame([{"component_id": key, "nodes": n, "has_entrance": key in gate_components}
                          for key, n in components.most_common()])
    return graph_stats, sizes


def walking_summary(inputs, length_m):
    source = inputs.roads
    study = inputs.study
    stats, thresholds, distances = [], [], {}
    scopes = {ALL_STATIONS: tuple(study.entrances.graph_node_id)}
    scopes.update({sid: study.entrance_nodes(sid) for sid in study.stations.station_id})
    for scope, gates in scopes.items():
        values = source.origin_id.map(distances_to_entrances(study.graph, gates))
        distances[scope] = values
        stats.append({"station_id": scope, **describe(values),
                      "median_nearest_straight_line_cohort_m": values.loc[source.station_id.eq(scope)].median()
                      if scope != ALL_STATIONS else values.median()})
        for threshold in THRESHOLDS_M:
            roads = inputs.layers[f"reachable roads {threshold} m"]
            if scope != ALL_STATIONS:
                roads = roads.loc[roads.station_id.eq(scope)]
            # Coverage across stations is the geographic union, including partial intervals.
            reachable_length = roads.geometry.union_all().length
            within = int(values.le(threshold).sum())
            thresholds.append({"station_id": scope, "threshold_m": threshold, "road_origins": len(values),
                               "reachable_origins": within, "sample_origin_pct": percent(within, len(values)),
                               "reachable_road_length_m": reachable_length,
                               "network_length_pct": percent(reachable_length, length_m)})
    np.testing.assert_allclose(distances[ALL_STATIONS], source.nearest_walking_m, atol=.001, rtol=0, equal_nan=True)
    return pd.DataFrame(stats), pd.DataFrame(thresholds), pd.DataFrame(distances)


def circuity_analysis(inputs):
    source = inputs.roads.copy()
    usable = source.network_m.notna() & source.straight_line_m.gt(0)
    source["circuity_calculated"] = (source.network_m / source.straight_line_m).where(usable)
    source["detour_m"] = (source.network_m - source.straight_line_m).where(source.network_m.notna())
    q1, q3 = source.circuity_calculated.quantile([.25, .75])
    fence = float(q3 + 1.5 * (q3 - q1))
    summary = []
    samples = pd.concat([source, source.assign(station_id=ALL_STATIONS)])
    for station, rows in samples.groupby("station_id"):
        sub = rows.circuity_calculated
        summary.append({"station_id": station, **describe(sub),
                        "high_circuity_cutoff": fence, "high_circuity_origins": int(sub.gt(fence).sum()),
                        "below_one": int(sub.lt(1).sum()), "zero_direct_distance": int(rows.straight_line_m.eq(0).sum()),
                        "median_detour_m": rows.detour_m.median(), "mean_detour_m": rows.detour_m.mean()})
    gates = inputs.study.entrances.set_index("entrance_id")
    examples = []
    selection = pd.concat([source.nlargest(3, "detour_m"), source.loc[source.circuity_calculated.lt(1)]])
    for item in selection.drop_duplicates("origin_id").itertuples():
        gate = gates.loc[item.entrance_id]
        route = shortest_route(inputs.study.graph, item.origin_id, [gate.graph_node_id])
        if route.geometry is None:
            raise ValueError(f"Expected a route for sampled road node {item.origin_id}.")
        geometry_distance = Point(route.geometry.coords[0]).distance(gate.geometry)
        examples.append({"origin_id": item.origin_id, "station_id": item.station_id, "entrance_id": item.entrance_id,
                         "straight_line_m": geometry_distance, "network_m": route.distance_m,
                         "detour_m": route.distance_m - geometry_distance, "circuity": route.distance_m / geometry_distance,
                         "reason": "below_one_check" if item.circuity_calculated < 1 else "largest_detour",
                         "uses_manual_snap": route.uses_manual_snap, "geometry": route.geometry})
    return pd.DataFrame(summary), source, gpd.GeoDataFrame(examples, crs=inputs.study.boundary.crs)

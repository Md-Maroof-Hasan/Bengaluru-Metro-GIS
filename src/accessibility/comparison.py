"""Compare direct and walking distances for the same mapped entrance."""

from math import floor, isclose

import pandas as pd
from shapely.geometry import Point

from src.validation import frame

from . import MANUAL_CONNECTOR_SOURCE, THRESHOLDS_M
from .shortest_paths import distances_to_entrances, shortest_route

ROUTE_FIELDS = {
    "origin_id": "int64", "station_id": "string", "entrance_id": "string",
    "straight_line_m": "float64", "network_m": "float64", "difference_m": "float64",
    "circuity_ratio": "float64", "route_status": "string", "uses_manual_snap": "bool",
    "feature_review_flag": "string", "edge_count": "int64", "directed_edge_ids": "string",
}


def sample_origin_nodes(graph, entrance_ids, grid_m):
    """Take the closest ordinary road node to each grid-cell centre per component."""
    if grid_m <= 0:
        raise ValueError("Origin sample grid size must be positive.")
    road_nodes = {
        node for u, v, attrs in graph.edges(data=True)
        if attrs.get("source") != MANUAL_CONNECTOR_SOURCE
        for node in (u, v) if node > 0
    }
    cells = {}
    for node in sorted(road_nodes.difference(entrance_ids)):
        tags = graph.nodes[node]
        x, y = tags["x"], tags["y"]
        col, row = floor(x / grid_m), floor(y / grid_m)
        key = (tags["component_id"], col, row)
        score = (x - (col + 0.5) * grid_m) ** 2 + (y - (row + 0.5) * grid_m) ** 2
        cells[key] = min((score, node), cells.get(key, (score, node)))
    return sorted(node for _, node in cells.values())


def compare_origins(study, grid_m=250):
    entrances = list(study.entrances.itertuples())
    graph = study.graph
    origins = sample_origin_nodes(graph, {e.graph_node_id for e in entrances}, grid_m)
    if not origins:
        raise ValueError("No ordinary mapped road nodes are available for the origin sample.")
    per_entrance = {e.entrance_id: distances_to_entrances(graph, [e.graph_node_id]) for e in entrances}
    node_by_entrance = {e.entrance_id: e.graph_node_id for e in entrances}
    rows = []
    for origin in origins:
        tags = graph.nodes[origin]
        point = Point(tags["x"], tags["y"])
        entrance = min(entrances, key=lambda e: (point.distance(e.geometry), e.entrance_id))
        straight = point.distance(entrance.geometry)
        network = per_entrance[entrance.entrance_id].get(origin)
        reachable = [
            (per_entrance[e.entrance_id][origin], e.entrance_id, e.station_id)
            for e in entrances if origin in per_entrance[e.entrance_id]
        ]
        best, best_entrance, best_station = min(reachable, default=(None, None, None))
        rows.append({
            "origin_id": origin, "station_id": entrance.station_id, "entrance_id": entrance.entrance_id,
            "straight_line_m": straight, "network_m": network,
            "difference_m": network - straight if network is not None else None,
            "circuity_ratio": network / straight if network is not None and straight > 1e-8 else None,
            "route_status": ("unreachable" if network is None else "zero_straight_line" if straight <= 1e-8 else "ok"),
            "component_id": tags["component_id"], "origin_x": point.x, "origin_y": point.y,
            "nearest_walking_entrance_id": best_entrance, "nearest_walking_station_id": best_station,
            "nearest_walking_m": best,
            "nearest_walking_status": "reachable" if best is not None else "unreachable",
            "entrance_verification_status": entrance.verification_status,
            "feature_review_flag": entrance.review_flag, "feature_review_reason": entrance.review_reason,
            "geometry": point,
        })
    data = pd.DataFrame(rows)
    points = frame(data.to_dict("records"), {
        **ROUTE_FIELDS_FOR_ORIGINS, "component_id": "int64",
        "nearest_walking_entrance_id": "string", "nearest_walking_station_id": "string",
        "nearest_walking_m": "float64", "nearest_walking_status": "string",
        "entrance_verification_status": "string",
        "feature_review_flag": "string", "feature_review_reason": "string",
    })

    routes = []
    for _, group in data.loc[data.route_status.eq("ok")].groupby("station_id", sort=True):
        # Inspect a local trip with a visible detour where the sample allows it.
        local = group.loc[group.straight_line_m.ge(150) & group.network_m.le(max(THRESHOLDS_M))]
        selected = (local if not local.empty else group).sort_values(
            ["difference_m", "origin_id"], ascending=[False, True],
        ).iloc[0]
        route = shortest_route(graph, selected.origin_id, [node_by_entrance[selected.entrance_id]])
        if route.status != "ok" or not isclose(route.distance_m, selected.network_m, abs_tol=1e-6):
            raise ValueError(f"Route reconstruction disagrees with the distance for origin {selected.origin_id}.")
        routes.append({
            **{field: selected[field] for field in ROUTE_FIELDS_FOR_ORIGINS},
            "uses_manual_snap": route.uses_manual_snap, "feature_review_flag": selected.feature_review_flag,
            "edge_count": len(route.directed_edges),
            "directed_edge_ids": "|".join(f"{u}:{v}:{key}" for u, v, key in route.directed_edges),
            "geometry": route.geometry,
        })
    return data.drop(columns="geometry"), points, frame(routes, ROUTE_FIELDS)


ROUTE_FIELDS_FOR_ORIGINS = {
    field: ROUTE_FIELDS[field] for field in (
        "origin_id", "station_id", "entrance_id", "straight_line_m", "network_m",
        "difference_m", "circuity_ratio", "route_status",
    )
}


def summarize_comparison(comparison):
    rows = []
    for station_id, group in [("all_stations", comparison), *comparison.groupby("station_id", sort=True)]:
        reached = group.loc[group.network_m.notna()]
        reaches_any = group.nearest_walking_m.notna()
        row = {
            "station_id": station_id, "origin_count": len(group), "reachable_count": len(reached),
            "unreachable_count": len(group) - len(reached),
            "reachable_to_any_entrance_count": int(reaches_any.sum()),
            "unreachable_to_any_entrance_count": int((~reaches_any).sum()),
            "alternate_only_count": int((group.network_m.isna() & reaches_any).sum()),
            "mean_difference_m": reached.difference_m.mean(), "median_difference_m": reached.difference_m.median(),
            "mean_circuity_ratio": reached.circuity_ratio.mean(), "median_circuity_ratio": reached.circuity_ratio.median(),
        }
        for threshold in THRESHOLDS_M:
            row[f"straight_line_within_{threshold}m"] = int(group.straight_line_m.le(threshold).sum())
            row[f"walking_within_{threshold}m"] = int(group.network_m.le(threshold).sum())
        rows.append(row)
    return pd.DataFrame(rows)

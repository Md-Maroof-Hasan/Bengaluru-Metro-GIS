"""Routes follow original edge directions from road origins towards entrances."""

from dataclasses import dataclass

import networkx as nx
from shapely.geometry import LineString, Point

from . import DISTANCE_WEIGHT, MANUAL_CONNECTOR_SOURCE


@dataclass(frozen=True)
class Route:
    status: str
    distance_m: float | None = None
    nodes: tuple = ()
    directed_edges: tuple = ()
    geometry: LineString | Point | None = None
    uses_manual_snap: bool = False


def entrance_sources(graph, entrance_nodes):
    sources = sorted(set(entrance_nodes))
    if not sources or any(node not in graph for node in sources):
        raise ValueError("Provide at least one valid entrance graph node.")
    return sources


def distances_to_entrances(graph, entrance_nodes, cutoff_m=None):
    """Return network metres from reachable nodes to the closest listed entrance."""
    return nx.multi_source_dijkstra_path_length(
        graph.reverse(copy=False),
        entrance_sources(graph, entrance_nodes),
        cutoff=cutoff_m, weight=DISTANCE_WEIGHT,
    )


def shortest_route(graph, origin_node, entrance_nodes):
    """Return a route to one entrance, or to the cheapest of several entrances."""
    sources = entrance_sources(graph, entrance_nodes)
    if origin_node not in graph:
        return Route("missing_origin")
    try:
        distance, reverse_path = nx.multi_source_dijkstra(
            graph.reverse(copy=False), sources, target=origin_node, weight=DISTANCE_WEIGHT,
        )
    except nx.NetworkXNoPath:
        return Route("unreachable")

    path = tuple(reversed(reverse_path))
    if len(path) == 1:
        node = graph.nodes[origin_node]
        return Route("coincident", 0.0, path, geometry=Point(node["x"], node["y"]))

    directed_edges = []
    coordinates = []
    manual = False
    for u, v in zip(path, path[1:]):
        key, attrs = min(graph[u][v].items(), key=lambda entry: (entry[1][DISTANCE_WEIGHT], entry[0]))
        directed_edges.append((u, v, key))
        edge_coordinates = list(attrs["geometry"].coords)
        coordinates.extend(edge_coordinates[1:] if coordinates else edge_coordinates)
        manual |= attrs.get("source") == MANUAL_CONNECTOR_SOURCE
    return Route("ok", distance, path, tuple(directed_edges), LineString(coordinates), manual)

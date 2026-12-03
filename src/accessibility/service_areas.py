"""Compute reachable intervals along directed edge geometries."""

from collections import defaultdict
from math import inf

from shapely import reverse
from shapely.geometry import Point
from shapely.ops import substring

from src.validation import frame

from . import DISTANCE_WEIGHT, MANUAL_CONNECTOR_SOURCE

ROAD_FIELDS = {
    "station_id": "string", "threshold_m": "int64", "min_network_m": "float64",
    "segment_length_m": "float64", "coverage_status": "string",
    "contributing_directions": "int64", "is_manual_connector": "bool",
}
NODE_FIELDS = {
    "station_id": "string", "threshold_m": "int64", "node_id": "int64",
    "network_m": "float64", "component_id": "int64",
}


def directed_geometries(graph):
    """Cache an exact geometry key shared by opposite directions and parallel copies."""
    for _, head, attrs in graph.edges(data=True):
        line = attrs["geometry"]
        backwards = reverse(line)
        forward_key, backward_key = line.wkb, backwards.wkb
        same_direction = forward_key <= backward_key
        yield (head, attrs[DISTANCE_WEIGHT], same_direction,
               forward_key if same_direction else backward_key,
               line if same_direction else backwards,
               attrs.get("source") == MANUAL_CONNECTOR_SOURCE)


def reachable_segments(geometries, distances, station_id, threshold_m):
    """Union reachable intervals for identical lines, including their reverse copies.

    On an edge from u to v, only travel towards v is allowed. The remainder of
    the budget after reaching the entrance from v buys the suffix of this edge.
    """
    intervals = defaultdict(list)
    lines = {}
    for head, weight, same_direction, key, canonical, manual in geometries:
        head_distance = distances.get(head, inf)
        fraction = min(1.0, (threshold_m - head_distance) / weight)
        if fraction <= 0:
            continue
        start, end = (1.0 - fraction, 1.0) if same_direction else (0.0, fraction)
        lines[key] = canonical
        intervals[key].append((start, end, head_distance, manual))

    records = []
    for key, pieces in intervals.items():
        pieces.sort()
        start, end, minimum, manual = pieces[0]
        count = 1
        merged = []
        for left, right, cost, connector in pieces[1:]:
            if left <= end + 1e-12:
                end, minimum, manual = max(end, right), min(minimum, cost), manual or connector
                count += 1
            else:
                merged.append((start, end, minimum, manual, count))
                start, end, minimum, manual, count = left, right, cost, connector, 1
        merged.append((start, end, minimum, manual, count))

        for start, end, minimum, manual, count in merged:
            whole = start == 0 and end == 1
            line = lines[key] if whole else substring(lines[key], start, end, normalized=True)
            if line.geom_type == "LineString" and line.length > 0:
                records.append({
                    "station_id": station_id, "threshold_m": threshold_m, "min_network_m": minimum,
                    "segment_length_m": line.length, "coverage_status": "full" if whole else "partial",
                    "contributing_directions": count, "is_manual_connector": manual, "geometry": line,
                })
    return frame(records, ROAD_FIELDS)


def reachable_nodes(graph, distances, station_id, threshold_m):
    return frame(
        [
            {
                "station_id": station_id, "threshold_m": threshold_m, "node_id": node,
                "network_m": distance, "component_id": graph.nodes[node]["component_id"],
                "geometry": Point(graph.nodes[node]["x"], graph.nodes[node]["y"]),
            }
            for node, distance in sorted(distances.items()) if distance <= threshold_m
        ],
        NODE_FIELDS,
    )


def unique_road_length(segments):
    """Measure dissolved geometry in metres, including overlaps with different vertex layouts."""
    return segments.geometry.union_all().length

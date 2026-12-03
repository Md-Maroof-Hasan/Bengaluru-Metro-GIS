"""Build a pedestrian graph, preserving OSM node and way topology."""

from collections import Counter
import json
from math import isfinite

import geopandas as gpd
import networkx as nx
import osmnx as ox
from pandas.api.types import is_object_dtype
from pyproj import CRS, Transformer
from shapely import transform
from shapely.geometry import LineString, Point

from .validation import PROJECTED_CRS, require_projected, source_crs, validate_layer, valid_geometry

EXTRA_NODE_TAGS = ("access", "barrier", "crossing", "foot", "highway", "kerb", "layer", "level", "wheelchair")
EXTRA_WAY_TAGS = (
    "access:conditional", "area", "bridge", "crossing", "covered", "foot", "foot:backward",
    "foot:conditional", "foot:forward", "footway", "incline", "indoor", "layer", "level",
    "lit", "motorroad", "oneway:foot", "ramp", "sidewalk", "sidewalk:both",
    "sidewalk:left", "sidewalk:right", "smoothness", "surface", "tunnel", "wheelchair",
)
RESTRICTED = {
    "no", "private", "use_sidepath", "agricultural", "customers", "delivery",
    "destination", "forestry", "military", "permit",
}
FOOT_ALLOWED = {"yes", "designated", "permissive", "official"}
NON_WALK_HIGHWAYS = {
    "abandoned", "bus_guideway", "construction", "cycleway", "motorway", "motorway_link", "no",
    "planned", "platform", "proposed", "raceway", "razed", "rest_area", "services",
}
CONDITIONAL_TAGS = ("foot:conditional", "access:conditional")
DIRECTION_TAGS = ("oneway:foot", "foot:forward", "foot:backward")
RESTRICTED_BARRIERS = {"wall", "fence", "hedge", "retaining_wall", "city_wall"}


def tag_values(value):
    if isinstance(value, (list, tuple)):
        return {str(part).lower().strip() for part in value}
    return {str(value).lower().strip()} if value is not None else set()


def explicitly_restricted(tags):
    foot, access = (tag_values(tags.get(key)) for key in ("foot", "access"))
    foot_override = bool(foot) and foot <= FOOT_ALLOWED
    return bool(foot & RESTRICTED or (access & RESTRICTED and not foot_override))


def edge_exclusion(tags, *, osm_xml):
    highway = tag_values(tags.get("highway"))
    if highway & NON_WALK_HIGHWAYS or (osm_xml and not highway):
        return "unusable_highway"
    if osm_xml and ("private" in tag_values(tags.get("service")) or any(
        "separate" in tag_values(tags.get(tag))
        for tag in ("sidewalk", "sidewalk:both", "sidewalk:left", "sidewalk:right")
    )):
        return "separately_mapped_or_private"
    if explicitly_restricted(tags) or "yes" in tag_values(tags.get("motorroad")):
        return "restricted_access"
    if "yes" in tag_values(tags.get("area")):
        return "area_outline"
    return None


def forbidden_direction(tags):
    if not any(tags.get(tag) for tag in DIRECTION_TAGS):
        return False, False
    reverse = tag_values(tags.get("reversed"))
    if reverse not in ({"true"}, {"false"}) or any(len(tag_values(tags.get(tag))) > 1 for tag in DIRECTION_TAGS):
        return False, True
    backward = reverse == {"true"}
    foot = tag_values(tags.get("foot:backward" if backward else "foot:forward"))
    oneway = tag_values(tags.get("oneway:foot"))
    if oneway - {"yes", "true", "1", "-1", "reverse", "no", "false", "0"}:
        return bool(foot & RESTRICTED), True
    forbidden = (backward and bool(oneway & {"yes", "true", "1"})) or (
        not backward and bool(oneway & {"-1", "reverse"})
    )
    return forbidden or bool(foot & RESTRICTED), False


def surface_edge(tags):
    for key in ("bridge", "tunnel", "indoor"):
        if tag_values(tags.get(key)) - {"no", "false", "0"}:
            return False
    return (
        not tag_values(tags.get("layer")) - {"0", "0.0"}
        and not tag_values(tags.get("level")) - {"0", "0.0"}
        and not any(tags.get(tag) for tag in CONDITIONAL_TAGS)
    )


def download_walk_graph(polygon):
    return ox.graph.graph_from_polygon(
        polygon, network_type="walk", simplify=False, retain_all=True, truncate_by_edge=False,
    )


def load_walk_graph(path):
    def as_bool(value):
        return value.lower() == "true"

    return ox.io.load_graphml(
        path, node_dtypes={"component_id": int},
        edge_dtypes={"component_id": int, "length_m": float, "surface_match": as_bool},
    )


def validate_manual_connectors(graph, entrance_nodes):
    """Check both directions and the street junction of each recorded manual link."""
    connectors = {}
    for u, v, tags in graph.edges(data=True):
        if tags.get("source") == "manual_snap":
            connectors.setdefault(tags.get("entrance_id"), []).append((u, v, tags))
    if set(connectors) != set(entrance_nodes):
        raise ValueError("Manual connector entrance IDs disagree with the snapped connectivity report.")

    for entrance_id, node in entrance_nodes.items():
        arcs = connectors[entrance_id]
        outward = next((edge for edge in arcs if edge[0] == node and edge[1] != node), None)
        if len(arcs) != 2 or outward is None:
            raise ValueError(f"Manual connector {entrance_id} must have one edge in each direction.")
        _, junction, forward = outward
        back = next((tags for u, v, tags in arcs if (u, v) == (junction, node)), None)
        if (
            back is None
            or not forward["geometry"].equals_exact(back["geometry"].reverse(), 0.01)
            or abs(forward["length_m"] - back["length_m"]) > 0.01
        ):
            raise ValueError(f"Manual connector {entrance_id} has inconsistent reverse geometry or length.")
        for edges in (graph.in_edges(junction, data=True), graph.out_edges(junction, data=True)):
            if not any(tags.get("source") != "manual_snap" for _, _, tags in edges):
                raise ValueError(f"Manual connector {entrance_id} lacks a two-way street junction.")


def prepare_walk_graph(graph, study_area, report, *, source, osm_xml=False):
    require_projected(study_area, "Study area")
    if not isinstance(graph, nx.MultiDiGraph):
        raise ValueError("The input walking network must be a directed NetworkX MultiDiGraph.")
    crs = source_crs(graph.graph.get("crs"), "Walking graph")
    transformer = Transformer.from_crs(crs, CRS(PROJECTED_CRS), always_xy=True)
    polygon = study_area.geometry.iloc[0]
    clipped = nx.MultiDiGraph()
    clipped.graph.update(graph.graph, crs=PROJECTED_CRS, source=source, network_type="walk")
    removed = Counter()

    for node, tags in graph.nodes(data=True):
        try:
            x, y = transformer.transform(float(tags["x"]), float(tags["y"]))
        except (KeyError, TypeError, ValueError):
            removed["invalid_nodes"] += 1
            continue
        if not (isfinite(x) and isfinite(y)):
            removed["invalid_nodes"] += 1
            continue
        if polygon.covers(Point(x, y)):
            clipped.add_node(node, **{**tags, "x": x, "y": y})

    conditional = ambiguous_direction = 0
    for u, v, key, tags in graph.edges(keys=True, data=True):
        if u not in clipped or v not in clipped:
            continue
        exclusion = edge_exclusion(tags, osm_xml=osm_xml)
        if exclusion:
            removed[exclusion] += 1
            continue
        if any(
            explicitly_restricted(clipped.nodes[node])
            or bool(tag_values(clipped.nodes[node].get("barrier")) & RESTRICTED_BARRIERS
                    and not tag_values(clipped.nodes[node].get("foot")) & FOOT_ALLOWED)
            for node in (u, v)
        ):
            removed["restricted_node_access"] += 1
            continue
        forbidden, ambiguous = forbidden_direction(tags)
        if forbidden:
            removed["restricted_direction"] += 1
            continue

        start, end = (Point(clipped.nodes[node]["x"], clipped.nodes[node]["y"]) for node in (u, v))
        geometry = tags.get("geometry")
        if geometry is None:
            line = LineString([start, end])
        elif valid_geometry(geometry, {"LineString"}):
            line = transform(geometry, transformer.transform, interleaved=False)
        else:
            removed["invalid_edge_geometry"] += 1
            continue
        if not valid_geometry(line, {"LineString"}) or not isfinite(line.length) or line.length <= 0:
            removed["invalid_edge_geometry"] += 1
            continue
        first, last = Point(line.coords[0]), Point(line.coords[-1])
        if min(max(first.distance(start), last.distance(end)),
               max(first.distance(end), last.distance(start))) > 1:
            removed["edge_endpoint_mismatch"] += 1
            continue
        length = tags.get("length")
        if not isinstance(length, (int, float)) or not isfinite(length) or length <= 0:
            removed["invalid_source_length"] += 1
            length = line.length
        conditional += any(bool(tags.get(tag)) for tag in CONDITIONAL_TAGS)
        ambiguous_direction += ambiguous
        clipped.add_edge(u, v, key=key, **{
            **tags, "edge_id": f"{u}:{v}:{key}", "geometry": line, "length": length,
            "length_m": line.length, "surface_match": surface_edge(tags),
        })
    isolates = list(nx.isolates(clipped))
    clipped.remove_nodes_from(isolates)
    report.add("info", "walking_network_source_nodes", value=graph.number_of_nodes(), details=source)
    report.add("info", "walking_network_source_edges", value=graph.number_of_edges(), details=source)
    for reason, count in sorted(removed.items()):
        review = reason in {"invalid_nodes", "invalid_edge_geometry", "edge_endpoint_mismatch", "invalid_source_length"}
        details = ("Lengths recomputed from valid projected geometry." if reason == "invalid_source_length"
                   else "Excluded during screening. Counts refer to directed edges unless stated as nodes.")
        report.add("review" if review else "info", f"walking_{reason}", value=count, details=details)
    if isolates:
        report.add("info", "walking_isolated_nodes_removed", value=len(isolates),
                   details="Nodes inside the boundary with no retained pedestrian links.")
    if conditional or ambiguous_direction:
        report.add("review", "walking_access_review", value=conditional + ambiguous_direction,
                   details=f"{conditional} directed edges have conditional access. "
                           f"{ambiguous_direction} have ambiguous directional tags. Counts can overlap.")
    barriers = sum(
        bool(tag_values(tags.get("barrier")) - {"no"}) for _, tags in clipped.nodes(data=True)
    )
    if barriers:
        report.add("review", "walking_barrier_nodes", value=barriers,
                   details="Review retained barrier nodes and their access tags before routing.")
    annotate_components(clipped, report)
    return clipped


def annotate_components(graph, report):
    components = sorted(nx.weakly_connected_components(graph), key=lambda nodes: (-len(nodes), min(nodes)))
    for component_id, nodes in enumerate(components, start=1):
        for node in nodes:
            graph.nodes[node]["component_id"] = component_id
        for _, _, tags in graph.edges(nodes, data=True):
            tags["component_id"] = component_id
    report.add("info", "walking_network_nodes", value=graph.number_of_nodes())
    report.add("info", "walking_network_edges", value=graph.number_of_edges(),
               details="Directed multigraph edges. One way segment can appear in both directions.")
    report.add("info", "walking_network_components", value=len(components),
               details=f"Largest component has {len(components[0]) if components else 0} nodes.")
    if len(components) > 1:
        report.add("review", "walking_network_disconnected", value=len(components) - 1,
                   details="Inspect component_id in QGIS. Boundary clipping and mapped gaps can create small components.")


def graph_layers(graph):
    nodes, edges = ox.convert.graph_to_gdfs(graph)
    nodes, edges = nodes.reset_index(), edges.reset_index()
    for layer, name, types in ((nodes, "Walking nodes", {"Point"}), (edges, "Walking edges", {"LineString"})):
        validate_layer(layer, name, types)
        for column in layer.columns:
            if not is_object_dtype(layer[column].dtype):
                continue
            layer[column] = layer[column].map(
                lambda value: json.dumps(value, ensure_ascii=False, default=str)
                if isinstance(value, (list, tuple, dict)) else value
            )
    return nodes, edges

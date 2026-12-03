"""Read the Teammate 1 handoff and validate its routing inputs."""

from dataclasses import dataclass
from math import isclose, isfinite
from pathlib import Path
from xml.etree.ElementTree import ParseError

import geopandas as gpd
import networkx as nx
import pandas as pd
from pyproj import CRS
from pyproj.exceptions import CRSError
from shapely.geometry import Point

from src.validation import PROJECTED_CRS, validate_layer
from src.walking_network import load_walk_graph, validate_manual_connectors

from . import DISTANCE_WEIGHT

COORDINATE_TOLERANCE_M = 0.01


@dataclass
class Study:
    graph: nx.MultiDiGraph
    stations: gpd.GeoDataFrame
    entrances: gpd.GeoDataFrame
    roads: gpd.GeoDataFrame
    boundary: gpd.GeoDataFrame

    def entrance_nodes(self, station_id):
        return tuple(self.entrances.loc[self.entrances.station_id == station_id, "graph_node_id"])


def require_columns(frame, names, label):
    missing = set(names).difference(frame.columns)
    if missing:
        raise ValueError(f"{label} is missing columns {', '.join(sorted(missing))}.")


def validate_identifiers(frame, field, label):
    identifiers = frame[field]
    if identifiers.isna().any() or identifiers.astype(str).str.strip().eq("").any() or not identifiers.is_unique:
        raise ValueError(f"{label} must have nonempty, unique {field} values.")


def validate_graph(graph):
    if not isinstance(graph, nx.MultiDiGraph) or graph.number_of_edges() == 0:
        raise ValueError("Walking GraphML must contain a nonempty directed multigraph.")
    try:
        graph_crs = CRS.from_user_input(graph.graph.get("crs"))
    except CRSError as error:
        raise ValueError("Walking GraphML must declare a valid CRS.") from error
    if not graph_crs.equals(CRS(PROJECTED_CRS)):
        raise ValueError(f"Walking GraphML must use {PROJECTED_CRS} with metre coordinates.")
    points = {}
    for node, values in graph.nodes(data=True):
        x, y = values.get("x"), values.get("y")
        if not all(isinstance(n, (int, float)) and isfinite(n) for n in (x, y)):
            raise ValueError(f"Walking node {node} has invalid x or y coordinates.")
        points[node] = Point(x, y)
    for u, v, key, values in graph.edges(keys=True, data=True):
        edge = f"{u}:{v}:{key}"
        if values.get("edge_id") != edge:
            raise ValueError(f"GraphML edge {edge} has an inconsistent edge_id.")
        weight = values.get(DISTANCE_WEIGHT)
        line = values.get("geometry")
        if not isinstance(weight, (int, float)) or not isfinite(weight) or weight <= 0:
            raise ValueError(f"Edge {edge} needs a positive numeric length_m weight.")
        if line is None or line.geom_type != "LineString" or line.is_empty or not line.is_valid:
            raise ValueError(f"Edge {edge} needs a valid LineString geometry.")
        if not isclose(weight, line.length, rel_tol=1e-6, abs_tol=COORDINATE_TOLERANCE_M):
            raise ValueError(f"Edge {edge} length_m disagrees with its projected geometry.")
        if max(Point(line.coords[0]).distance(points[u]), Point(line.coords[-1]).distance(points[v])) > COORDINATE_TOLERANCE_M:
            raise ValueError(f"Edge {edge} geometry must follow its directed endpoints.")

    components = {}
    for members in nx.weakly_connected_components(graph):
        labels = {graph.nodes[node].get("component_id") for node in members}
        if len(labels) != 1 or None in labels or next(iter(labels)) in components:
            raise ValueError("GraphML component_id values disagree with weak connectivity.")
        components[labels.pop()] = len(members)
    for u, v, key, values in graph.edges(keys=True, data=True):
        label = values.get("component_id")
        if label != graph.nodes[u]["component_id"] or label != graph.nodes[v]["component_id"]:
            raise ValueError(f"Edge {u}:{v}:{key} has inconsistent component_id.")
    return points, components


def validate_entrance_links(stations, entrances, graph, points, components, links, review):
    require_columns(stations, {"station_id", "station_name"}, "Metro stations")
    require_columns(entrances, {"entrance_id", "station_id", "source_id", "verification_status"}, "Metro entrances")
    require_columns(links, {
        "entrance_id", "station_id", "graph_node_id", "component_id", "is_graph_node", "manual_connector_added",
    }, "Snapped connectivity report")
    require_columns(review, {"entrance_id", "station_id", "review_flag", "review_reason"}, "Entrance station review")
    validate_identifiers(stations, "station_id", "Metro stations")
    if not set(entrances.station_id) == set(stations.station_id):
        raise ValueError("Station and entrance station_id sets disagree or a station has no entrance.")
    entrance_stations = entrances.set_index("entrance_id").station_id
    for frame, label in (
        (entrances, "Metro entrances"), (links, "Snapped connectivity report"), (review, "Entrance station review")
    ):
        validate_identifiers(frame, "entrance_id", label)
        if frame is not entrances:
            reported = frame.set_index("entrance_id").station_id
            if reported.to_dict() != entrance_stations.to_dict():
                raise ValueError(f"{label} disagrees with the entrance layer's entrance/station IDs.")
    validate_identifiers(links, "graph_node_id", "Snapped connectivity report")
    joined = entrances.merge(links.drop(columns="station_id"), on="entrance_id", validate="one_to_one")
    joined = joined.merge(
        review[["entrance_id", "review_flag", "review_reason"]], on="entrance_id", validate="one_to_one"
    )
    if not joined.manual_connector_added.isin(["yes", "no"]).all():
        raise ValueError("Snapped connectivity report must mark manual_connector_added as yes or no.")

    for item in joined.itertuples():
        node = item.graph_node_id
        if node not in graph or item.is_graph_node != "yes" or str(item.source_id) != f"node/{node}":
            raise ValueError(f"{item.entrance_id} does not identify its mapped GraphML node.")
        if item.component_id != graph.nodes[node]["component_id"] or graph.degree(node) == 0:
            raise ValueError(f"{item.entrance_id} disagrees with its reported network component.")
        if item.geometry.distance(points[node]) > COORDINATE_TOLERANCE_M:
            raise ValueError(f"{item.entrance_id} differs from its GraphML node location.")
        if "largest_component_nodes" in joined and item.largest_component_nodes != max(components.values()):
            raise ValueError("The reported largest component size disagrees with GraphML.")
        if "off_largest_component" in joined:
            expected = "no" if components[item.component_id] == max(components.values()) else "yes"
            if item.off_largest_component != expected:
                raise ValueError(f"{item.entrance_id} has an inconsistent largest-component flag.")
    manual = joined.loc[joined.manual_connector_added == "yes"].set_index("entrance_id")
    validate_manual_connectors(graph, manual.graph_node_id.to_dict())
    return joined


def validate_gis_network(nodes, roads, graph, points):
    require_columns(nodes, {"osmid", "component_id"}, "Walking nodes")
    require_columns(roads, {"u", "v", "key", "edge_id", "component_id", DISTANCE_WEIGHT, "source"}, "Walking edges")
    validate_identifiers(nodes, "osmid", "Walking nodes")
    validate_identifiers(roads, "edge_id", "Walking edges")
    if set(nodes.osmid) != set(graph.nodes):
        raise ValueError("Walking GeoPackage node IDs differ from GraphML.")
    if roads.duplicated(["u", "v", "key"]).any() or set(zip(roads.u, roads.v, roads.key)) != set(graph.edges(keys=True)):
        raise ValueError("Walking GeoPackage directed edge keys differ from GraphML.")
    for item in nodes.itertuples():
        if item.component_id != graph.nodes[item.osmid]["component_id"] or item.geometry.distance(points[item.osmid]) > COORDINATE_TOLERANCE_M:
            raise ValueError(f"Walking GeoPackage node {item.osmid} disagrees with GraphML.")
    for item in roads.itertuples():
        attrs = graph[item.u][item.v][item.key]
        if (
            item.edge_id != attrs.get("edge_id") or item.component_id != attrs["component_id"]
            or item.source != attrs.get("source") or not isclose(item.length_m, attrs[DISTANCE_WEIGHT], abs_tol=1e-6)
            or not item.geometry.equals_exact(attrs["geometry"], COORDINATE_TOLERANCE_M)
        ):
            raise ValueError(f"Walking GeoPackage edge {item.edge_id} disagrees with GraphML.")


def load_study(folder: Path):
    def read(file, layer, geometry_types):
        path = folder / file
        if not path.is_file():
            raise ValueError(f"Missing handoff file {path}. Use the Teammate 1 v2 processed directory.")
        frame = gpd.read_file(path, layer=layer, engine="pyogrio")
        if frame.empty:
            raise ValueError(f"Handoff layer {layer} in {path} is empty.")
        validate_layer(frame, layer, geometry_types)
        return frame

    stations = read("metro_stations.gpkg", "metro_stations", {"Point"})
    entrances = read("metro_entrances_linked.gpkg", "metro_entrances", {"Point"})
    boundary = read("study_area.gpkg", "study_area", {"Polygon", "MultiPolygon"})
    roads = read("walking_network_snapped.gpkg", "walking_edges", {"LineString"})
    nodes = read("walking_network_snapped.gpkg", "walking_nodes", {"Point"})
    try:
        graph = load_walk_graph(folder / "walking_network_snapped.graphml")
    except (OSError, ValueError, TypeError, ParseError, nx.NetworkXException) as error:
        raise ValueError(f"Could not load snapped GraphML from {folder}. {error}") from error
    points, components = validate_graph(graph)
    validate_gis_network(nodes, roads, graph, points)
    links = pd.read_csv(
        folder / "entrance_network_connectivity_snapped.csv",
        dtype={"graph_node_id": "Int64", "component_id": "Int64"},
    )
    review = pd.read_csv(folder / "entrance_station_review.csv")
    linked = validate_entrance_links(stations, entrances, graph, points, components, links, review)
    return Study(graph, stations.sort_values("station_id"), linked.sort_values("entrance_id"), roads, boundary)

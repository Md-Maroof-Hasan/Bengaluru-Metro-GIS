"""Synthetic tests for directed, metre-based accessibility."""

import math
from types import SimpleNamespace

import geopandas as gpd
import networkx as nx
import pandas as pd
import pyogrio
import pytest
from shapely.geometry import LineString, Point

from src.accessibility.buffers import entrance_buffers
from src.accessibility.comparison import compare_origins, summarize_comparison
from src.accessibility.load_network import validate_entrance_links, validate_graph
from src.accessibility.run_analysis import write_layer
from src.accessibility.service_areas import directed_geometries, reachable_segments, unique_road_length
from src.accessibility.shortest_paths import distances_to_entrances, shortest_route

EASTING = 750000
NORTHING = 1410000


def point(x, y=0):
    return Point(EASTING + x, NORTHING + y)


def graph_with_nodes(*locations):
    graph = nx.MultiDiGraph(crs="EPSG:32643")
    for index, (x, y) in enumerate(locations, start=1):
        location = point(x, y)
        graph.add_node(index, x=location.x, y=location.y, component_id=1)
    return graph


def add_arc(graph, u, v, midpoint=None):
    a, b = graph.nodes[u], graph.nodes[v]
    coords = [(a["x"], a["y"])]
    if midpoint:
        coords.append(midpoint)
    coords.append((b["x"], b["y"]))
    line = LineString(coords)
    key = graph.add_edge(u, v, geometry=line, length_m=line.length, component_id=1, source="OpenStreetMap")
    graph[u][v][key]["edge_id"] = f"{u}:{v}:{key}"
    return key


def test_shortest_route_keeps_cheapest_parallel_edge_and_path_geometry():
    graph = graph_with_nodes((0, 0), (100, 0), (100, 150))
    add_arc(graph, 1, 2, (EASTING + 50, NORTHING + 100))
    straight_key = add_arc(graph, 1, 2)
    last_key = add_arc(graph, 2, 3)
    graph[2][3][last_key]["source"] = "manual_snap"
    route = shortest_route(graph, 1, [3])
    assert route.distance_m == 250
    assert route.nodes == (1, 2, 3)
    assert route.directed_edges == ((1, 2, straight_key), (2, 3, last_key))
    assert route.geometry.length == route.distance_m
    assert list(route.geometry.coords)[0] == tuple(point(0).coords[0])
    assert route.uses_manual_snap


def test_multisource_selects_reachable_entrance_and_respects_direction():
    graph = graph_with_nodes((0, 0), (100, 0), (350, 0), (10, 0))
    add_arc(graph, 1, 2)
    add_arc(graph, 2, 3)
    add_arc(graph, 4, 1)  # Closest Euclidean entrance, with the edge pointing away.
    distances = distances_to_entrances(graph, [3, 4])
    assert distances[1] == 350
    assert shortest_route(graph, 1, [3, 4]).nodes[-1] == 3
    assert 1 not in distances_to_entrances(graph, [4])
    assert shortest_route(graph, 3, [1]).status == "unreachable"


def test_unreachable_missing_and_coincident_origins():
    graph = graph_with_nodes((0, 0), (100, 0), (300, 0))
    add_arc(graph, 1, 2)
    assert 3 not in distances_to_entrances(graph, [2])
    assert shortest_route(graph, 3, [2]).geometry is None
    assert shortest_route(graph, 77, [2]).status == "missing_origin"
    assert shortest_route(graph, 2, [2]).distance_m == 0
    with pytest.raises(ValueError, match="valid entrance"):
        shortest_route(graph, 1, [99])


def test_comparison_keeps_the_same_entrance_when_a_different_one_is_reachable():
    graph = graph_with_nodes((0, 0), (1, 0), (200, 0))
    add_arc(graph, 2, 1)
    add_arc(graph, 1, 3)
    entrances = gpd.GeoDataFrame({
        "station_id": ["near", "far"], "entrance_id": ["gate-2", "gate-3"], "graph_node_id": [2, 3],
        "verification_status": ["needs_review", "needs_review"], "review_flag": ["no", "no"],
        "review_reason": ["", ""],
    }, geometry=[point(1), point(200)], crs=32643)
    comparison, _, _ = compare_origins(SimpleNamespace(graph=graph, entrances=entrances))
    origin = comparison.iloc[0]
    assert origin.entrance_id == "gate-2" and origin.route_status == "unreachable"
    assert pd.isna(origin.network_m) and pd.isna(origin.circuity_ratio)
    assert origin.nearest_walking_entrance_id == "gate-3" and origin.nearest_walking_m == 200
    assert origin.nearest_walking_status == "reachable"
    total = summarize_comparison(comparison).iloc[0]
    assert total.unreachable_count == 1 and total.unreachable_to_any_entrance_count == 0
    assert total.alternate_only_count == 1


def test_reachable_portion_is_a_suffix_and_nested_by_threshold():
    graph = graph_with_nodes((0, 0), (1100, 0), (1400, 0))
    add_arc(graph, 1, 2)
    add_arc(graph, 2, 3)
    geometries = list(directed_geometries(graph))
    distances = distances_to_entrances(graph, [3], cutoff_m=1200)
    low = reachable_segments(geometries, distances, "station", 800)
    high = reachable_segments(geometries, distances, "station", 1200)
    piece = low.loc[low.coverage_status.eq("partial")].iloc[0]
    assert piece.segment_length_m == pytest.approx(500)
    assert piece.min_network_m == 300
    assert piece.geometry.bounds == pytest.approx((EASTING + 600, NORTHING, EASTING + 1100, NORTHING))
    assert unique_road_length(low) == pytest.approx(800)
    assert unique_road_length(high) == pytest.approx(1200)
    assert high.geometry.union_all().covers(low.geometry.union_all())
    assert low.station_id.eq("station").all() and low.threshold_m.eq(800).all()


def test_back_to_back_reachable_intervals_keep_an_unreachable_middle():
    graph = graph_with_nodes((0, 0), (1000, 0))
    add_arc(graph, 1, 2)
    add_arc(graph, 2, 1)
    segments = reachable_segments(directed_geometries(graph), {1: 0, 2: 0}, "station", 200)
    assert len(segments) == 2 and segments.coverage_status.eq("partial").all()
    assert unique_road_length(segments) == pytest.approx(400)
    assert not segments.geometry.union_all().covers(point(500))


def test_overlapping_reverse_and_parallel_edges_count_once():
    graph = graph_with_nodes((0, 0), (100, 0))
    add_arc(graph, 1, 2)
    add_arc(graph, 2, 1)
    add_arc(graph, 1, 2)
    segments = reachable_segments(directed_geometries(graph), {1: 0, 2: 0}, "station", 150)
    assert len(segments) == 1
    assert segments.contributing_directions.item() == 3
    assert unique_road_length(segments) == 100
    overlapping = gpd.GeoDataFrame(geometry=[
        LineString([point(0), point(50), point(100)]), LineString([point(10), point(140)]),
    ], crs=32643)
    assert unique_road_length(overlapping) == 140


def test_euclidean_buffers_in_metres_and_combined_union():
    entrances = gpd.GeoDataFrame(
        {"station_id": ["a", "a", "b"]},
        geometry=[point(0), point(30), point(600)], crs=32643,
    ).to_crs(4326)
    stations, combined = entrance_buffers(entrances, 800)
    assert stations.crs.to_epsg() == 32643
    assert stations.loc[stations.station_id.eq("b"), "area_m2"].item() == pytest.approx(math.pi * 800**2, rel=0.001)
    assert combined.area_m2.item() < stations.area_m2.sum()
    assert stations.loc[stations.station_id.eq("a"), "entrance_count"].item() == 2


def test_geopackage_round_trip_has_valid_geometry_and_metadata(tmp_path):
    entrances = gpd.GeoDataFrame({"station_id": ["a"]}, geometry=[point(0)], crs=32643)
    stations, combined = entrance_buffers(entrances, 800)
    destination = tmp_path / "buffers.gpkg"
    write_layer(stations, destination, "station_buffers", "MultiPolygon")
    write_layer(combined, destination, "combined_buffer", "MultiPolygon")
    assert list(pyogrio.list_layers(destination)[:, 0]) == ["station_buffers", "combined_buffer"]
    restored = gpd.read_file(destination, layer="station_buffers")
    assert restored.geometry.is_valid.all() and restored.crs.to_epsg() == 32643
    assert restored.station_id.item() == "a"
    assert restored.entrance_links.item() == "provisional"
    assert restored.connector_access.item() == "unverified"


def test_graph_validation_rejects_nonpositive_weights():
    graph = graph_with_nodes((0, 0), (100, 0))
    add_arc(graph, 1, 2)
    graph[1][2][0]["length_m"] = 0
    with pytest.raises(ValueError, match="positive numeric length_m"):
        validate_graph(graph)


def test_station_and_entrance_ids_and_components_agree():
    graph = graph_with_nodes((0, 0), (100, 0))
    add_arc(graph, 1, 2)
    points, components = validate_graph(graph)
    stations = gpd.GeoDataFrame(
        {"station_id": ["a"], "station_name": ["A"]}, geometry=[point(100)], crs=32643,
    )
    entrances = gpd.GeoDataFrame(
        {"station_id": ["a"], "entrance_id": ["entrance-a"], "source_id": ["node/2"],
         "verification_status": ["needs_review"]}, geometry=[point(100)], crs=32643,
    )
    links = pd.DataFrame({
        "station_id": ["a"], "entrance_id": ["entrance-a"], "graph_node_id": [2],
        "component_id": [1], "is_graph_node": ["yes"], "manual_connector_added": ["no"],
        "largest_component_nodes": [2],
    })
    review = pd.DataFrame({
        "station_id": ["a"], "entrance_id": ["entrance-a"], "review_flag": ["yes"],
        "review_reason": ["provisional"],
    })
    result = validate_entrance_links(stations, entrances, graph, points, components, links, review)
    assert result.graph_node_id.item() == 2 and result.review_flag.item() == "yes"
    with pytest.raises(ValueError, match="entrance/station IDs"):
        validate_entrance_links(stations, entrances, graph, points, components, links, review.assign(station_id="b"))
    with pytest.raises(ValueError, match="network component"):
        validate_entrance_links(stations, entrances, graph, points, components, links.assign(component_id=2), review)

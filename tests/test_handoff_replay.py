"""Targeted regression checks for the manually curated network."""


import geopandas as gpd
import networkx as nx
import pandas as pd
import pytest
from shapely.geometry import LineString, Point

from src.reproduce_handoff import link_entrances, replay_network
from src.walking_network import validate_manual_connectors


def fixture_network():
    graph = nx.MultiDiGraph(crs="EPSG:32643")
    a, b, gate = Point(750000, 1400000), Point(750100, 1400000), Point(750040, 1400005)
    for node, point in ((1, a), (2, b)):
        graph.add_node(node, x=point.x, y=point.y, component_id=1)
    line = LineString([a, b])
    for u, v, geometry in ((1, 2, line), (2, 1, line.reverse())):
        graph.add_edge(u, v, edge_id=f"{u}:{v}:0", geometry=geometry, osmid=125,
                       length=100., length_m=100., component_id=1)
    roads = gpd.GeoDataFrame({
        "edge_id": ["1:2:0", "2:1:0"], "u": [1, 2], "v": [2, 1], "key": [0, 0],
        "component_id": [1, 1],
    }, geometry=[line, line.reverse()], crs=32643)
    entrances = gpd.GeoDataFrame(
        {"entrance_id": ["test-gate"], "source_id": ["node/17"], "station_id": [None],
         "verification_status": ["needs_review"]}, geometry=[gate], crs=32643,
    )
    plan = pd.DataFrame({
        "entrance_id": ["test-gate"], "largest_component_edge_id": ["1:2:0"], "largest_component_id": [1],
        "gap_from_entrance_m": [5.0],
    })
    return graph, entrances, roads, plan


def test_handoff_replays_only_the_planned_snap_and_keeps_baseline():
    original, entrances, roads, plan = fixture_network()
    graph, manual = replay_network(original, entrances, roads, plan)
    assert set(original.nodes) == {1, 2}
    assert set(original.edges()) == {(1, 2), (2, 1)}
    assert manual == {"test-gate": 17}
    assert set(graph.edges()) == {(1, -1), (-1, 1), (2, -1), (-1, 2), (17, -1), (-1, 17)}
    assert nx.dijkstra_path_length(graph, 1, 17, weight="length_m") == 45
    assert nx.dijkstra_path_length(graph, 17, 2, weight="length_m") == 65


def test_connector_validation_rejects_a_missing_reverse_or_street_link():
    graph, entrances, roads, plan = fixture_network()
    graph, manual = replay_network(graph, entrances, roads, plan)
    broken = graph.copy()
    broken.remove_edge(-1, 17, 0)
    with pytest.raises(ValueError, match="each direction"):
        validate_manual_connectors(broken, manual)
    graph.remove_edges_from([(-1, 1), (-1, 2)])
    with pytest.raises(ValueError, match="street junction"):
        validate_manual_connectors(graph, manual)


def test_nearest_station_replay_preserves_source_review_status():
    _, entrances, _, _ = fixture_network()
    stations = gpd.GeoDataFrame({"station_id": ["closer", "farther"]},
                                geometry=[Point(750040, 1400000), Point(750100, 1400000)], crs=32643)
    result = link_entrances(entrances, stations)
    assert result.station_id.item() == "closer"
    assert result.distance_to_station_m.item() == 5
    assert result.verification_status.item() == "needs_review"
    assert entrances.station_id.isna().all()

import networkx as nx
import pytest
from shapely.geometry import LineString, Point

from src.accessibility.shortest_paths import distances_to_entrances
from src.final_analysis.accessibility_agreement import reconcile
from src.final_analysis.network_analysis import physical_edge_key
from src.final_analysis.sensitivity_analysis import connector_arcs, edge_cost


def test_physical_edges_preserve_distinct_parallel_roads():
    xy = [(0, 0), (5, 0), (10, 0)]
    a, b = LineString(xy), LineString(xy[::-1])
    c = LineString([(0, 0), (5, 1), (10, 0)])
    assert physical_edge_key(1, 2, a) == physical_edge_key(2, 1, b)
    assert physical_edge_key(1, 2, a) != physical_edge_key(1, 2, c)


def test_edge_link_uses_directed_residual_and_never_walks_backwards():
    line = LineString([(0, 0), (100, 0)])
    point = Point(20, 10)
    assert edge_cost(point, line, [(2, 100, True)], {1: 5, 2: 90}) == pytest.approx(170)
    assert edge_cost(point, line, [(2, 100, True), (1, 100, False)], {1: 5, 2: 90}) == pytest.approx(25)
    assert edge_cost(point, line, [(2, 100, True)], {1: 5}) == float("inf")


def test_removing_valid_connector_pair_preserves_other_routes():
    graph = nx.MultiDiGraph()
    graph.add_edge(1, 2, length_m=100, source="osm")
    graph.add_edge(2, 3, length_m=10, source="manual_snap")
    graph.add_edge(3, 2, length_m=10, source="manual_snap")
    graph.add_edge(2, 4, length_m=40, source="osm")
    pair = connector_arcs(graph, [3, 4])
    base = distances_to_entrances(graph, [3, 4])
    copy = graph.copy()
    copy.remove_edges_from(pair[3])
    after = distances_to_entrances(copy, [3, 4])
    assert base[1] == 110 and after[1] == 140 and graph.number_of_edges() == 4
    with pytest.raises(ValueError, match="disagrees"):
        reconcile(after[1], base[1], "Sample distance")
    graph.remove_edge(3, 2)
    with pytest.raises(ValueError, match="reverse arc pair"):
        connector_arcs(graph, [3, 4])

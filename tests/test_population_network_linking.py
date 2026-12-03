import geopandas as gpd
import networkx as nx
import pandas as pd
from shapely.geometry import Point

from src.population import ALL_STATIONS
from src.population.link_population_network import direct_distances, network_distances, origin_distances, select_nearest_nodes


def test_nearest_candidates_are_surface_nodes_without_bias_towards_routes():
    graph = nx.MultiDiGraph()
    for node, x, component in [(1, 20, 1), (2, 100, 1), (4, 0, 2), (5, -30, 2), (-6, 4, 1), (7, 3, 1), (8, 1, 1)]:
        graph.add_node(node, x=x, y=0, component_id=component)
    graph.add_edge(1, 2, length_m=80, surface_match=True)
    graph.add_edge(4, 5, length_m=30, surface_match=True)
    graph.add_edge(1, -6, length_m=16, surface_match=True)
    graph.add_edge(7, 1, length_m=17, surface_match=True)
    graph.add_edge(8, 1, length_m=19, surface_match=False)
    origins = gpd.GeoDataFrame({
        "cell_id": ["isolated", "reachable", "far", "no_data"],
        "population_status": ["valid", "valid", "valid", "nodata"],
        "population_in_study_area": [20, 10, 50, None],
    }, geometry=[Point(2, 0), Point(18, 0), Point(18, 150), Point(20, 0)], crs=32643)
    entrances = gpd.GeoDataFrame(
        {"station_id": ["x", "x"], "entrance_id": ["gate_a", "gate_b"], "graph_node_id": [2, 7]},
        geometry=[Point(100, 0), Point(3, 0)], crs=32643,
    )
    candidates = select_nearest_nodes(origins, graph, entrances.graph_node_id)
    assert candidates.candidate_node_id.iloc[:3].tolist() == [4, 1, 1]
    assert candidates.loc["isolated", "candidate_component_id"] == 2
    by_node = network_distances(graph, entrances, candidates.candidate_node_id.dropna())
    rows = origin_distances(candidates, by_node, direct_distances(origins, entrances), 100)[ALL_STATIONS]
    assert rows.reachability_status.tolist() == ["linked_no_route", "reachable", "not_linked", "unknown_population"]
    assert rows.loc["reachable", "nearest_entrance_id"] == "gate_a"
    assert rows.loc["reachable", "network_distance_m"] == 80
    assert rows.loc["reachable", "estimated_total_walk_m"] == 82
    assert pd.isna(rows.loc["isolated", "network_distance_m"])
    assert pd.isna(rows.loc["far", "node_id"])


def test_minimum_across_stations_parallel_edges_and_inclusive_thresholds():
    graph = nx.MultiDiGraph()
    graph.add_weighted_edges_from([(1, 3, 805), (1, 3, 790), (2, 4, 1190), (3, 5, 5), (5, 1, 1)],
                                  weight="length_m")
    entrances = gpd.GeoDataFrame(
        {"station_id": ["a", "a", "b"], "entrance_id": ["a1", "a2", "b1"], "graph_node_id": [3, 4, 5]},
        geometry=[Point(30, 0), Point(40, 0), Point(50, 0)], crs=32643,
    )
    indexed = pd.DataFrame({
        "population_in_study_area": [20] * 4, "population_status": ["valid"] * 4,
        "candidate_node_id": [1, 1, 2, 2], "candidate_component_id": [1] * 4,
        "origin_snap_offset_m": [10, 10.001, 10, 10.001],
    })
    network = network_distances(graph, entrances, [1, 2])
    scoped = origin_distances(indexed, network, dict.fromkeys(network, [20] * 4), 100)
    rows = scoped[ALL_STATIONS]
    assert rows.nearest_entrance_id.tolist() == ["a1", "a1", "a2", "a2"]
    assert rows.network_distance_m.tolist() == [790, 790, 1190, 1190]
    assert rows.covered_800m.tolist() == [True, False, False, False]
    assert rows.covered_1200m.tolist() == [True, True, True, False]
    assert scoped["b"].network_distance_m.iloc[0] == 795
    assert pd.isna(scoped["b"].network_distance_m.iloc[2])

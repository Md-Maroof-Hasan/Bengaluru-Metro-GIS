from types import SimpleNamespace

import geopandas as gpd
import networkx as nx
import pandas as pd
from shapely.geometry import Point

from src.population import ALL_STATIONS
from src.population.link_population_network import network_distances
from src.population.sensitivity_analysis import conservative_network, sensitivity_analysis


def test_manual_connector_sensitivity_keeps_nodes_links_and_original_graph():
    graph = nx.MultiDiGraph()
    graph.add_edge(1, 2, source="osm", length_m=600)
    graph.add_edge(2, 3, source="manual_snap", length_m=10)
    graph.add_edge(3, 2, source="manual_snap", length_m=10)
    entrances = gpd.GeoDataFrame({"station_id": ["a"], "entrance_id": ["gate"], "graph_node_id": [3]},
                                geometry=[Point(0, 0)], crs=32643)
    candidates = pd.DataFrame({
        "population_in_study_area": [100, 50, 25, 5], "population_status": ["valid"] * 4,
        "candidate_node_id": [1] * 4, "candidate_component_id": [1] * 4,
        "origin_snap_offset_m": [50, 75, 125, 170],
    })
    baseline = network_distances(graph, entrances, [1])
    copy, removed = conservative_network(graph)
    assert removed == 2
    assert copy.number_of_edges() == 1
    assert list(copy.nodes) == list(graph.nodes)
    study = SimpleNamespace(graph=graph, entrances=entrances)
    table = sensitivity_analysis(study, candidates, baseline, dict.fromkeys(baseline, [400] * 4), [100, 50, 150])
    result = table.loc[table.station_id.eq(ALL_STATIONS) & table.threshold_m.eq(800)]
    assert result.loc[result.scenario.eq("baseline"), "network_population"].tolist() == [100, 150, 175]
    conservative = result.loc[result.scenario.eq("no_manual_connectors")]
    assert conservative.linked_population.tolist() == [100, 150, 175]
    assert conservative.unlinked_population.tolist() == [80, 30, 5]
    assert conservative.network_population.tolist() == [0, 0, 0]
    assert conservative.change_vs_baseline_people.tolist() == [-100, -150, -175]
    assert graph.number_of_edges() == 3
    assert graph[2][3][0]["source"] == "manual_snap"

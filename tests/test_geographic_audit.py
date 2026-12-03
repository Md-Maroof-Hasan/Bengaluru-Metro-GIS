from types import SimpleNamespace

import geopandas as gpd
import networkx as nx
import pandas as pd
import pytest
from shapely.geometry import LineString, Point

from src.final_analysis.geographic_audit import HALASURU_GATE, halasuru_experiment, validate_extension


def test_extent_preserves_directed_arc_geometry_cost_and_access():
    original = nx.MultiDiGraph()
    line = LineString([(0, 0), (20, 0)])
    original.add_edge(1, 2, geometry=line, length_m=20, surface_match=True)
    expanded = original.copy()
    expanded.add_edge(2, 3, geometry=LineString([(20, 0), (22, 0)]), length_m=2, surface_match=True)
    validate_extension(original, expanded)
    expanded[1][2][0]["length_m"] = 21
    with pytest.raises(ValueError, match="changes audited edge"):
        validate_extension(original, expanded)
    expanded.remove_edge(1, 2)
    with pytest.raises(ValueError, match="changes audited edge"):
        validate_extension(original, expanded)


def test_halasuru_removal_isolates_gate_and_keeps_other_gate_routes():
    graph = nx.MultiDiGraph()
    graph.add_node(HALASURU_GATE, x=750000, y=1400000)
    graph.add_node(-1, x=750006, y=1400000)
    graph.add_edge(HALASURU_GATE, -1, source="manual_snap", length_m=6,
                   geometry=LineString([(750000, 1400000), (750006, 1400000)]))
    graph.add_edge(-1, HALASURU_GATE, source="manual_snap", length_m=6)
    graph.add_edge(1, -1, length_m=80)
    graph.add_edge(1, 20, length_m=900)
    entrances = gpd.GeoDataFrame({"graph_node_id": [HALASURU_GATE, 20],
                                  "station_id": ["halasuru", "other"]},
                                 geometry=[Point(750000, 1400000), Point(750900, 1400000)], crs=32643)
    study = SimpleNamespace(graph=graph, entrances=entrances, boundary=entrances, stations=entrances,
                            entrance_nodes=lambda key: tuple(entrances.loc[entrances.station_id.eq(key), "graph_node_id"]))
    weights = pd.DataFrame({"node_id": pd.array([1, None], dtype="Int64"), "origin_snap_offset_m": [10, 161],
                            "population_in_study_area": [100, 60]})
    data = SimpleNamespace(study=study, combined=weights, roads=pd.DataFrame({"origin_id": [1]}))
    table, _, _ = halasuru_experiment(data)
    a, b = table.loc[table.scope.eq("all_stations")].itertuples(index=False)
    assert a.routable_population == b.routable_population == 100
    assert a.population_800m == 100 and b.population_800m == 0
    assert a.population_1200m == b.population_1200m == 100
    assert b.halasuru_gate_component_nodes == 1 and b.isolates == 1
    assert graph.has_edge(HALASURU_GATE, -1)

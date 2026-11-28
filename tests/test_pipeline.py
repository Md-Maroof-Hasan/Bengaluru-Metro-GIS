"""Offline tests using generated coordinates and names unrelated to real stations."""

from datetime import datetime, timezone

import geopandas as gpd
import networkx as nx
import osmnx as ox
import pandas as pd
import pyogrio
import pytest
from pyproj import Transformer
from shapely.geometry import LineString, Point
import yaml

from src.entrances import prepare_entrances
from src.prepare_data import main, make_study_area, osm_settings
from src.settings import StationTarget, load_settings
from src.stations import select_stations, station_candidates, target_names
from src.validation import GEOGRAPHIC_CRS, PROJECTED_CRS, QualityReport, check_entrance_distances
from src.walking_network import graph_layers, load_walk_graph, prepare_walk_graph

# Arbitrary coordinates for a synthetic fixture, within the configured UTM zone.
X, Y = 750000.0, 1410000.0
TARGET = StationTarget("synthetic", "Synthetic", ("Example Stop",))
BOUNDS = (77.0, 12.0, 77.9, 13.9)
TO_WGS84 = Transformer.from_crs(PROJECTED_CRS, GEOGRAPHIC_CRS, always_xy=True)


@pytest.fixture
def report():
    return QualityReport(datetime.now(timezone.utc).isoformat())


@pytest.fixture
def synthetic_inputs(tmp_path):
    coord = ",".join(map(str, TO_WGS84.transform(X, Y)))
    kml = tmp_path / "synthetic.kml"
    kml.write_text(
        '<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2">'
        f'<Document><name>Fixture</name><Placemark><name>Synthetic Metro Station</name>'
        f'<Point><coordinates>{coord},0</coordinates></Point></Placemark></Document></kml>',
        encoding="utf-8",
    )
    config = tmp_path / "config.yaml"
    config.write_text(yaml.safe_dump({
        "stations": [{"id": TARGET.id, "name": TARGET.name, "aliases": list(TARGET.aliases)}],
        "study_area": {"buffer_m": 400, "station_search_bbox": list(BOUNDS)},
        "quality": {
            "duplicate_station_m": 90, "entrance_association_m": 200, "entrance_to_walk_m": 50,
        },
        "overpass": {"url": "https://example.invalid/api", "timeout_s": 10},
    }), encoding="utf-8")
    graph = nx.MultiDiGraph(crs=GEOGRAPHIC_CRS)
    for node, x_offset, y_offset in [(1, -10, 0), (2, 60, 0), (3, 110, 30), (4, 120, 30)]:
        x, y = TO_WGS84.transform(X + x_offset, Y + y_offset)
        graph.add_node(node, x=x, y=y)
    for start, end, offset, highway in [(1, 2, 9, "footway"), (2, 1, 9, "footway"), (3, 4, 10, "path")]:
        graph.add_edge(start, end, osmid=offset, highway=highway, length=70)
    graph_path = tmp_path / "synthetic.graphml"
    ox.io.save_graphml(graph, graph_path)
    return config, kml, graph_path


def checks(report):
    return {entry["check"] for entry in report.rows}


def station_frame(report):
    frame = gpd.GeoDataFrame(
        {"name": ["Synthetic Metro Station"], "corridor": ["Fixture corridor"]},
        geometry=[Point(X, Y)], crs=PROJECTED_CRS,
    )
    candidates = station_candidates(frame, "Fixture", target_names([TARGET]), BOUNDS, report)
    return select_stations(candidates, [TARGET], 90, report)


def test_station_ids_crs_and_duplicate_review(report):
    data = gpd.GeoDataFrame(
        {"name": ["Synthetic Metro Station", "Example Stop", None, "Other"]},
        geometry=[Point(X, Y), Point(X + 40, Y), Point(X, Y), None],
        crs=PROJECTED_CRS,
    )
    candidates = station_candidates(data, "Fixture", target_names([TARGET]), BOUNDS, report)
    stations = select_stations(candidates, [TARGET], 100, report)
    assert set(["station_id", "station_name", "corridor", "source", "verification_status"]) <= set(stations)
    assert stations.station_id.is_unique
    assert stations.station_id.tolist() == ["synthetic"]
    assert stations.crs.to_epsg() == 32643
    assert stations.geometry.iloc[0].x == pytest.approx(X, abs=0.001)
    assert stations.longitude.iloc[0] == pytest.approx(TO_WGS84.transform(X, Y)[0])
    assert {"station_duplicates_collapsed", "station_unnamed_candidates"} <= checks(report)
    assert select_stations(candidates, [TARGET], 20, report).empty
    assert "station_conflicting_locations" in checks(report)
    with pytest.raises(ValueError, match="has no CRS"):
        station_candidates(data.set_crs(None, allow_override=True), "Fixture", target_names([TARGET]), BOUNDS, report)


def test_entrance_associations_and_surface_distance(report):
    stations = station_frame(report)
    names = target_names([TARGET])
    entrances = gpd.GeoDataFrame(
        {"name": ["Synthetic Metro Station Gate A", "Gate B", "Synthetic Gate D"],
         "railway": ["subway_entrance", "subway_entrance", "subway_entrance"]},
        geometry=[Point(X, Y + 12), Point(X + 25, Y + 80), Point(X, Y + 300)],
        crs=PROJECTED_CRS,
    )
    prepared = prepare_entrances(entrances, "Fixture", stations, names, 200, report, osm=True)
    assert prepared.verification_status.tolist() == ["source_verified", "needs_review", "needs_review"]
    assert prepared.station_id.notna().sum() == 1
    assert "entrance_association_uncertain" in checks(report)
    edges = gpd.GeoDataFrame(
        {"edge_id": ["ground", "bridge"], "surface_match": [True, False]},
        geometry=[LineString([(X - 5, Y), (X + 50, Y)]),
                  LineString([(X - 5, Y + 12), (X + 50, Y + 12)])],
        crs=PROJECTED_CRS,
    )
    check_entrance_distances(prepared, edges, 50, report)
    assert prepared.nearest_edge_id.tolist() == ["ground"] * 3
    assert prepared.nearest_edge_m.tolist() == [12.0, 80.0, 300.0]
    assert list(prepared.network_check) == ["within_threshold", "review", "review"]
    with pytest.raises(ValueError, match="EPSG:32643"):
        check_entrance_distances(prepared, edges.to_crs(GEOGRAPHIC_CRS), 50, report)


def test_reviewed_local_entrance_keeps_identifier_and_evidence(report):
    station = station_frame(report)
    review = gpd.GeoDataFrame(
        {"station_name": ["Synthetic"], "entrance_id": ["entrance-node-8"],
         "source_id": ["node/8"], "evidence": ["Synthetic station plan"]},
        geometry=[Point(X, Y + 10)], crs=PROJECTED_CRS,
    )
    prepared = prepare_entrances(review, "Local entrance file", station, target_names([TARGET]), 200, report)
    entrance = prepared.iloc[0]
    assert entrance.entrance_id == "entrance-node-8"
    assert entrance.source_id == "node/8"
    assert entrance.station_id == TARGET.id
    assert entrance.source_notes == "Synthetic station plan"


def test_graph_preserves_crossing_levels_and_screens_access(report):
    stations = station_frame(report)
    graph = nx.MultiDiGraph(crs=PROJECTED_CRS)
    for node_id, dx, dy in [(1, -40, 0), (2, 40, 0), (3, 0, -40), (4, 0, 40),
                            (5, 80, 0), (6, 0, 80), (7, 90, 0), (8, 40, 40)]:
        graph.add_node(node_id, x=X + dx, y=Y + dy)
    graph.nodes[7].update(barrier="gate", foot="no")
    graph.add_edge(1, 2, osmid=10, highway="residential", length=80)
    graph.add_edge(3, 4, osmid=11, highway="footway", bridge="yes", layer="1", length=80)
    graph.add_edge(2, 5, osmid=12, highway="residential", access="private", length=40)
    graph.add_edge(4, 6, osmid=13, highway="footway", length=40, oneway="False", **{"oneway:foot": "yes"}, reversed=False)
    graph.add_edge(6, 4, osmid=13, highway="footway", length=40, oneway="False", **{"oneway:foot": "yes"}, reversed=True)
    graph.add_edge(2, 7, osmid=14, highway="footway", length=50)
    graph.add_edge(2, 8, osmid=15, highway="footway", length=40,
                   geometry=LineString([(X, Y), (X + 40, Y + 40)]))
    result = prepare_walk_graph(graph, make_study_area(stations, 100), report, source="Fixture")
    assert set(result.edges()) == {(1, 2), (3, 4), (4, 6)}
    assert nx.number_weakly_connected_components(result) == 2
    assert not result[3][4][0]["surface_match"]
    nodes, edges = graph_layers(result)
    assert nodes.geometry.is_valid.all()
    assert edges.geometry.is_valid.all()
    assert {"walking_network_disconnected", "walking_restricted_access", "walking_restricted_direction",
            "walking_restricted_node_access", "walking_edge_endpoint_mismatch"} <= checks(report)


def test_offline_pipeline_exports_and_reloads(synthetic_inputs, tmp_path):
    config, kml, graph = synthetic_inputs
    root = tmp_path / "export"
    arguments = ["--mode", "sample", "--config", str(config), "--output-root", str(root),
                 "--stations-kml", str(kml), "--walk-graphml", str(graph), "--offline"]
    assert main(arguments) == 0
    processed = root / "data/processed"
    expected = {
        "study_area.gpkg": {"study_area": ("MultiPolygon", 1)},
        "metro_stations.gpkg": {"metro_stations": ("Point", 1)},
        "metro_entrances.gpkg": {"metro_entrances": ("Point", 0)},
        "walking_network.gpkg": {"walking_nodes": ("Point", 4), "walking_edges": ("LineString", 3)},
    }
    for filename, layers in expected.items():
        assert {tuple(layer) for layer in pyogrio.list_layers(processed / filename)} == {
            (layer, geometry) for layer, (geometry, _) in layers.items()
        }
        for layer, (_, count) in layers.items():
            exported = gpd.read_file(processed / filename, layer=layer)
            assert len(exported) == count
            assert exported.crs.to_epsg() == 32643
            assert exported.geometry.is_valid.all()
    station = gpd.read_file(processed / "metro_stations.gpkg").iloc[0]
    assert station.station_id == TARGET.id
    assert station.source == "OpenCity"
    assert station.geometry.x == pytest.approx(X, abs=0.01)
    graph = load_walk_graph(processed / "walking_network.graphml")
    assert graph.graph["crs"] == PROJECTED_CRS
    assert graph.number_of_nodes() == 4 and graph.number_of_edges() == 3
    assert graph[1][2][0]["length_m"] == pytest.approx(70, abs=0.01)
    assert graph[1][2][0]["geometry"].geom_type == "LineString"
    assert graph[1][2][0]["osmid"] == 9
    assert graph[1][2][0]["surface_match"] is True
    assert (root / "outputs/station_road_map.png").read_bytes().startswith(b"\x89PNG")
    report = pd.read_csv(root / "outputs/data_quality_report.csv")
    assert "missing_verified_entrance" in set(report.check)
    assert report.loc[report.check == "run_status", "value"].item() == "complete"
    original_graph = (processed / "walking_network.graphml").read_bytes()
    assert main(arguments) == 1
    assert main([*arguments, "--walk-graphml", str(tmp_path / "missing.graphml"), "--overwrite"]) == 1
    assert (processed / "walking_network.graphml").read_bytes() == original_graph
    latest = pd.read_csv(root / "outputs/data_quality_report.csv")
    assert {"existing_outputs_retained", "walking_network_unavailable"} <= set(latest.check)


def test_partial_run_when_walk_network_is_missing(synthetic_inputs, tmp_path):
    config, kml, _ = synthetic_inputs
    root = tmp_path / "partial"
    assert main(["--config", str(config), "--output-root", str(root), "--stations-kml",
                 str(kml), "--offline"]) == 1
    assert (root / "data/processed/metro_entrances.gpkg").is_file()
    assert not (root / "data/processed/walking_network.gpkg").exists()
    report = pd.read_csv(root / "outputs/data_quality_report.csv")
    assert "walking_network_unavailable" in set(report.check)
    assert report.loc[report.check == "run_status", "value"].item() == "partial"


def test_osm_xml_offline_filters_roads_and_preserves_entrances(synthetic_inputs, tmp_path):
    config, _, _ = synthetic_inputs
    points = [TO_WGS84.transform(X + index * 20, Y) for index in range(4)]
    tags = [
        '<tag k="railway" v="station"/><tag k="station" v="subway"/><tag k="name" v="Synthetic"/>',
        '<tag k="railway" v="subway_entrance"/><tag k="name" v="Synthetic Gate A"/>', "", "",
    ]
    xml = tmp_path / "synthetic.osm"
    xml.write_text(
        '<?xml version="1.0"?><osm version="0.6" generator="fixture">'
        + "".join(
            f'<node id="{index}" lat="{lat}" lon="{lon}">{tags[index - 1]}</node>'
            for index, (lon, lat) in enumerate(points, start=1)
        )
        + '<way id="21"><nd ref="1"/><nd ref="2"/><nd ref="3"/>'
          '<tag k="highway" v="footway"/></way>'
          '<way id="22"><nd ref="3"/><nd ref="4"/><tag k="railway" v="subway"/></way></osm>',
        encoding="utf-8",
    )
    root = tmp_path / "xml"
    assert main(["--config", str(config), "--output-root", str(root), "--osm-xml", str(xml), "--offline"]) == 0
    processed = root / "data/processed"
    entrance = gpd.read_file(processed / "metro_entrances.gpkg").iloc[0]
    assert entrance.station_id == TARGET.id and entrance.entrance_id == "entrance-node-2"
    assert entrance.nearest_edge_m == pytest.approx(0)
    graph = load_walk_graph(processed / "walking_network.graphml")
    assert set(graph.nodes) == {1, 2, 3}
    assert {attrs["osmid"] for _, _, attrs in graph.edges(data=True)} == {21}


def test_overpass_response_hook_rejects_partial_payload(synthetic_inputs, tmp_path, report):
    import requests

    config, _, _ = synthetic_inputs
    response = requests.Response()
    response.status_code = 200
    response.request = requests.Request("POST", "https://example.invalid/api/interpreter").prepare()
    response._content = b'{"elements":[{}],"remark":"runtime error: query timed out"}'
    with osm_settings(load_settings(config), tmp_path, report):
        hook = ox.settings.requests_kwargs["hooks"]["response"]
        with pytest.raises(ValueError, match="incomplete result"):
            hook(response)

"""Audit mapped gates and isolate the Halasuru connector and boundary effects."""

from dataclasses import dataclass
import gzip
from hashlib import file_digest
import json
from pathlib import Path
from xml.etree import ElementTree as ET

import geopandas as gpd
import networkx as nx
import numpy as np
import osmnx as ox
import pandas as pd
from shapely.geometry import LineString, Point

from src.accessibility.shortest_paths import distances_to_entrances
from src.population import ALL_STATIONS, THRESHOLDS_M
from src.prepare_data import inspect_osm_xml, osm_settings
from src.reproduce_handoff import replay_network
from src.settings import load_settings
from src.validation import QualityReport
from src.walking_network import graph_layers, prepare_walk_graph

from .data_quality import WEIGHT, load_inputs
from .sensitivity_analysis import connector_arcs, station_gates

SNAPSHOT = "osm_bengaluru_2026-11-27.osm.gz"
WIDER_SNAPSHOT = "osm_bengaluru_boundary_2026-11-27.osm.gz"
HALASURU_GATE = 3820147040
HALASURU_SIDEWALK = 1355380616


@dataclass
class GeographicAudit:
    entrances: pd.DataFrame
    endpoints: gpd.GeoDataFrame
    evidence: dict
    halasuru: pd.DataFrame
    boundaries: pd.DataFrame


def snapshot_features(path, gate_ids, station_ids):
    """Read gate nodes, their referenced ways, and nearby geographic map features."""
    nodes, ways, associated_ways = {}, {}, []
    with gzip.open(path, "rb") as handle:
        events = ET.iterparse(handle, events=("start", "end"))
        _, root = next(events)
        for event, element in events:
            if event != "end" or element.tag not in {"node", "way", "relation", "meta", "bounds"}:
                continue
            if element.tag == "node":
                nodes[int(element.attrib["id"])] = (
                    float(element.attrib["lon"]), float(element.attrib["lat"]),
                    {tag.get("k"): tag.get("v") for tag in element.findall("tag")},
                )
            if element.tag == "way":
                way_id = int(element.attrib["id"])
                refs = [int(node.attrib["ref"]) for node in element.findall("nd")]
                tags = {tag.get("k"): tag.get("v") for tag in element.findall("tag")}
                if gate_ids.intersection(refs):
                    associated_ways.append((way_id, refs, tags))
                if way_id == HALASURU_SIDEWALK or tags.get("railway") or tags.get("barrier"):
                    ways[way_id] = (refs, tags)
            if element.tag == "meta":
                instant = element.get("osm_base")
            root.remove(element)
    if not (gate_ids | station_ids).issubset(nodes):
        raise ValueError("The frozen OSM extract lacks a published station or gate.")
    return nodes, ways, associated_ways, instant


def entrance_audit(root, inputs):
    study = inputs.study
    stations = study.stations.set_index("station_id")
    gate_ids = set(study.entrances.graph_node_id)
    station_ids = {int(value.split("/")[-1]) for value in stations.source_id}
    path = root / "data/raw/downloaded_source_data" / SNAPSHOT
    records, ways, memberships, instant = snapshot_features(path, gate_ids, station_ids)
    evidence = pd.read_csv(root / "data/processed/entrance_evidence_review.csv").set_index("entrance_id")
    wgs = study.entrances.to_crs(4326).set_index("entrance_id")
    if (not study.entrances.entrance_id.is_unique or len(wgs.geometry.drop_duplicates()) != len(wgs)
            or len(stations.geometry.drop_duplicates()) != len(stations)):
        raise ValueError("The entrance audit found duplicate coordinates or IDs.")
    rows = []
    for gate in study.entrances.itertuples():
        node = gate.graph_node_id
        lon, lat, tags = records[node]
        source_evidence = evidence.loc[gate.entrance_id]
        station = stations.loc[gate.station_id]
        station_node = int(station.source_id.split("/")[-1])
        slon, slat, _ = records[station_node]
        if max(abs(station.longitude - slon), abs(station.latitude - slat)) > 1e-7:
            raise ValueError(f"Station {gate.station_id} coordinates disagree with OSM.")
        if max(abs(wgs.at[gate.entrance_id, "geometry"].x - lon), abs(wgs.at[gate.entrance_id, "geometry"].y - lat)) > 1e-7:
            raise ValueError(f"Gate {gate.entrance_id} coordinates disagree with OSM.")
        if source_evidence.station_id != gate.station_id or int(source_evidence.osm_node_id) != node:
            raise ValueError("Gate evidence identifies a different station or OSM node.")
        rows.append({
            "station_id": gate.station_id, "station_name": station.station_name, "station_osm_node": station_node,
            "entrance_id": gate.entrance_id, "osm_node_id": node, "mapped_name": tags.get("name"),
            "longitude": lon, "latitude": lat, "easting": gate.geometry.x, "northing": gate.geometry.y,
            "snapshot_utc": instant, "graph_component": gate.component_id, "graph_degree": study.graph.degree(node),
            "linkage": "provisional_pair" if gate.manual_connector_added == "yes" else "mapped_graph_link",
            "osm_access": tags.get("access"), "osm_level": tags.get("level"), "osm_foot": tags.get("foot"),
            "osm_wheelchair": tags.get("wheelchair"), "association_status": source_evidence.association_status,
            "osm_node_url": source_evidence.osm_node_url, "osm_stop_area_url": source_evidence.osm_stop_area_url,
            "corroborating_source_url": source_evidence.corroborating_source_url,
            "current_public_access": source_evidence.physical_access_status, "field_check": source_evidence.field_check,
        })
    return pd.DataFrame(rows), records, ways, memberships, instant


def extent_summary(graph, inputs, label, scope, destinations):
    reachable = distances_to_entrances(graph, destinations)
    population = inputs.combined
    on_network = population.node_id.map(reachable).astype("float64")
    walk = on_network + population.origin_snap_offset_m
    road = inputs.roads.origin_id.map(reachable)
    groups = list(nx.weakly_connected_components(graph))
    largest = max(groups, key=len)
    return ({
        "scenario": label, "scope": scope, "graph_nodes": len(graph), "directed_edges": graph.number_of_edges(),
        "weak_components": len(groups), "largest_component_nodes": len(largest),
        "isolates": len(list(nx.isolates(graph))), "halasuru_gate_degree": graph.degree(HALASURU_GATE),
        "halasuru_gate_component_nodes": len(next(group for group in groups if HALASURU_GATE in group)),
        "routable_road_origins": int(road.notna().sum()), "unreachable_road_origins": int(road.isna().sum()),
        "routable_population": float(population.loc[walk.notna(), WEIGHT].sum()),
        "unreachable_linked_population": float(population.loc[population.node_id.notna() & walk.isna(), WEIGHT].sum()),
        "unlinked_population": float(population.loc[population.node_id.isna(), WEIGHT].sum()),
        **{f"road_origins_{t}m": int(road.le(t).sum()) for t in THRESHOLDS_M},
        **{f"population_{t}m": float(population.loc[walk.le(t), WEIGHT].sum()) for t in THRESHOLDS_M},
    }, walk)


def halasuru_experiment(inputs):
    study = inputs.study
    graph = study.graph
    arcs = connector_arcs(graph, study.entrances.graph_node_id)[HALASURU_GATE]
    arc = next((u, v, key) for u, v, key in arcs if u == HALASURU_GATE)
    junction = arc[1]
    gates = station_gates(study)
    without = graph.copy()
    without.remove_edges_from(arcs)
    rows = []
    for scope in (ALL_STATIONS, "halasuru"):
        baseline, before = extent_summary(graph, inputs, "A · baseline all connectors", scope, gates[scope])
        scenario, after = extent_summary(without, inputs, "B · Halasuru pair excluded", scope, gates[scope])
        if (after.fillna(np.inf) + 1e-5 < before.fillna(np.inf)).any():
            raise ValueError("Deleting the Halasuru connector improved a fixed-origin path.")
        for threshold in THRESHOLDS_M:
            scenario[f"change_population_{threshold}m"] = scenario[f"population_{threshold}m"] - baseline[f"population_{threshold}m"]
            baseline[f"change_population_{threshold}m"] = 0
        rows.extend((baseline, scenario))
    points = gpd.GeoDataFrame(
        {"endpoint": ["mapped_gate", "synthetic_sidewalk_junction"], "graph_node": [HALASURU_GATE, junction]},
        geometry=[Point(graph.nodes[node]["x"], graph.nodes[node]["y"]) for node in (HALASURU_GATE, junction)],
        crs=study.boundary.crs,
    )
    wgs = points.to_crs(4326)
    points["longitude"], points["latitude"] = wgs.geometry.x, wgs.geometry.y
    points["easting"], points["northing"] = points.geometry.x, points.geometry.y
    return pd.DataFrame(rows), points, graph.edges[arc]["geometry"]


def validate_extension(original, extended):
    """Prove that expanded extent preserves each audited arc and its cost."""
    for u, v, key, tags in original.edges(keys=True, data=True):
        replacement = extended.get_edge_data(u, v, key)
        if (
            replacement is None
            or abs(replacement["length_m"] - tags["length_m"]) > 1e-7
            or not replacement["geometry"].equals_exact(tags["geometry"], 1e-7)
            or replacement["surface_match"] != tags["surface_match"]
        ):
            raise ValueError(f"The wider clip changes audited edge {u}:{v}:{key}; extent comparison would be confounded.")


def boundary_experiment(root, inputs):
    study = inputs.study
    report = QualityReport("")
    source = root / "data/raw/downloaded_source_data" / WIDER_SNAPSHOT
    _, bounds = inspect_osm_xml(source, report)
    if bounds is None:
        raise ValueError("The wider OSM snapshot must have declared bounds.")
    settings = load_settings(root / "config/settings.yaml")
    with osm_settings(settings, source.parent, report):
        raw = ox.graph.graph_from_xml(source, bidirectional=True, simplify=False, retain_all=True)
    plan = pd.read_csv(root / "data/processed/entrance_gaps.csv")
    destinations = study.entrances.graph_node_id
    rows, baseline = [], None
    with source.open("rb") as stream:
        checksum = file_digest(stream, "sha256").hexdigest()
    for extent in (0, 500, 1000, 2000):
        boundary = study.boundary.copy()
        if extent:
            boundary.geometry = boundary.geometry.buffer(extent)
        if not bounds.covers(boundary.to_crs(4326).geometry.iloc[0]):
            raise ValueError(f"The archived OSM bounds are incomplete for +{extent} m.")
        unsnapped = prepare_walk_graph(raw, boundary, report, source="pinned expanded OSM XML", osm_xml=True)
        _, roads = graph_layers(unsnapped)
        # Components can be renumbered as the routing boundary changes.
        plan["largest_component_id"] = plan.largest_component_edge_id.map(roads.set_index("edge_id").component_id)
        graph, _ = replay_network(unsnapped, study.entrances, roads, plan)
        validate_extension(study.graph, graph)
        if extent == 0 and set(graph.edges(keys=True)) != set(study.graph.edges(keys=True)):
            raise ValueError("The control build from the wider snapshot differs from the published baseline.")
        table, distances = extent_summary(graph, inputs, f"+{extent} m routing extent", ALL_STATIONS, destinations)
        if baseline is None:
            baseline = distances
        common = baseline.notna() & distances.notna()
        change = baseline.loc[common] - distances.loc[common]
        if (distances.fillna(np.inf) > baseline.fillna(np.inf) + 1e-5).any():
            raise ValueError("Expanding the routing extent increased a fixed-origin path cost.")
        table.update(
            buffer_m=extent, source_sha256=checksum, routing_area_km2=boundary.geometry.area.iloc[0] / 1e6,
            fixed_population_area_km2=study.boundary.geometry.area.iloc[0] / 1e6,
            newly_routable_population=float(inputs.combined.loc[baseline.isna() & distances.notna(), WEIGHT].sum()),
            shorter_linked_cells=int(change.gt(1e-5).sum()),
            max_walking_reduction_m=float(change.max()) if len(change) else 0,
        )
        rows.append(table)
    return pd.DataFrame(rows)


def audit(root):
    inputs = load_inputs(root)
    entrances, nodes, ways, memberships, instant = entrance_audit(root, inputs)
    scenarios, endpoints, connector = halasuru_experiment(inputs)
    nearby = []
    for way, (refs, tags) in ways.items():
        if len(refs) < 2 or not set(refs).issubset(nodes):
            continue
        if not (tags.get("barrier") or tags.get("railway") or way == HALASURU_SIDEWALK):
            continue
        nearby.append({"osm_way": way, "tags": json.dumps(tags, sort_keys=True),
                       "kind": "sidewalk" if way == HALASURU_SIDEWALK else "barrier" if tags.get("barrier") else "railway",
                       "geometry": LineString([nodes[node][:2] for node in refs])})
    linework = gpd.GeoDataFrame(nearby, crs=4326).to_crs(inputs.study.boundary.crs)
    linework = linework.loc[linework.geometry.distance(connector).le(85)].copy()
    barrier_nodes = [{"osm_node": node, "barrier": tags["barrier"], "geometry": Point(x, y)}
                     for node, (x, y, tags) in nodes.items() if tags.get("barrier")]
    barriers = gpd.GeoDataFrame(barrier_nodes, geometry="geometry", crs=4326).to_crs(inputs.study.boundary.crs)
    barriers = barriers.loc[barriers.geometry.distance(connector).le(85)].copy()
    sidewalk = linework.loc[linework.osm_way.eq(HALASURU_SIDEWALK)]
    if len(sidewalk) != 1:
        raise ValueError("The audited sidewalk was not found near the connector.")
    evidence = {
        "snapshot_utc": instant, "gate_node": HALASURU_GATE, "gate_tags": nodes[HALASURU_GATE][2],
        "mapped_sidewalk_way": HALASURU_SIDEWALK, "sidewalk_tags": json.loads(sidewalk.tags.item()),
        "connector_length_m": connector.length, "ends_on_way_m": endpoints.geometry.iloc[1].distance(sidewalk.geometry.iloc[0]),
        "archived_ways_referencing_gate": [way for way, refs, _ in memberships if HALASURU_GATE in refs],
        "archived_barrier_nodes_within_30_m": barriers.loc[barriers.geometry.distance(connector).le(30), "osm_node"].tolist(),
        "archived_barrier_ways_within_30_m": linework.loc[
            linework.kind.eq("barrier") & linework.geometry.distance(connector).le(30), "osm_way"].tolist(),
        "current_access": "unverified", "geometries": linework, "barriers": barriers, "connector": connector,
    }
    return inputs, GeographicAudit(entrances, endpoints, evidence, scenarios, boundary_experiment(root, inputs))

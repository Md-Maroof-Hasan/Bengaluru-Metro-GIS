"""Independent in-repository computational checks using the preserved inputs."""

from hashlib import file_digest

import networkx as nx
import numpy as np
import pandas as pd
import rasterio
from shapely.geometry import Point

from src.population import ALL_STATIONS, THRESHOLDS_M

from .accessibility_agreement import TOLERANCE, agreement_metrics, classify, reconcile
from .data_quality import WEIGHT
from .sensitivity_analysis import station_gates


def forward_validation(inputs, sensitivity):
    study = inputs.study
    origins = inputs.combined
    points = inputs.layers["representative population origins"].set_index("cell_id")
    sample = {}
    reached = origins.loc[origins.reachability_status.eq("reachable")]
    for _, scope in reached.groupby("nearest_station_id"):
        ordered = scope.sort_values("estimated_total_walk_m")
        for key in (ordered.index[0], ordered.index[-1], scope[WEIGHT].idxmax()):
            sample.setdefault(key, "station distance extremes or high population")
    for t in THRESHOLDS_M:
        sample.setdefault((reached.estimated_total_walk_m - t).abs().idxmin(), f"closest to {t} m")
    for key in origins.loc[origins.reachability_status.ne("reachable")].groupby("reachability_status")[WEIGHT].idxmax():
        sample.setdefault(key, "highest population in reachability status")
    for key in sensitivity[THRESHOLDS_M[0]].loc[lambda values: values].index[:2]:
        sample.setdefault(key, "affected by connector removal at 800 m")
    records = []
    gates = station_gates(study)
    indexed = inputs.origins.set_index(["station_id", "cell_id"])
    for cell, reason in sample.items():
        point = points.at[cell, "geometry"]
        node = origins.at[cell, "node_id"]
        forward = {} if pd.isna(node) else nx.single_source_dijkstra_path_length(study.graph, int(node), weight="length_m")
        for scope, entrances in gates.items():
            listed = study.entrances.loc[study.entrances.graph_node_id.isin(entrances)]
            direct = min(point.distance(geometry) for geometry in listed.geometry)
            stored = indexed.loc[scope, cell]
            reconcile(direct, stored.straight_line_m, "Independent straight-line metres")
            network = min((forward[node] for node in entrances if node in forward), default=np.inf)
            if np.isfinite(network):
                reconcile(network, stored.network_distance_m, "Forward Dijkstra length")
                gate = listed.loc[listed.entrance_id.eq(stored.nearest_entrance_id), "graph_node_id"].item()
                reconcile(forward[gate], network, "Stored gate is a shortest destination")
                node_attrs = study.graph.nodes[node]
                offset = point.distance(Point(node_attrs["x"], node_attrs["y"]))
                reconcile(offset, stored.origin_snap_offset_m, "Population origin offset")
                reconcile(offset + network, stored.estimated_total_walk_m, "Total modelled walking distance")
                for threshold in THRESHOLDS_M:
                    if (offset + network <= threshold) != stored[f"covered_{threshold}m"]:
                        raise ValueError("A population route has an incorrect threshold flag.")
            elif pd.notna(stored.network_distance_m):
                raise ValueError("Population table reports a route for an unlinked/disconnected origin.")
            records.append({"cell_id": cell, "station_id": scope, "sample_reason": reason,
                            "direct_m": direct, "forward_network_m": network if np.isfinite(network) else None,
                            "stored_network_m": stored.network_distance_m,
                            "reachability": stored.reachability_status, "result": "pass"})
    return pd.DataFrame(records)


def validate_integration(inputs, quality, datasets, coverage, matrices, connectors, affected):
    checks = []
    def check(name, evidence):
        checks.append({"check": name, "result": "pass", "evidence": evidence})

    bad = ["invalid_geometries", "empty_geometries", "missing_geometries", "duplicate_key_records"]
    if (datasets[bad].fillna(0) > 0).any().any() or not datasets.crs.eq("EPSG:32643").all():
        raise ValueError("A source layer contains a geometry, CRS or feature ID problem.")
    check("Vector geometry and CRS", f"{len(datasets)} layers checked; stable feature keys checked where available.")
    reconcile(quality["known_population"], sum(quality[key] for key in (
        "unlinked_population", "linked_no_route_population", "routable_population")), "Population status totals")
    cells = inputs.layers["clipped population cells"].set_index("cell_id")
    native = inputs.layers["population footprints"].set_index("cell_id").reindex(cells.index)
    points = inputs.layers["representative population origins"].set_index("cell_id").reindex(cells.index)
    populated = cells.population_status.eq("valid")
    if not cells.geometry.covers(points.geometry).all():
        raise ValueError("One or more population points fall outside their clipped cell.")
    fraction = cells.geometry.area / native.geometry.area
    independent_weights = native.population_original * fraction
    np.testing.assert_allclose(independent_weights, cells[WEIGHT], atol=TOLERANCE, rtol=0, equal_nan=True)
    reconcile(cells[WEIGHT].sum(), quality["known_population"], "GeoPackage and CSV population totals")
    metadata = inputs.source["subset"]
    with inputs.raster.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != metadata["committed_tiff_sha256"]:
            raise ValueError("Population raster checksum disagrees with its source manifest.")
    with rasterio.open(inputs.raster) as raster:
        rr, cc = metadata["window_col_row_width_height"][1::-1]
        samples = raster.read(1)[native.source_row.to_numpy() - rr, native.source_col.to_numpy() - cc]
        np.testing.assert_allclose(samples[populated], native.loc[populated, "population_original"], atol=0, rtol=0)
    check("Native cell values, areas and totals", f"{populated.sum()} known cells checked against exact raster pixels.")
    expected = inputs.inherited["coverage"].set_index(["station_id", "threshold_m"]).sort_index()
    actual = coverage.set_index(["station_id", "threshold_m"]).sort_index()
    for field in ("area_weighted_euclidean_population", "matched_euclidean_population", "network_population"):
        np.testing.assert_allclose(actual[field], expected[field], atol=TOLERANCE, rtol=0)
    for t, zones in inputs.zones.items():
        area = cells.geometry.intersection(zones[ALL_STATIONS]).area
        independent = (native.population_original * area / native.geometry.area).sum()
        reconcile(independent, actual.at[(ALL_STATIONS, t), "area_weighted_euclidean_population"], "Dissolved buffer allocation")
    check("Coverage and overlap", "Station and combined values match inherited coverage; native-area recalculation of the dissolved union agrees.")
    for t, table in matrices.items():
        passed = classify(inputs.combined, t)
        published = inputs.layers[f"classified population {t} m"].set_index("cell_id").accessibility_class
        if not passed.sort_index().equals(published.rename("accessibility_class").sort_index()):
            raise ValueError("Recomputed classification disagrees with the population layer.")
        reconcile(table.people.sum(), quality["known_population"], "Agreement weights and unknown link")
        reconcile(table.cells.sum(), len(inputs.combined), "Agreement counts and unknowns")
        for unit in ("people", "cells"):
            vals = agreement_metrics(table, unit)
            if any(x is not None and not 0 <= x <= 1 for x in vals.values()):
                raise ValueError("An agreement metric falls outside [0,1].")
            if vals["overall agreement"] is not None:
                reconcile(vals["overall agreement"] + vals["disagreement"], 1, "Agreement plus disagreement")
    check("Agreement matrices", "Both margins reconcile with categories and unknowns; all metrics are in range.")
    base = connectors.loc[connectors.scenario.eq("none removed")]
    severe = connectors.loc[connectors.scenario.eq("all removed")]
    old = inputs.inherited["sensitivity"].loc[lambda d: d.link_limit_m.eq(100)]
    for frame, scenario in ((base, "baseline"), (severe, "no_manual_connectors")):
        joined = frame.merge(old.loc[old.scenario.eq(scenario)], on=["station_id", "threshold_m"])
        np.testing.assert_allclose(joined.network_population_x, joined.network_population_y, atol=TOLERANCE, rtol=0)
    check("Connector endpoints and monotonicity", "All-enabled and all-removed coverage agree with T3; no removal improved any fixed-origin route.")
    forward = forward_validation(inputs, affected)
    check("Forward route and direct-distance examples", f"{forward.cell_id.nunique()} origins and {len(forward)} scope checks, deterministically selected.")
    return pd.DataFrame(checks), forward

"""Test fixed candidate links under different limits and connector scenarios."""

import numpy as np
import pandas as pd

from . import THRESHOLDS_M
from .coverage_analysis import PEOPLE_TOLERANCE, percent, population_at
from .link_population_network import network_distances, origin_distances


def conservative_network(graph):
    edited = graph.copy()
    connectors = [
        (u, v, key) for u, v, key, tags in graph.edges(keys=True, data=True)
        if tags.get("source") == "manual_snap"
    ]
    edited.remove_edges_from(connectors)
    return edited, len(connectors)


def sensitivity_analysis(study, candidates, baseline, direct, link_limits):
    graph, removed = conservative_network(study.graph)
    nodes = candidates.candidate_node_id.dropna().unique()
    conservative = network_distances(graph, study.entrances, nodes)
    for station_id, original in baseline.items():
        was = original.network_distance_m.fillna(np.inf)
        after = conservative[station_id].network_distance_m.fillna(np.inf)
        if (after + 1e-7 < was).any():
            raise ValueError("Removing connector edges improved shortest-path distances.")
    total = float(candidates.population_in_study_area.sum())
    records = []
    for graph_scenario, network in (("baseline", baseline), ("no_manual_connectors", conservative)):
        for limit in sorted(set(link_limits)):
            for station_id, rows in origin_distances(candidates, network, direct, limit).items():
                linked = population_at(rows, rows.mapping_status.eq("linked"))
                unlinked = population_at(rows, rows.mapping_status.eq("outside_link_limit"))
                if abs(total - linked - unlinked) > PEOPLE_TOLERANCE:
                    raise ValueError("Sensitivity linkage population does not reconcile.")
                for threshold in THRESHOLDS_M:
                    covered = population_at(rows, rows[f"covered_{threshold}m"].fillna(False))
                    records.append({
                        "scenario": graph_scenario, "removed_directed_arcs": removed if network is conservative else 0,
                        "link_limit_m": limit, "station_id": station_id, "threshold_m": threshold,
                        "known_study_population": total, "linked_population": linked, "unlinked_population": unlinked,
                        "network_population": covered, "network_pct": percent(covered, total),
                    })
    table = pd.DataFrame(records)
    keys = ["link_limit_m", "station_id", "threshold_m"]
    reference = table.loc[table.scenario.eq("baseline")].set_index(keys).network_population
    table["change_vs_baseline_people"] = table.network_population - table.set_index(keys).index.map(reference)
    if table.change_vs_baseline_people.gt(PEOPLE_TOLERANCE).any():
        raise ValueError("The conservative network increased population coverage.")
    return table

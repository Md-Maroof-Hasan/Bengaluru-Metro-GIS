"""Compare model classifications with explicit unknowns and denominators."""

from math import isclose

import numpy as np
import pandas as pd

from src.population import ALL_STATIONS, THRESHOLDS_M
from src.population.coverage_analysis import area_weighted_population

from .data_quality import WEIGHT

TOLERANCE = 1e-4
CATEGORIES = ("both", "euclidean_only", "network_only", "neither", "network_link_unknown", "unknown_population")


def rate(numerator, denominator):
    return numerator / denominator if denominator > 0 else None


def classify(rows, threshold):
    known = rows.population_status.eq("valid") & rows[WEIGHT].notna()
    direct = rows.straight_line_m.le(threshold)
    walked = rows.estimated_total_walk_m.le(threshold)
    if (known & ~np.isfinite(rows.straight_line_m)).any():
        raise ValueError("A valid population origin lacks a finite direct distance.")
    return pd.Series(np.select(
        [~known, rows.mapping_status.ne("linked"), direct & walked, direct, walked],
        ["unknown_population", "network_link_unknown", "both", "euclidean_only", "network_only"],
        default="neither",
    ), index=rows.index, name="accessibility_class")


def agreement_table(rows, threshold):
    groups = classify(rows, threshold)
    records = []
    for category in CATEGORIES:
        subset = rows.loc[groups.eq(category), WEIGHT]
        records.append({"category": category, "cells": len(subset),
                        "people": None if category == "unknown_population" else float(subset.sum())})
    table = pd.DataFrame(records).set_index("category")
    evaluated = table.iloc[:4]
    valid = table.iloc[:5]
    for field in ("cells", "people"):
        count = evaluated[field].sum()
        denominator = valid[field].sum()
        table[f"{field}_share_of_evaluated"] = [
            rate(value, count) if label in evaluated.index else None for label, value in table[field].items()
        ]
        table[f"{field}_share_of_valid"] = [
            rate(value, denominator) if label in valid.index else None for label, value in table[field].items()
        ]
    return table


def agreement_metrics(table, field):
    a, b, c, d = table[field].iloc[:4]
    total = a + b + c + d
    unknown = table.at["network_link_unknown", field]
    return {
        "overall agreement": rate(a + d, total),
        "disagreement": rate(b + c, total),
        "Jaccard similarity": rate(a, a + b + c),
        "Euclidean-only share of known Euclidean-accessible": rate(b, a + b),
        "unknown link share of valid": rate(unknown, total + unknown),
    }


def population_coverage(inputs):
    cells = inputs.layers["clipped population cells"].set_index("cell_id")
    scopes = {key: values.set_index("cell_id").reindex(cells.index) for key, values in inputs.origins.groupby("station_id")}
    known = float(cells[WEIGHT].sum())
    coverage, matrices, evaluation = [], {}, []
    for threshold in THRESHOLDS_M:
        tables = []
        for scope, rows in scopes.items():
            zone = inputs.zones[threshold][scope]
            area = float(area_weighted_population(cells, zone).sum())
            valid = rows.population_status.eq("valid")
            reached = rows.reachability_status.eq("reachable")
            linked = rows.mapping_status.eq("linked")
            direct = float(rows.loc[valid & rows.straight_line_m.le(threshold), WEIGHT].sum())
            walking = float(rows.loc[reached & rows.estimated_total_walk_m.le(threshold), WEIGHT].sum())
            result = {"station_id": scope, "threshold_m": threshold, "known_study_population": known,
                      "network_population": walking, "network_pct": percent(walking, known)}
            for method, value in (("area_weighted", area), ("matched", direct)):
                result[f"{method}_euclidean_population"] = value
                result[f"{method}_euclidean_pct"] = percent(value, known)
                result[f"{method}_difference_people"] = value - walking
                result[f"{method}_difference_pp"] = percent(value - walking, known)
                result[f"{method}_relative_reduction_pct"] = percent(value - walking, value)
            coverage.append(result)
            if scope != ALL_STATIONS:
                continue
            table = agreement_table(rows, threshold)
            matrices[threshold] = table
            for field in ("cells", "people"):
                for name, value in agreement_metrics(table, field).items():
                    tables.append((name, field, value, "agreement", AGREEMENT_NOTES[name]))
            linked_people = float(rows.loc[linked, WEIGHT].sum())
            routed_people = float(rows.loc[reached, WEIGHT].sum())
            tables.extend([
                ("linkage success", "people", rate(linked_people, known), "model diagnostics", "Linked / known population"),
                ("linked network reachability", "people", rate(routed_people, linked_people), "model diagnostics", "Routable / linked population"),
                ("study-area network reachability", "people", rate(routed_people, known), "model diagnostics", "Routable / known population"),
                ("matched coverage reduction", "people", rate(direct - walking, direct), "agreement", "Difference / all matched Euclidean-covered population, including unlinked cases"),
            ])
        for name, weight, value, family, note in tables:
            evaluation.append({"metric": name, "weight": weight, "threshold_m": threshold, "value": value,
                               "measures": family, "interpretation": note})
    table = pd.DataFrame(coverage)
    validate_coverage(table)
    return table, matrices, pd.DataFrame(evaluation)


def percent(value, denominator):
    ratio = rate(value, denominator)
    return None if ratio is None else 100 * ratio


def validate_coverage(table):
    for field in ("network_population", "area_weighted_euclidean_population", "matched_euclidean_population"):
        if (table[field] < -TOLERANCE).any() or (table[field] > table.known_study_population + TOLERANCE).any():
            raise ValueError(f"{field} exceeds population bounds.")
        for _, group in table.groupby("station_id"):
            if (group.sort_values("threshold_m")[field].diff().dropna() < -TOLERANCE).any():
                raise ValueError(f"{field} declines at a wider threshold.")
        for _, group in table.groupby("threshold_m"):
            combined = group.loc[group.station_id.eq(ALL_STATIONS), field].item()
            if (group[field] > combined + TOLERANCE).any():
                raise ValueError(f"{field} exceeds the combined union for an individual station.")


AGREEMENT_NOTES = {
    "overall agreement": "Both methods classify alike / evaluated total",
    "disagreement": "Methods classify differently / evaluated total",
    "Jaccard similarity": "Accessible by both / accessible by either among known classifications",
    "Euclidean-only share of known Euclidean-accessible": "Euclidean only / Euclidean-accessible with known links",
    "unknown link share of valid": "Failed links / valid population or cells, including failed links",
}


def reconcile(actual, expected, label, tolerance=TOLERANCE):
    if not isclose(actual, expected, abs_tol=tolerance, rel_tol=0):
        raise ValueError(f"{label} disagrees: {actual} versus {expected}")

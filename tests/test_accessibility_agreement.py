import pandas as pd
import pytest

from src.final_analysis.accessibility_agreement import agreement_metrics, agreement_table, classify


def trial_origins():
    return pd.DataFrame({
        "population_status": ["valid"] * 6 + ["nodata", "valid"],
        "population_in_study_area": [8, 20, 2, 40, 6, 0, None, None],
        "mapping_status": ["linked"] * 4 + ["outside_link_limit", "linked", "unknown_population", "linked"],
        "straight_line_m": [750, 800, 900, 900, 50, 900, None, 0],
        "estimated_total_walk_m": [800, 1000, 799, None, None, 900, None, 0],
    })


def test_cells_people_and_unknown_classifications():
    rows = trial_origins()
    assert classify(rows, 800).tolist() == [
        "both", "euclidean_only", "network_only", "neither", "network_link_unknown",
        "neither", "unknown_population", "unknown_population",
    ]
    table = agreement_table(rows, 800)
    assert table.cells.tolist() == [1, 1, 1, 2, 1, 2]
    assert table.people.iloc[:5].tolist() == [8, 20, 2, 40, 6]
    assert pd.isna(table.at["unknown_population", "people"])
    assert table.people.sum() == 76
    assert table.cells_share_of_evaluated.iloc[:4].sum() == pytest.approx(1)
    assert pd.isna(table.at["network_link_unknown", "people_share_of_evaluated"])
    assert agreement_metrics(table, "cells")["Jaccard similarity"] == pytest.approx(1 / 3)
    assert agreement_metrics(table, "people")["overall agreement"] == pytest.approx(48 / 70)
    assert agreement_metrics(table, "people")["unknown link share of valid"] == pytest.approx(6 / 76)


def test_zero_denominators_are_reported_as_missing():
    table = agreement_table(trial_origins().iloc[[4, 6]], 800)
    assert agreement_metrics(table, "cells")["overall agreement"] is None
    assert agreement_metrics(table, "people")["Jaccard similarity"] is None
    assert agreement_metrics(table, "people")["unknown link share of valid"] == 1

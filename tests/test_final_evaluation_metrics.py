from types import SimpleNamespace

import geopandas as gpd
import pandas as pd
import pytest
from shapely import box

from src.final_analysis.accessibility_agreement import percent, population_coverage, validate_coverage
from src.population import ALL_STATIONS


def test_dissolved_population_and_coverage_difference():
    cells = gpd.GeoDataFrame({"cell_id": ["a", "b"], "population_in_study_area": [100, 50],
                              "study_area_m2": [100, 100]},
                             geometry=[box(0, 0, 10, 10), box(10, 0, 20, 10)], crs=32643)
    rows = pd.DataFrame({"cell_id": ["a", "b"], "population_status": ["valid", "valid"],
                         "population_in_study_area": [100, 50], "straight_line_m": [700, 800],
                         "estimated_total_walk_m": [800, 1200], "mapping_status": ["linked", "linked"],
                         "reachability_status": ["reachable", "reachable"]})
    left, right = box(0, 0, 15, 10), box(5, 0, 20, 10)
    zones = {"left": left, "right": right, ALL_STATIONS: left.union(right)}
    inputs = SimpleNamespace(layers={"clipped population cells": cells}, zones={800: zones, 1200: zones},
                             origins=pd.concat([rows.assign(station_id=key) for key in zones]))
    table, _, _ = population_coverage(inputs)
    combined = table.loc[table.station_id.eq(ALL_STATIONS)]
    assert combined.area_weighted_euclidean_population.tolist() == [150, 150]
    assert combined.network_population.tolist() == [100, 150]
    assert combined.matched_difference_people.tolist() == [50, 0]
    assert combined.matched_difference_pp.iloc[0] == pytest.approx(100 / 3)
    broken = table.copy()
    broken.loc[broken.station_id.eq("left"), "network_population"] = 160
    with pytest.raises(ValueError, match="exceeds population"):
        validate_coverage(broken)
    assert percent(0, 0) is None


def test_threshold_nesting_and_individual_versus_combined():
    dataset = pd.DataFrame({
        "station_id": [ALL_STATIONS, ALL_STATIONS, "st", "st"],
        "threshold_m": [800, 1200, 800, 1200], "known_study_population": [30] * 4,
        "network_population": [10, 20, 5, 19],
        "area_weighted_euclidean_population": [8, 15, 1, 10],
        "matched_euclidean_population": [12, 20, 6, 16],
    })
    validate_coverage(dataset)
    with pytest.raises(ValueError, match="declines"):
        validate_coverage(dataset.assign(network_population=[20, 10, 5, 9]))
    with pytest.raises(ValueError, match="combined union"):
        validate_coverage(dataset.assign(network_population=[10, 20, 5, 22]))

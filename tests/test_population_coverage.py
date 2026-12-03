import geopandas as gpd
import pandas as pd
import pytest
from shapely import box

from src.population import ALL_STATIONS
from src.population.coverage_analysis import classify_origins, compare_coverage, validate_metrics
from src.population.run_analysis import options, validate_destination, write_layer


def test_overlapping_stations_are_dissolved_and_status_totals_reconcile():
    cells = gpd.GeoDataFrame({
        "population_in_study_area": [100, 50, None], "study_area_m2": [100, 100, 100],
    }, geometry=[box(0, 0, 10, 10), box(10, 0, 20, 10), box(20, 0, 30, 10)], crs=32643)
    rows = pd.DataFrame({
        "population_in_study_area": [100, 50, None], "population_status": ["valid", "valid", "nodata"],
        "straight_line_m": [400, 600, 1000], "mapping_status": ["linked", "outside_link_limit", "unknown_population"],
        "reachability_status": ["reachable", "not_linked", "unknown_population"],
        "estimated_total_walk_m": [900, None, None],
        "covered_800m": pd.Series([False, None, None], dtype="boolean"),
        "covered_1200m": pd.Series([True, None, None], dtype="boolean"),
    })
    left, right = box(0, 0, 8, 10), box(4, 0, 14, 10)
    zones = {"left": left, "right": right, ALL_STATIONS: left.union(right)}
    metrics, allocation = compare_coverage(cells, dict.fromkeys(zones, rows), {800: zones, 1200: zones})
    combined = metrics.loc[metrics.station_id.eq(ALL_STATIONS)].set_index("threshold_m")
    assert combined.area_weighted_euclidean_population.tolist() == [120, 120]
    assert allocation[ALL_STATIONS, 800].iloc[:2].tolist() == [100, 20]
    assert pd.isna(allocation[ALL_STATIONS, 800].iloc[2])
    assert combined.matched_euclidean_population.tolist() == [150, 150]
    assert combined.network_population.tolist() == [0, 100]
    assert combined.network_link_unknown_population.tolist() == [50, 50]
    assert combined.euclidean_only_population.tolist() == [100, 0]
    assert combined.unknown_population_cells.tolist() == [1, 1]
    broken = metrics.copy()
    broken.loc[broken.station_id.eq("left"), "area_weighted_euclidean_population"] = 145
    with pytest.raises(ValueError, match="exceeds the combined"):
        validate_metrics(broken)
    broken = metrics.copy()
    broken.loc[broken.threshold_m.eq(1200), "area_weighted_euclidean_population"] = 80
    with pytest.raises(ValueError, match="decreased"):
        validate_metrics(broken)


def test_network_only_is_preserved_for_review():
    rows = pd.DataFrame({
        "population_status": ["valid", "nodata"], "straight_line_m": [900, 500],
        "mapping_status": ["linked", "unknown_population"],
        "covered_800m": pd.Series([True, None], dtype="boolean"),
    })
    assert classify_origins(rows, 800).tolist() == ["network_only", "unknown_population"]


def test_gpkg_round_trip_and_output_overwrite_guard(tmp_path):
    path = tmp_path / "population_grid.gpkg"
    points = gpd.GeoDataFrame({"cell_id": ["cell"]}, geometry=[box(0, 0, 10, 10)], crs=32643)
    write_layer(points, path, "population_grid", "MultiPolygon", "test")
    loaded = gpd.read_file(path, layer="population_grid")
    assert loaded.crs.to_epsg() == 32643
    assert loaded.geometry.is_valid.all()
    assert loaded.cell_id.tolist() == ["cell"]
    args = ["--offline", "--results-dir", str(tmp_path), "--maps-dir", str(tmp_path / "maps")]
    with pytest.raises(ValueError, match="Completed population outputs already exist"):
        validate_destination(options(args))
    validate_destination(options([*args, "--overwrite"]))

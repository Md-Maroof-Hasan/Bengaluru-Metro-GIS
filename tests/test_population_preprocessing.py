import geopandas as gpd
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from shapely import box

from src.population.preprocess_population import COUNT, DENSITY, preprocess_population


def area(west=750050, east=750450):
    return gpd.GeoDataFrame(geometry=[box(west, 1399900, east, 1400000)], crs=32643)


def raster(tmp_path, values, units=COUNT, *, crs="EPSG:32643", transform=None):
    path = tmp_path / "counts.tif"
    origin = transform or from_origin(750000, 1400000, 100, 100)
    values = np.asarray(values, dtype="float64")
    with rasterio.open(path, "w", driver="GTiff", count=1, width=values.shape[1],
                       height=values.shape[0], dtype=values.dtype, crs=crs, nodata=-200,
                       transform=origin) as target:
        target.write(values, 1)
        target.update_tags(population_units=units, population_year=2025, source_tile="test",
                           source_row_offset=20, source_col_offset=10)
    return path


def test_partial_cells_zero_and_missing_population_are_distinct(tmp_path):
    path = raster(tmp_path, [[50, 0, -200, -1]])
    result = preprocess_population(path, area(), 2025)
    grid = result.footprints
    assert grid.cell_id.tolist() == [f"2025-test-r20-c{i}" for i in range(10, 14)]
    assert grid.population_status.tolist() == ["valid", "valid", "nodata", "invalid"]
    assert grid.study_area_fraction.tolist() == [0.5, 1, 1, 1]
    assert grid.population_original.iloc[:2].tolist() == [50, 0]
    assert grid.population_original.iloc[2:].isna().all()
    assert result.quality["known_population"] == 25
    assert result.quality["zero_population_cells"] == 1
    assert result.quality["unknown_cell_area_m2"] == 20000
    assert result.quality["outside_raster_area_m2"] == 5000
    assert result.study_cells.geometry.covers(result.origins.geometry).all()
    assert grid.geometry.area.tolist() == [10000] * 4


def test_density_converts_to_population_count_and_metadata_is_checked(tmp_path):
    path = raster(tmp_path, [[10000, 20000]], DENSITY)
    result = preprocess_population(path, area(east=750200), 2025, DENSITY)
    assert result.footprints.population_original.tolist() == [100, 200]
    assert result.quality["known_population"] == 250
    with pytest.raises(ValueError, match="disagrees with requested"):
        preprocess_population(path, area(), 2025, COUNT)
    with pytest.raises(ValueError, match="year disagrees"):
        preprocess_population(path, area(), 2020, DENSITY)


def test_count_is_preserved_when_geographic_cell_footprints_are_projected(tmp_path):
    path = raster(tmp_path, [[100, 200]], crs="EPSG:4326", transform=from_origin(77.64, 12.97, 0.001, 0.001))
    region = gpd.GeoDataFrame(geometry=[box(77.639, 12.968, 77.643, 12.971)], crs=4326)
    first = preprocess_population(path, region.to_crs(32643), 2025)
    second = preprocess_population(path, region.to_crs(32643), 2025)
    assert first.footprints.crs.to_epsg() == 32643
    assert first.quality["resolution_native"] == [0.001, 0.001]
    assert first.quality["known_population"] == pytest.approx(300)
    assert first.footprints.equals(second.footprints)
    with pytest.raises(ValueError, match="must be transformed to EPSG:32643"):
        preprocess_population(path, region, 2025)


def test_raster_without_crs_is_rejected(tmp_path):
    path = raster(tmp_path, [[50]], crs=None)
    with pytest.raises(ValueError, match="valid horizontal CRS"):
        preprocess_population(path, area(), 2025)

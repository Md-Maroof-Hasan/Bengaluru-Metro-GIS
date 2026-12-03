"""Turn native raster cells into projected footprints and study-area allocations."""

from dataclasses import dataclass
from math import ceil, floor

import geopandas as gpd
import numpy as np
from pyproj import CRS
import rasterio
from rasterio.warp import transform_bounds
from rasterio.windows import Window, from_bounds
from shapely import box, segmentize

from src.validation import PROJECTED_CRS, validate_layer

COUNT = "people_per_cell"
DENSITY = "people_per_km2"
AREA_TOLERANCE_M2 = 0.03


@dataclass
class PopulationGrid:
    footprints: gpd.GeoDataFrame
    study_cells: gpd.GeoDataFrame
    origins: gpd.GeoDataFrame
    quality: dict


def sample_window(source, bounds):
    raster_bounds = transform_bounds(PROJECTED_CRS, source.crs, *bounds, densify_pts=41)
    window = from_bounds(*raster_bounds, transform=source.transform)
    left, top = max(0, floor(window.col_off)), max(0, floor(window.row_off))
    right = min(source.width, ceil(window.col_off + window.width))
    bottom = min(source.height, ceil(window.row_off + window.height))
    if right <= left or bottom <= top:
        raise ValueError("The population raster does not overlap the study area.")
    return Window(left, top, right - left, bottom - top)


def validate_raster(source, year, units):
    if source.crs is None or not (source.crs.is_geographic or source.crs.is_projected):
        raise ValueError("The population raster needs a valid horizontal CRS.")
    transform = source.transform
    if source.count != 1 or transform.b or transform.d or transform.a <= 0 or transform.e >= 0:
        raise ValueError("Supply a single-band, north-up population raster with positive cell sizes.")
    tags = source.tags()
    if "population_year" in tags and int(tags["population_year"]) != year:
        raise ValueError("Population year disagrees with the raster metadata.")
    if source.scales[0] != 1 or source.offsets[0] != 0:
        raise ValueError("Supply unscaled population values with no band offset.")
    # GDAL's native band unit and our acquisition tag can use different spellings.
    unit_labels = [
        label for label in (
            tags.get("population_units"), tags.get("units"), source.units[0],
        ) if label is not None and str(label).strip()
    ]
    for label in unit_labels:
        normalized = label.strip().lower().replace(" ", "_")
        known_count = {"people_per_cell", "persons_per_cell", "population_count", "people", "persons"}
        known_density = {"people_per_km2", "persons_per_km2", "people/km2", "people/km²"}
        valid_labels = known_count if units == COUNT else known_density
        if normalized not in valid_labels:
            raise ValueError(f"Raster unit {label!r} disagrees with requested {units}.")
    return tags


def polygon_part(geometry):
    return geometry.buffer(0) if geometry.geom_type == "GeometryCollection" else geometry


def preprocess_population(path, study_area, year, units=COUNT):
    if units not in (COUNT, DENSITY):
        raise ValueError(f"Population units must be {COUNT} or {DENSITY}.")
    validate_layer(study_area, "Study area", {"Polygon", "MultiPolygon"})
    region = study_area.geometry.union_all()
    with rasterio.open(path) as source:
        tags = validate_raster(source, year, units)
        window = sample_window(source, region.bounds)
        pixels = source.read(1, window=window, masked=True)
        row, col = np.indices(pixels.shape)
        rows, cols = row.ravel() + int(window.row_off), col.ravel() + int(window.col_off)
        affine = source.transform
        west, north = affine.c + affine.a * cols, affine.f + affine.e * rows
        polygons = box(west, north + affine.e, west + affine.a, north)
        # Adding edge samples before transforming improves footprint fidelity.
        projected = gpd.GeoSeries(
            segmentize(polygons, min(source.res) / 4), crs=source.crs,
        ).to_crs(PROJECTED_CRS)
        source_crs = CRS.from_user_input(source.crs)
        raster_details = {
            "crs": source.crs.to_string(), "resolution_native": list(source.res),
            "resolution_unit": source_crs.axis_info[0].unit_name,
            "bounds_native": list(source.bounds), "nodata": source.nodata,
            "native_dtype": source.dtypes[0], "raster_units": units,
        }
        if source.nodata is not None and not np.isfinite(source.nodata):
            raster_details["nodata"] = str(source.nodata)
        native_flat = pixels.data.ravel().astype("float64")
        masked = np.ma.getmaskarray(pixels).ravel()
        tile = tags.get("source_tile", "local")
        source_rows = rows + int(tags.get("source_row_offset", 0))
        source_cols = cols + int(tags.get("source_col_offset", 0))

    footprints, portions = [], []
    for index, (footprint, part) in enumerate(zip(projected, projected.intersection(region))):
        if part.area <= 0:
            continue
        part = polygon_part(part)
        fraction = min(1.0, part.area / footprint.area)
        raw = native_flat[index]
        status = "nodata" if masked[index] else "valid" if np.isfinite(raw) and raw >= 0 else "invalid"
        people = (raw if units == COUNT else raw * footprint.area / 1_000_000) if status == "valid" else None
        source_row, source_col = int(source_rows[index]), int(source_cols[index])
        attributes = {
            "cell_id": f"{year}-{tile}-r{source_row}-c{source_col}",
            "source_row": source_row, "source_col": source_col,
            "population_year": year, "population_status": status, "raster_value": raw if status == "valid" else None,
            "population_original": people, "study_area_fraction": fraction,
            "cell_area_m2": footprint.area, "study_area_m2": part.area,
            "population_in_study_area": people * fraction if people is not None else None,
        }
        footprints.append({**attributes, "geometry": footprint})
        portions.append({**attributes, "geometry": part})
    if not footprints:
        raise ValueError("The raster contains no cells with positive overlap with the study area.")

    cells = gpd.GeoDataFrame(footprints, crs=PROJECTED_CRS)
    portions = gpd.GeoDataFrame(portions, crs=PROJECTED_CRS)
    origins = portions.set_geometry(portions.geometry.representative_point())
    valid = cells.population_status.eq("valid")
    if not cells.cell_id.is_unique or not (cells.study_area_fraction.gt(0) & cells.study_area_fraction.le(1)).all():
        raise ValueError("Population grid IDs or study-area fractions are inconsistent.")
    outside = region.area - cells.study_area_m2.sum()
    if outside < -AREA_TOLERANCE_M2:
        raise ValueError("The projected cell portions exceed the study area.")
    if abs(outside) < AREA_TOLERANCE_M2:
        outside = 0.0
    quality = {
        **raster_details, "intersecting_cells": len(cells), "valid_cells": int(valid.sum()),
        "zero_population_cells": int((valid & cells.population_original.eq(0)).sum()),
        "nodata_cells": int(cells.population_status.eq("nodata").sum()),
        "invalid_cells": int(cells.population_status.eq("invalid").sum()),
        "known_population": float(cells.population_in_study_area.sum()),
        "study_area_m2": region.area, "known_data_area_m2": float(cells.loc[valid, "study_area_m2"].sum()),
        "unknown_cell_area_m2": float(cells.loc[~valid, "study_area_m2"].sum()),
        "outside_raster_area_m2": float(outside),
    }
    return PopulationGrid(cells, portions, origins, quality)

"""Load the audited handoffs and report the condition of their records."""

from dataclasses import dataclass
import json

import geopandas as gpd
import pandas as pd
import rasterio

from src.accessibility.load_network import load_study
from src.population import ALL_STATIONS, THRESHOLDS_M
from src.population.coverage_analysis import load_buffer_zones


WEIGHT = "population_in_study_area"


@dataclass
class Inputs:
    study: object
    zones: dict
    layers: dict
    roads: pd.DataFrame
    origins: pd.DataFrame
    connectors: pd.DataFrame
    source: dict
    profile: dict
    inherited: dict
    raster: object

    @property
    def combined(self):
        return self.origins.loc[self.origins.station_id.eq(ALL_STATIONS)].set_index("cell_id")


def load_inputs(root):
    processed = root / "data/processed"
    results = root / "data/results"
    pop = results / "population"
    raw = root / "data/raw/population"
    study = load_study(processed)
    layers = {
        "study area": study.boundary, "metro stations": study.stations, "mapped entrances": study.entrances,
        "walking edges": study.roads,
        "walking nodes": gpd.read_file(processed / "walking_network_snapped.gpkg", layer="walking_nodes"),
        "population footprints": gpd.read_file(pop / "population_grid.gpkg", layer="population_grid"),
        "clipped population cells": gpd.read_file(pop / "population_grid.gpkg", layer="study_cell_portions"),
        "representative population origins": gpd.read_file(pop / "population_origins.gpkg", layer="population_origins"),
        "road sample origins": gpd.read_file(results / "sample_routes.gpkg", layer="sample_origins"),
        "sample routes": gpd.read_file(results / "sample_routes.gpkg", layer="sample_routes"),
        "reachable nodes": gpd.read_file(results / "reachable_nodes.gpkg"),
    }
    for t in THRESHOLDS_M:
        layers[f"reachable roads {t} m"] = gpd.read_file(results / f"reachable_roads_{t}m.gpkg")
        layers[f"entrance buffers {t} m"] = gpd.read_file(results / f"buffers_{t}m.gpkg", layer="station_buffers")
        layers[f"classified population {t} m"] = gpd.read_file(pop / f"population_accessibility_{t}m.gpkg")
    source = json.loads((raw / "source_metadata.json").read_text())
    raster = raw / source["subset"]["filename"]
    with rasterio.open(raster) as opened:
        profile = {"crs": opened.crs.to_string(), "resolution": list(opened.res),
                   "width": opened.width, "height": opened.height, "nodata": opened.nodata}
    return Inputs(
        study, load_buffer_zones(results, study.stations.station_id), layers,
        pd.read_csv(results / "distance_comparison.csv", dtype={"origin_id": "int64"}),
        pd.read_csv(pop / "population_origin_distances.csv", dtype={"node_id": "Int64", "candidate_node_id": "Int64"}),
        pd.read_csv(processed / "manual_connector_evidence_review.csv"),
        source, profile, {
            "coverage": pd.concat([pd.read_csv(pop / f"{scope}_population_coverage.csv") for scope in ("station", "combined")]),
            "sensitivity": pd.read_csv(pop / "sensitivity_analysis.csv"),
            "population": json.loads((pop / "population_run_summary.json").read_text()),
        }, raster,
    )


def unique_key(name, frame):
    if name.startswith("classified population") or "population" in name:
        return ["cell_id"]
    if name == "road sample origins":
        return ["origin_id"]
    if name == "sample routes":
        return ["origin_id", "entrance_id"]
    if name == "reachable nodes":
        return ["station_id", "threshold_m", "node_id"]
    if name in ("metro stations",) or name.startswith("entrance buffers"):
        return ["station_id"]
    return [key for key in ("edge_id", "osmid", "entrance_id", "origin_id") if key in frame][:1]


def dataset_and_quality(inputs):
    summaries, checks = [], []
    for name, frame in inputs.layers.items():
        missing = frame.geometry.isna()
        empty = frame.geometry.is_empty
        valid = frame.geometry.is_valid & ~empty
        keys = unique_key(name, frame)
        attributes = frame.drop(columns=frame.geometry.name)
        counts = {}
        for field, column in attributes.items():
            missing_value = column.isna()
            if pd.api.types.is_string_dtype(column):
                missing_value |= column.astype("string").str.strip().eq("").fillna(False)
            counts[field] = int(missing_value.sum())
        stats = {
            "dataset": name, "records": len(frame), "crs": frame.crs.to_string(),
            "valid_geometries": int(valid.sum()), "invalid_geometries": int((~valid & ~missing & ~empty).sum()),
            "empty_geometries": int(empty.sum()), "missing_geometries": int(missing.sum()),
            "missing_attribute_values": sum(counts.values()),
            "missing_by_field": "; ".join(f"{key}={value}" for key, value in counts.items() if value),
            "unique_key": ", ".join(keys),
            "duplicate_key_records": int(frame.duplicated(keys).sum()) if keys else None,
        }
        checks.append(stats)
        population = "population" in name
        derived = name.startswith(("reachable", "entrance buffers", "road sample", "sample routes"))
        summaries.append({
            "dataset": name, "records": len(frame), "crs": stats["crs"],
            "geometry": ", ".join(sorted(frame.geom_type.dropna().unique())),
            "source": "JRC GHS-POP R2023A + model" if population else "OSM and T2 model" if derived else "OSM and T1 handoff",
            "reference": str(inputs.source["population_year"]) + " projection" if population else "2026-11-27 OSM snapshot",
            "resolution_or_scale": "100 m native cells" if population else "250 m origin sampling grid" if name == "road sample origins" else "vector",
            "purpose": name.capitalize(),
            "limitation": "Projected population and representative origins" if population else
                          "Geometric network model and mapped gates; field access unverified",
        })
    profile = inputs.profile
    summaries.append({
        "dataset": "native population raster window", "records": profile["width"] * profile["height"],
        "geometry": "raster cells", "crs": profile["crs"], "source": inputs.source["product"],
        "reference": str(inputs.source["population_year"]) + " projection",
        "resolution_or_scale": " × ".join(f"{n:g}" for n in profile["resolution"]) + " m",
        "purpose": "Source population counts", "limitation": f"Modelled people per cell; NoData {profile['nodata']:g}",
    })
    grid = inputs.combined
    valid = grid.population_status.eq("valid")
    linked = grid.mapping_status.eq("linked")
    total = float(grid.loc[valid, WEIGHT].sum())
    quality = {
        "valid_population_cells": int(valid.sum()), "missing_population_cells": int((~valid).sum()),
        "valid_zero_population_cells": int((valid & grid.population_original.eq(0)).sum())
        if "population_original" in grid else int(inputs.layers["population footprints"].population_original.eq(0).sum()),
        "linked_population_cells": int(linked.sum()), "unlinked_valid_population_cells": int((valid & ~linked).sum()),
        "known_population": total, "linked_population": float(grid.loc[linked, WEIGHT].sum()),
        "linked_no_route_population": float(grid.loc[grid.reachability_status.eq("linked_no_route"), WEIGHT].sum()),
        "routable_population": float(grid.loc[grid.reachability_status.eq("reachable"), WEIGHT].sum()),
        "unlinked_population": float(grid.loc[valid & ~linked, WEIGHT].sum()),
        "unknown_population_area_m2": float(inputs.layers["clipped population cells"].loc[
            lambda frame: frame.population_status.ne("valid"), "study_area_m2"].sum()),
        "area_outside_raster_m2": inputs.inherited["population"]["raster_quality"]["outside_raster_area_m2"],
        "linked_entrances": int(inputs.study.entrances.graph_node_id.isin(inputs.study.graph).sum()),
        "unlinked_entrances": int((~inputs.study.entrances.graph_node_id.isin(inputs.study.graph)).sum()),
        "mapped_entrances": len(inputs.study.entrances), "station_records": len(inputs.study.stations),
        "provisional_connectors": len(inputs.connectors),
    }
    return pd.DataFrame(summaries), pd.DataFrame(checks), quality

"""Read named station features and resolve the configured station selection."""

from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
import re
import unicodedata

import geopandas as gpd
import pandas as pd
import pyogrio
from shapely import force_2d
from shapely.geometry import box

from .validation import GEOGRAPHIC_CRS, PROJECTED_CRS, frame, source_crs, valid_geometry

STATION_TAGS = {"railway": ["station", "halt"], "station": ["subway", "light_rail", "metro"]}
STATION_FIELDS = {
    "station_id": "string", "station_name": "string", "corridor": "string",
    "source": "string", "source_id": "string", "source_name": "string",
    "source_agreement": "string", "verification_status": "string",
    "longitude": "float64", "latitude": "float64",
}
NAME_FIELDS = ("station_name", "name:en", "name", "official_name", "alt_name", "name:kn")


@dataclass(frozen=True)
class StationCandidate:
    station_ids: tuple[str, ...]
    source: str
    source_id: str
    name: str
    corridor: str | None
    geometry: object
    is_point: bool


def text_value(value):
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def normalize_name(name):
    name = unicodedata.normalize("NFKC", name).casefold()
    name = re.sub(r"[^\w\s]|_", " ", name)
    name = re.sub(r"\s+", " ", name).strip()
    return re.sub(r"\s+(?:(?:namma\s+)?metro(?:\s+(?:rail\s+)?station)?|station)$", "", name)


def target_names(targets):
    names = {}
    for target in targets:
        for name in (target.name, *target.aliases):
            key = normalize_name(name)
            if not key or (key in names and names[key] != target.id):
                raise ValueError(f"Ambiguous configured station name or alias {name!r}.")
            names[key] = target.id
    return names


def read_local_features(path: Path, layer=None):
    """Read a specific layer, or every spatial layer in a KML file."""
    if path.suffix.lower() == ".kml" and layer is None:
        layers = [name for name, geometry in pyogrio.list_layers(path) if geometry is not None]
        if not layers:
            raise ValueError(f"No spatial layers were found in {path}.")
    else:
        layers = [layer]
    frames = []
    for layer_name in layers:
        data = gpd.read_file(path, layer=layer_name, engine="pyogrio", fid_as_index=True)
        source_crs(data.crs, str(path))
        data = data.to_crs(GEOGRAPHIC_CRS)
        data.columns = [column if column == data.geometry.name else column.casefold() for column in data.columns]
        data["_source_id"] = [f"{layer_name or 'layer'}/{index}" for index in data.index]
        frames.append(data)
    return gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs=GEOGRAPHIC_CRS)


def osm_id(index, row):
    if isinstance(index, tuple) and len(index) == 2:
        return f"{index[0]}/{index[1]}"
    for field in ("osm_id", "source_id", "_source_id"):
        if value := text_value(row.get(field)):
            return value
    return str(index)


def is_osm_station(row):
    railway, station = text_value(row.get("railway")), text_value(row.get("station"))
    public_transport = text_value(row.get("public_transport"))
    if railway in {"construction", "proposed", "disused", "abandoned"}:
        return False
    if text_value(row.get("disused")) == "yes" or text_value(row.get("construction")) == "yes":
        return False
    if railway not in {"station", "halt"} and public_transport != "station":
        return False
    return station in {"subway", "light_rail", "metro"} or (
        text_value(row.get("subway")) == "yes"
        or text_value(row.get("light_rail")) == "yes"
        or any("namma metro" in (text_value(row.get(tag)) or "").casefold()
               for tag in ("network", "operator", "name", "name:en"))
        or bool(re.search(r"\bmetro(?: station)?$", (text_value(row.get("name")) or "").casefold()))
    )


def station_candidates(features, source, names, bounds, report, *, osm=False):
    source_crs(features.crs, source)
    search = box(*bounds)
    candidates = []
    unnamed = invalid = outside = 0
    for index, row in features.to_crs(GEOGRAPHIC_CRS).iterrows():
        if osm and not is_osm_station(row):
            continue
        labels = [value for field in NAME_FIELDS if (value := text_value(row.get(field)))]
        if not labels:
            unnamed += 1
            continue
        matched = {
            names[normalized] for label in labels for part in label.split(";")
            if (normalized := normalize_name(part)) in names
        }
        if not matched:
            continue
        feature_id = osm_id(index, row)
        geometry = row.geometry
        if not valid_geometry(geometry, {"Point", "Polygon", "MultiPolygon"}):
            invalid += 1
            report.add("review", "station_invalid_geometry", feature_id, source,
                       f"Matched station {', '.join(sorted(matched))}. Inspect the original feature.")
            continue
        geometry = force_2d(geometry)
        is_point = geometry.geom_type == "Point"
        point = geometry if is_point else geometry.representative_point()
        if not search.covers(point):
            outside += 1
            report.add("review", "station_outside_search_area", feature_id, source,
                       f"Matched station {', '.join(sorted(matched))}. Check the bounds and source CRS.")
            continue
        corridor = next((value for tag in ("corridor", "line") if (value := text_value(row.get(tag)))), None)
        candidates.append(StationCandidate(
            tuple(sorted(matched)), source, feature_id, labels[0], corridor, point, is_point,
        ))
    report.add("info", "station_candidates", value=len(candidates), details=source)
    if unnamed:
        report.add("review", "station_unnamed_candidates", value=unnamed,
                   details=f"{source}. Names are needed to match these records.")
    if invalid or outside:
        report.add("info", "station_location_candidates_excluded", value=invalid + outside, details=source)
    return candidates


def select_stations(candidates, targets, threshold_m, report):
    if candidates:
        projected = gpd.GeoSeries(
            [item.geometry for item in candidates], crs=GEOGRAPHIC_CRS,
        ).to_crs(PROJECTED_CRS)
    rows = []
    for target in targets:
        matches = [i for i, item in enumerate(candidates) if target.id in item.station_ids]
        if not matches:
            report.add("review", "missing_station", target.id,
                       details="No named station with a valid location was found. Check in QGIS or supply a station file.")
            continue
        if any(len(candidates[i].station_ids) > 1 for i in matches):
            report.add("review", "station_ambiguous_names", target.id,
                       details="A feature matches multiple targets. Review source names and configured aliases.")
            continue
        spread = max((projected[i].distance(projected[j]) for i, j in combinations(matches, 2)), default=0)
        sources = sorted({candidates[i].source for i in matches})
        if spread > threshold_m:
            refs = ", ".join(f"{candidates[i].source}: {candidates[i].source_id}" for i in matches)
            report.add("review", "station_conflicting_locations", target.id, round(spread, 2),
                       f"Candidate spread exceeds {threshold_m:g} m. Review {refs}.")
            continue
        if len(matches) > 1:
            report.add("info", "station_duplicates_collapsed", target.id, len(matches) - 1,
                       f"Matching records are within {spread:.1f} m. Sources: {', '.join(sources)}.")
        best = min(matches, key=lambda i: (
            not candidates[i].is_point, candidates[i].source != "OpenCity",
            candidates[i].source_id,
        ))
        chosen = candidates[best]
        corridors = {candidates[i].corridor for i in matches if candidates[i].corridor}
        if len(corridors) > 1:
            report.add("review", "station_conflicting_corridors", target.id,
                       details=f"Source values: {', '.join(sorted(corridors))}. Corridor left blank.")
        rows.append({
            "station_id": target.id, "station_name": target.name,
            "corridor": next(iter(corridors)) if len(corridors) == 1 else None,
            "source": chosen.source, "source_id": chosen.source_id, "source_name": chosen.name,
            "source_agreement": " | ".join(sources), "verification_status": "source_matched",
            "longitude": chosen.geometry.x, "latitude": chosen.geometry.y,
            "geometry": projected[best],
        })
        if not chosen.is_point:
            report.add("info", "station_polygon_point", target.id, chosen.source_id,
                       "Location is an interior representative point of the station footprint.")
    report.add("info", "station_count", value=len(rows), details=f"{len(targets)} requested.")
    return frame(rows, STATION_FIELDS)

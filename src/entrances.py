"""Resolve mapped station entrances using names and a proximity sanity check."""

import hashlib
import re

from shapely import force_2d

from .stations import normalize_name, osm_id, text_value
from .validation import GEOGRAPHIC_CRS, PROJECTED_CRS, frame, require_projected, source_crs, valid_geometry

ENTRANCE_TAGS = {"railway": ["subway_entrance", "train_station_entrance"]}
ENTRANCE_FIELDS = {
    "entrance_id": "string", "station_id": "string", "source": "string",
    "source_id": "string", "source_name": "string", "source_notes": "string", "railway": "string",
    "ref": "string", "access": "string", "foot": "string", "level": "string",
    "verification_status": "string", "candidate_station_ids": "string",
    "notes": "string", "nearest_edge_id": "string", "nearest_edge_m": "float64",
    "network_check": "string",
}
ENTRANCE_NAME_FIELDS = ("station_name", "station:name", "station:name:en", "station", "name:en", "name")
GATE_SUFFIX = re.compile(r"\s+(?:entry|exit|entrance|gate)(?:\s+(?:no|number))?(?:\s+\w{1,4})?$")


def entrance_station_names(row, names):
    matches = set()
    for field in ENTRANCE_NAME_FIELDS:
        value = text_value(row.get(field))
        if value:
            normalized = normalize_name(value)
            for candidate in (normalized, normalize_name(GATE_SUFFIX.sub("", normalized))):
                if candidate in names:
                    matches.add(names[candidate])
    return matches


def prepare_entrances(features, source, stations, names, association_m, report, *, osm=False, study_geometry=None):
    require_projected(stations, "Stations")
    if features is None or features.empty:
        return frame([], ENTRANCE_FIELDS)
    source_crs(features.crs, source)
    geographic = features.to_crs(GEOGRAPHIC_CRS)
    projected = geographic.to_crs(PROJECTED_CRS)
    records = {}
    conflicting_ids = set()
    for position, (index, tags) in enumerate(geographic.iterrows()):
        tag = text_value(tags.get("railway"))
        if osm and tag not in ENTRANCE_TAGS["railway"]:
            continue
        reference = osm_id(index, tags)
        point = projected.geometry.iloc[position]
        if not valid_geometry(point, {"Point"}):
            report.add("review", "entrance_invalid_geometry", reference, source,
                       "A valid mapped point is required. Check the source in QGIS.")
            continue
        point = force_2d(point)
        distances = stations.geometry.distance(point)
        nearby = set(stations.loc[distances <= association_m, "station_id"])
        named = entrance_station_names(tags, names)
        if not nearby and not named:
            continue
        if study_geometry is not None and not study_geometry.covers(point):
            report.add("review", "entrance_outside_study_area", reference, source,
                       "A nearby or named entrance is outside the processed study boundary. Check source and buffer.")
            continue
        if tag == "train_station_entrance" and not named and text_value(tags.get("subway")) != "yes":
            continue

        supplied_id = text_value(tags.get("entrance_id"))
        if not osm and supplied_id and re.fullmatch(r"entrance-[\w-]+", supplied_id):
            identifier = supplied_id
        elif osm or text_value(tags.get("osm_id")):
            identifier = "entrance-" + reference.replace("/", "-")
        else:
            coords = geographic.geometry.iloc[position]
            digest = hashlib.sha256(f"{coords.x:.7f},{coords.y:.7f}".encode()).hexdigest()[:16]
            identifier = "entrance-local-" + digest
        if identifier in conflicting_ids:
            continue
        station_id = next(iter(named)) if len(named) == 1 and named.issubset(nearby) else None
        if station_id:
            note = "Source name identifies the station and the entrance is within the association radius."
        elif not named:
            note = "No station name evidence. Review nearby candidates in QGIS."
        else:
            note = "Station name evidence is conflicting or outside the association radius. Review in QGIS."
        candidate_ids = " | ".join(sorted(named | nearby))
        source_notes = (
            text_value(tags.get("source_notes")) or text_value(tags.get("evidence"))
            or text_value(tags.get("note")) or text_value(tags.get("notes"))
        )
        record = {
            "entrance_id": identifier, "station_id": station_id, "source": source,
            "source_id": reference, "source_name": text_value(tags.get("name")) or text_value(tags.get("source_name")),
            "source_notes": source_notes,
            "railway": tag, "ref": text_value(tags.get("ref")),
            "access": text_value(tags.get("access")), "foot": text_value(tags.get("foot")),
            "level": text_value(tags.get("level")),
            "verification_status": "source_verified" if station_id else "needs_review",
            "candidate_station_ids": candidate_ids, "notes": note, "geometry": point,
        }
        if identifier in records:
            previous = records[identifier]
            conflicting = previous["station_id"] != station_id or previous["geometry"].distance(point) > 0.05
            report.add("review" if conflicting else "info", "entrance_duplicate_record", identifier,
                       details="Conflicting records excluded." if conflicting else "Repeated record collapsed.")
            if conflicting:
                del records[identifier]
                conflicting_ids.add(identifier)
            continue
        records[identifier] = record

    for record in records.values():
        if record["verification_status"] == "needs_review":
            report.add("review", "entrance_association_uncertain", record["entrance_id"],
                       record["candidate_station_ids"], record["notes"])
    return frame(list(records.values()), ENTRANCE_FIELDS)


def report_entrances(entrances, stations, report):
    assigned = entrances["station_id"].dropna().tolist()
    covered = set(assigned)
    report.add("info", "entrance_count", value=len(entrances), details=f"{len(assigned)} source-verified.")
    for station_id in stations["station_id"]:
        if station_id not in covered:
            report.add("review", "missing_verified_entrance", station_id,
                       details="Confirm public entrance locations using imagery, a reliable source or field review.")

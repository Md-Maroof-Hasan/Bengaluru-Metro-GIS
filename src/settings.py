"""Configuration for the sample and expanded station selections."""

from dataclasses import dataclass
from math import isfinite
from pathlib import Path
import re
from urllib.parse import urlsplit

import yaml


@dataclass(frozen=True)
class StationTarget:
    id: str
    name: str
    aliases: tuple[str, ...]


@dataclass(frozen=True)
class Settings:
    stations: tuple[StationTarget, ...]
    station_search_bbox: tuple[float, float, float, float]
    buffer_m: float
    duplicate_station_m: float
    entrance_association_m: float
    entrance_to_walk_m: float
    overpass_url: str
    timeout_s: int


def load_settings(path: Path):
    def number(value, label):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{label} must be a positive number.")
        if not isfinite(value) or value <= 0:
            raise ValueError(f"{label} must be a positive number.")
        return float(value)

    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        targets = []
        for item in raw["stations"]:
            identifier, name = item["id"], item["name"]
            aliases = item.get("aliases", [])
            if not isinstance(identifier, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", identifier):
                raise ValueError("Each station id must use lower-case letters, digits or separating hyphens.")
            if not isinstance(aliases, list) or not all(
                isinstance(value, str) and value.strip() for value in [name, *aliases]
            ):
                raise ValueError(f"Station {identifier} needs a name and a list of nonempty aliases.")
            targets.append(StationTarget(identifier, name.strip(), tuple(aliases)))
        if not targets or len({target.id for target in targets}) != len(targets):
            raise ValueError("Configure at least one station and give each station a unique id.")
        area, quality, overpass = raw["study_area"], raw["quality"], raw["overpass"]
        west, south, east, north = area["station_search_bbox"]
        if not (72 <= west < east <= 78 and 0 < south < north < 84):
            raise ValueError("Station search bounds must be in UTM zone 43N, ordered west, south, east, north.")
        url = overpass["url"].rstrip("/")
        parsed_url = urlsplit(url)
        if parsed_url.scheme != "https" or not parsed_url.hostname or parsed_url.query or parsed_url.fragment:
            raise ValueError("overpass.url must be an HTTPS API base URL, without a query or fragment.")
        timeout = number(overpass["timeout_s"], "overpass.timeout_s")
        if not timeout.is_integer():
            raise ValueError("overpass.timeout_s must be a whole number of seconds.")
        return Settings(
            tuple(targets), (west, south, east, north),
            number(area["buffer_m"], "study_area.buffer_m"),
            number(quality["duplicate_station_m"], "quality.duplicate_station_m"),
            number(quality["entrance_association_m"], "quality.entrance_association_m"),
            number(quality["entrance_to_walk_m"], "quality.entrance_to_walk_m"),
            url, int(timeout),
        )
    except (AttributeError, KeyError, OSError, TypeError, ValueError, yaml.YAMLError) as error:
        raise ValueError(f"Could not use {path}: {error}") from error

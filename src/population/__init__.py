"""Population coverage using the prepared Bengaluru Metro handoff."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
UPSTREAM_SHA = "9a6b5a423f41fab12da04be7c66677136e3bb549"
DEFAULT_POPULATION_YEAR = 2025
THRESHOLDS_M = (800, 1200)
LINK_LIMITS_M = (50, 100, 150)
DEFAULT_LINK_LIMIT_M = 100
ALL_STATIONS = "all_stations"

"""Station and combined Euclidean zones around linked station entrances."""

import geopandas as gpd
from shapely import buffer, union_all

from src.validation import PROJECTED_CRS, source_crs


def entrance_buffers(entrances, radius_m):
    """Buffer in UTM 43N and dissolve within stations and across the full sample."""
    if radius_m <= 0:
        raise ValueError("Buffer radius must be positive.")
    source_crs(entrances.crs, "Entrance layer")
    projected = entrances.to_crs(PROJECTED_CRS)
    rows = []
    for station_id, features in projected.groupby("station_id", sort=True):
        geometry = union_all(buffer(features.geometry.array, radius_m, quad_segs=64))
        rows.append({
            "station_id": station_id, "threshold_m": radius_m, "entrance_count": len(features),
            "area_m2": geometry.area, "geometry": geometry,
        })
    stations = gpd.GeoDataFrame(rows, crs=PROJECTED_CRS)
    geometry = stations.geometry.union_all()
    combined = gpd.GeoDataFrame([{
        "zone_id": "all_stations", "threshold_m": radius_m, "station_count": len(stations),
        "entrance_count": len(projected), "area_m2": geometry.area, "geometry": geometry,
    }], crs=PROJECTED_CRS)
    return stations, combined

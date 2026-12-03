"""Command-line entry point for the Bengaluru Metro data preparation module."""

import argparse
import bz2
from contextlib import contextmanager
from datetime import datetime, timezone
import gzip
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

import geopandas as gpd
import osmnx as ox
import pyogrio
from shapely.geometry import MultiPolygon, box

from .entrances import ENTRANCE_TAGS, prepare_entrances, report_entrances
from .settings import load_settings
from .stations import STATION_TAGS, read_local_features, select_stations, station_candidates, target_names
from .validation import GEOGRAPHIC_CRS, PROJECTED_CRS, QualityReport, check_entrance_distances, validate_layer
from .walking_network import (
    EXTRA_NODE_TAGS, EXTRA_WAY_TAGS, download_walk_graph, graph_layers, load_walk_graph, prepare_walk_graph,
)

PROJECT = Path(__file__).resolve().parents[1]
RAW = Path("data/raw/downloaded_source_data")
PROCESSED = Path("data/processed")
OUTPUTS = Path("outputs")
STUDY_AREA = PROCESSED / "study_area.gpkg"
STATIONS = PROCESSED / "metro_stations.gpkg"
ENTRANCES = PROCESSED / "metro_entrances.gpkg"
NETWORK = PROCESSED / "walking_network.gpkg"
GRAPH = PROCESSED / "walking_network.graphml"
MAP = OUTPUTS / "station_road_map.png"
REPORT = OUTPUTS / "data_quality_report.csv"
EXPECTED_FILES = (STUDY_AREA, STATIONS, ENTRANCES, NETWORK, GRAPH, MAP, REPORT)


def progress(message):
    print(message, flush=True)


@contextmanager
def osm_settings(settings, raw_path, report):
    def check_response(response, *args, **kwargs):
        # Stop on failed HTTP responses, including rate limits. Reject partial Overpass JSON.
        response.raise_for_status()
        if response.request.path_url.split("?")[0].endswith("/interpreter"):
            payload = response.json()
            if not isinstance(payload, dict) or not isinstance(payload.get("elements"), list):
                raise ValueError("Overpass returned an unexpected response without OSM elements.")
            if payload.get("remark"):
                raise ValueError(f"Overpass reported an incomplete result: {payload['remark']}")
            timestamp = payload.get("osm3s", {}).get("timestamp_osm_base")
            if timestamp:
                report.add("info", "overpass_osm_timestamp", value=timestamp, details=settings.overpass_url)

    overrides = {
        "use_cache": True, "cache_folder": raw_path / "osmnx_cache", "cache_only_mode": False,
        "overpass_url": settings.overpass_url, "requests_timeout": settings.timeout_s,
        "requests_kwargs": {
            **ox.settings.requests_kwargs, "hooks": {"response": check_response},
        },
        "useful_tags_node": list(dict.fromkeys([*ox.settings.useful_tags_node, *EXTRA_NODE_TAGS])),
        "useful_tags_way": list(dict.fromkeys([*ox.settings.useful_tags_way, *EXTRA_WAY_TAGS])),
    }
    previous = {key: getattr(ox.settings, key) for key in overrides}
    for key, value in overrides.items():
        setattr(ox.settings, key, value)
    try:
        yield
    finally:
        for key, value in previous.items():
            setattr(ox.settings, key, value)


def attempt_source(report, check, source, operation):
    try:
        result = operation()
    except Exception as error:
        message = " ".join(str(error).split())[:400] or type(error).__name__
        report.add("review", check + "_unavailable", value=source, details=message)
        progress(f"  {source}: {message}")
        return None
    report.add("info", check + "_read", value=source)
    return result


def inspect_osm_xml(path, report):
    """Reject interrupted or partial XML extracts and record any snapshot metadata."""
    opener = {".gz": gzip.open, ".bz2": bz2.open}.get(path.suffix.lower(), open)
    bounds = None
    with opener(path, "rb") as stream:
        parser = ElementTree.iterparse(stream, events=("start", "end"))
        _, root = next(parser)
        if root.tag != "osm":
            raise ValueError("Expected an OpenStreetMap XML extract with an <osm> root.")
        for event, element in parser:
            if event != "end" or element.tag not in {"node", "way", "relation", "bounds", "meta", "remark", "error"}:
                continue
            if element.tag in {"remark", "error"}:
                raise ValueError(f"The OSM XML source reports an incomplete extract: {element.text}")
            if element.tag == "meta" and element.get("osm_base"):
                report.add("info", "osm_xml_timestamp", value=element.get("osm_base"), details=str(path))
            if element.tag == "bounds":
                bounds = box(*(float(element.attrib[name]) for name in ("minlon", "minlat", "maxlon", "maxlat")))
            root.remove(element)
    # Return a tuple even when the file does not declare bounds so source failure can be distinguished.
    return (path, bounds)


def find_stations(args, settings, names, xml, raw_path, report):
    progress("Finding station locations")
    default_kml = raw_path / "bengaluru_metro_stations.kml"
    path = args.stations_kml or args.stations_file or (default_kml if default_kml.is_file() else None)
    candidates = []
    if path:
        source = "Local station file" if args.stations_file else "OpenCity"
        features = attempt_source(report, "station_source", str(path),
                                  lambda: read_local_features(path, args.stations_layer))
        if features is not None:
            candidates = station_candidates(features, source, names, settings.station_search_bbox, report)
    matched_ids = {identifier for item in candidates for identifier in item.station_ids}
    if len(matched_ids) < len(settings.stations):
        features = None
        if xml:
            features = attempt_source(report, "station_source", f"OSM XML {xml[0]}",
                                      lambda: ox.features.features_from_xml(xml[0], tags=STATION_TAGS))
        if features is None and not args.offline:
            features = attempt_source(report, "station_source", f"Overpass {settings.overpass_url}",
                                      lambda: ox.features.features_from_bbox(settings.station_search_bbox, STATION_TAGS))
        if features is not None:
            candidates += station_candidates(
                features, "OpenStreetMap", names, settings.station_search_bbox, report, osm=True,
            )
    return select_stations(candidates, settings.stations, settings.duplicate_station_m, report)


def make_study_area(stations, buffer_m):
    geometry = stations.geometry.buffer(buffer_m).union_all()
    if geometry.geom_type == "Polygon":
        geometry = MultiPolygon([geometry])
    return gpd.GeoDataFrame(
        {"area_id": ["station-buffer"], "buffer_m": [buffer_m], "station_count": [len(stations)]},
        geometry=[geometry], crs=PROJECTED_CRS,
    )


def find_entrances(args, settings, stations, names, xml, study_area, query_polygon, report):
    progress("Finding mapped station entrances")
    features, source, osm = None, "OpenStreetMap", True
    if args.entrances_file:
        features = attempt_source(
            report, "entrance_source", str(args.entrances_file),
            lambda: read_local_features(args.entrances_file, args.entrances_layer),
        )
        if features is not None:
            source, osm = "Local entrance file", False
    if features is None and xml:
        features = attempt_source(
            report, "entrance_source", f"OSM XML {xml[0]}",
            lambda: ox.features.features_from_xml(xml[0], polygon=query_polygon, tags=ENTRANCE_TAGS),
        )
    if features is None and not args.offline:
        features = attempt_source(
            report, "entrance_source", f"Overpass {settings.overpass_url}",
            lambda: ox.features.features_from_polygon(query_polygon, ENTRANCE_TAGS),
        )
    if features is None:
        report.add("review", "entrance_data_unavailable",
                   details="No entrance source could be read or returned usable features. An empty point layer will be saved.")
    elif features.empty:
        report.add("review", "entrance_source_empty", details=f"{source} returned an empty feature table.")
    return prepare_entrances(
        features, source, stations, names, settings.entrance_association_m, report, osm=osm,
        study_geometry=study_area.geometry.iloc[0],
    )


def find_walking_network(args, settings, study_area, xml, query_polygon, report):
    progress("Loading walking network" if args.offline else "Downloading or loading walking network")
    sources = []
    if args.walk_graphml:
        sources.append((
            f"Local GraphML {args.walk_graphml}", False, lambda: load_walk_graph(args.walk_graphml),
        ))
    if xml:
        sources.append((
            f"OSM XML {xml[0]}", True,
            lambda: ox.graph.graph_from_xml(xml[0], bidirectional=True, simplify=False, retain_all=True),
        ))
    if not args.offline:
        sources.append((f"Overpass {settings.overpass_url}", False, lambda: download_walk_graph(query_polygon)))
    respects_bounds = True
    for source, local_xml, load in sources:
        def prepare():
            graph = prepare_walk_graph(load(), study_area, report, source=source, osm_xml=local_xml)
            if not graph.number_of_edges():
                raise ValueError("No usable walking edges intersect the study area. Check source coverage, CRS and access tags.")
            return graph

        graph = attempt_source(report, "walking_source", source, prepare)
        if graph is not None:
            if local_xml and xml[1] is not None and not xml[1].covers(query_polygon):
                respects_bounds = False
                report.add("review", "walking_source_bounds_incomplete", value=source,
                           details="Declared extract bounds do not cover the full study area. Obtain a wider OSM extract.")
            return graph, respects_bounds
    report.add("error", "walking_network_unavailable",
               details="Supply a correctly georeferenced walking GraphML or an OSM XML extract covering the study area.")
    report.add("info", "final_walking_network_counts", value="unavailable",
               details="No walking node or edge output was produced.")
    return None, False


def write_gpkg(layer, path, name, geometry_type):
    pyogrio.write_dataframe(layer, path, layer=name, driver="GPKG", geometry_type=geometry_type)


def preview_map(path, study_area, stations, entrances, edges, partial, *, show_handoff=False):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.lines import Line2D

    figure = Figure(figsize=(9, 7), layout="constrained")
    FigureCanvasAgg(figure)
    axis = figure.subplots()
    study_area.boundary.plot(ax=axis, color="#315f75", linestyle="--", linewidth=1.4, zorder=2)
    legend = [Line2D([], [], color="#315f75", linestyle="--", label="Study area")]
    if edges is not None:
        edges.plot(ax=axis, color="#a9adaf", linewidth=0.45, zorder=1)
        legend.append(Line2D([], [], color="#a9adaf", label="Walking links"))
    stations.plot(ax=axis, color="#763484", edgecolor="white", markersize=62, zorder=4)
    legend.append(Line2D([], [], color="#763484", marker="o", linestyle="none", label="Metro stations"))
    for station in stations.itertuples():
        axis.annotate(station.station_name, (station.geometry.x, station.geometry.y), xytext=(5, 7),
                      textcoords="offset points", fontsize=8, weight="bold", color="#472051", zorder=5)
    verified = entrances.loc[entrances["verification_status"] == "source_verified"]
    if not verified.empty:
        verified.plot(ax=axis, color="#006e68", marker="^", markersize=27, zorder=3)
        legend.append(Line2D([], [], color="#006e68", marker="^", linestyle="none", label="Source-verified entrances"))
    if show_handoff:
        provisional = entrances.loc[entrances.verification_status != "source_verified"]
        if not provisional.empty:
            provisional.plot(ax=axis, color="#bd5a2c", marker="^", markersize=42, zorder=6)
            legend.append(Line2D([], [], color="#bd5a2c", marker="^", linestyle="none", label="Provisional gate"))
        connectors = edges.loc[edges.source == "manual_snap"]
        if not connectors.empty:
            connectors.plot(ax=axis, color="#a51f58", linewidth=2.2, zorder=7)
            legend.append(Line2D([], [], color="#a51f58", label="Provisional connector"))
    west, south, east, north = study_area.total_bounds
    margin = 0.04 * max(east - west, north - south)
    axis.set(xlim=(west - margin, east + margin), ylim=(south - margin, north + margin),
             xlabel="Easting (m)", ylabel="Northing (m)", aspect="equal")
    title = "Bengaluru Metro study area"
    axis.set_title(title + (" · partial data" if partial else ""))
    axis.ticklabel_format(style="plain", useOffset=False)
    axis.legend(handles=legend, loc="lower right", fontsize=8)
    figure.text(0.02, 0.005, "© OpenStreetMap contributors  ·  WGS 84 / UTM zone 43N", fontsize=8)
    figure.savefig(path, dpi=160)


def publish(stage, root, paths):
    """Restore previous outputs if a file replacement fails partway through."""
    backups = {}
    for index, path in enumerate(paths):
        if (root / path).exists():
            backup = stage / f"backup-{index}"
            shutil.copy2(root / path, backup)
            backups[path] = backup
    replaced = []
    try:
        for path in paths:
            (stage / path).replace(root / path)
            replaced.append(path)
    except OSError:
        for path in reversed(replaced):
            if path in backups:
                backups[path].replace(root / path)
            else:
                (root / path).unlink()
        raise


def run_pipeline(args):
    settings = load_settings(args.config)
    names = target_names(settings.stations)
    root = args.output_root.resolve()
    existing = [path for path in EXPECTED_FILES if (root / path).exists()]
    if existing and not args.overwrite:
        raise ValueError("Output files already exist. Use --output-root for a new folder or --overwrite to replace them.")
    for folder in (RAW, PROCESSED, OUTPUTS):
        (root / folder).mkdir(parents=True, exist_ok=True)
    lock = root / ".metro-prepare.lock"
    try:
        lock.mkdir()
    except FileExistsError as error:
        raise ValueError(f"A run already holds {lock}. Use a separate --output-root.") from error
    try:
        return prepare(args, settings, names, root)
    finally:
        lock.rmdir()


def prepare(args, settings, names, root):
    report = QualityReport(datetime.now(timezone.utc).isoformat(timespec="seconds"))
    report.add("info", "configuration", value=str(args.config),
               details=f"{settings.buffer_m:g} m study buffer. OSMnx {ox.__version__}. Offline: {args.offline}.")
    existing_gis = any((root / path).exists() for path in EXPECTED_FILES if path != REPORT)
    if not args.overwrite and (existing_gis or (root / REPORT).exists()):
        raise ValueError("Output files already exist. Use --output-root or --overwrite.")

    raw_path = root / RAW
    with osm_settings(settings, raw_path, report):
        xml = (attempt_source(report, "osm_xml", str(args.osm_xml), lambda: inspect_osm_xml(args.osm_xml, report))
               if args.osm_xml else None)
        stations = find_stations(args, settings, names, xml, raw_path, report)
        study_area = graph = edges = nodes = None
        network_complete = False
        query_polygon = None
        if not stations.empty:
            study_area = make_study_area(stations, settings.buffer_m)
            query_polygon = study_area.to_crs(GEOGRAPHIC_CRS).geometry.iloc[0]
            entrances = find_entrances(args, settings, stations, names, xml, study_area, query_polygon, report)
            graph, network_complete = find_walking_network(args, settings, study_area, xml, query_polygon, report)
        else:
            report.add("error", "study_area_unavailable", details="No reliable station locations were resolved.")
            report.add("info", "final_walking_network_counts", value="unavailable",
                       details="Network collection needs station locations to create a study area.")
            entrances = prepare_entrances(None, "OpenStreetMap", stations, names,
                                          settings.entrance_association_m, report)

    progress("Checking geometries")
    validate_layer(stations, "Metro stations", {"Point"})
    validate_layer(entrances, "Metro entrances", {"Point"})
    if study_area is not None:
        validate_layer(study_area, "Study area", {"MultiPolygon"})
    if graph is not None:
        nodes, edges = graph_layers(graph)
    check_entrance_distances(entrances, edges, settings.entrance_to_walk_m, report)
    report_entrances(entrances, stations, report)
    report.add("info", "processed_crs", value=PROJECTED_CRS,
               details="Projected geometry uses metres. Station longitude and latitude are EPSG:4326.")
    complete = len(stations) == len(settings.stations) and network_complete
    status = "complete" if complete else "partial" if study_area is not None else "blocked"
    report.add("info" if complete else "error", "run_status", value=status,
               details="Read the review rows and check that source coverage meets your needs before routing.")

    with TemporaryDirectory(prefix=".metro-stage-", dir=root) as directory:
        stage = Path(directory)
        (stage / PROCESSED).mkdir(parents=True)
        (stage / OUTPUTS).mkdir(parents=True)
        paths = []
        if study_area is not None and (complete or not existing_gis):
            progress("Saving processed files")
            write_gpkg(study_area, stage / STUDY_AREA, "study_area", "MultiPolygon")
            write_gpkg(stations, stage / STATIONS, "metro_stations", "Point")
            write_gpkg(entrances, stage / ENTRANCES, "metro_entrances", "Point")
            preview_map(stage / MAP, study_area, stations, entrances, edges, not complete)
            paths.extend((STUDY_AREA, STATIONS, ENTRANCES, MAP))
            if graph is not None:
                write_gpkg(nodes, stage / NETWORK, "walking_nodes", "Point")
                write_gpkg(edges, stage / NETWORK, "walking_edges", "LineString")
                ox.io.save_graphml(graph, stage / GRAPH)
                paths.extend((NETWORK, GRAPH))
        elif existing_gis:
            report.add("review", "existing_outputs_retained",
                       details="GIS outputs are from a prior run. This CSV reports the latest incomplete attempt.")
        progress("Generating quality report")
        report.write(stage / REPORT)
        publish(stage, root, [*paths, REPORT])

    if complete:
        progress(f"Prepared GIS files in {root / PROCESSED}. Review {root / REPORT}.")
        return 0
    progress(f"Preparation is {status}. See {root / REPORT} for missing data and recovery options.")
    return 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["sample"], default="sample", help="Prepare the configured station selection.")
    parser.add_argument("--config", type=Path, default=PROJECT / "config/settings.yaml")
    parser.add_argument("--output-root", type=Path, default=PROJECT, help="Project output root with data/ and outputs/.")
    parser.add_argument("--offline", action="store_true", help="Use only local inputs and skip Overpass.")
    parser.add_argument("--overwrite", action="store_true", help="Replace existing GIS outputs after a complete run.")
    station_inputs = parser.add_mutually_exclusive_group()
    station_inputs.add_argument("--stations-kml", type=Path, help="OpenCity station KML.")
    station_inputs.add_argument("--stations-file", type=Path, help="Local station GeoPackage, GeoJSON or KML.")
    parser.add_argument("--stations-layer", help="Optional named layer in the local station file.")
    parser.add_argument("--entrances-file", type=Path, help="Local layer containing only mapped station entrances.")
    parser.add_argument("--entrances-layer", help="Optional named layer in the local entrance file.")
    parser.add_argument("--osm-xml", type=Path, help="Local original OSM XML extract (.osm, .osm.gz or .osm.bz2).")
    parser.add_argument("--walk-graphml", type=Path, help="Previously downloaded OSMnx walking graph.")
    args = parser.parse_args(argv)
    try:
        return run_pipeline(args)
    except Exception as error:
        print(f"Data preparation failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

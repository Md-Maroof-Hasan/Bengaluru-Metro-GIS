"""Static maps of the projected accessibility results."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from . import THRESHOLDS_M

INK = "#1b293a"
ROADS = "#b7bec5"
PURPLE = "#69367c"
TEAL = "#057d6c"
BLUE = "#1d65a6"
ORANGE = "#cf5737"


def station_markers(axis, study, entrances=True):
    if entrances:
        study.entrances.plot(ax=axis, color=ORANGE, edgecolor="white", linewidth=0.6,
                             marker="^", markersize=28, zorder=6)
    study.stations.plot(ax=axis, color=PURPLE, edgecolor="white", linewidth=0.9,
                        markersize=68, zorder=7)
    for station in study.stations.itertuples():
        axis.annotate(station.station_name, (station.geometry.x, station.geometry.y),
                      xytext=(5, 7), textcoords="offset points", fontsize=8, weight="bold",
                      color=INK, zorder=8,
                      bbox={"facecolor": "white", "alpha": 0.85, "edgecolor": "none", "pad": 1.3})


def draw_base(axis, study, color=ROADS, width=0.45):
    study.roads.plot(ax=axis, color=color, linewidth=width, zorder=1)
    study.boundary.boundary.plot(ax=axis, color="#637382", linestyle="--", linewidth=0.9, zorder=3)


def draw_buffers(axis, buffers, boundary_only=False):
    low, high = THRESHOLDS_M
    for threshold, color in ((high, BLUE), (low, TEAL)):
        zone = buffers[threshold][1]
        if not boundary_only:
            zone.plot(ax=axis, facecolor=color, edgecolor="none", alpha=0.13, zorder=2)
        zone.boundary.plot(ax=axis, color=color, linewidth=1.05, linestyle="--", zorder=4)


def draw_accessible_roads(axis, roads):
    low, high = THRESHOLDS_M
    for threshold, color, width in ((high, BLUE, 1.55), (low, TEAL, 1.1)):
        if not roads[threshold].empty:
            roads[threshold].plot(ax=axis, color=color, linewidth=width, zorder=5)


def finish(axis, figure, study, path, title, legend):
    west, south, east, north = study.boundary.total_bounds
    margin = 0.045 * max(east - west, north - south)
    axis.set(xlim=(west - margin, east + margin), ylim=(south - margin, north + margin), aspect="equal")
    axis.set_axis_off()
    axis.set_title(title, color=INK, loc="left", fontsize=17, pad=10, weight="bold")
    axis.legend(handles=legend, loc="lower right", frameon=True, framealpha=0.95, fontsize=8)
    scale_x, scale_y = west, south - 0.20 * margin
    axis.plot([scale_x, scale_x + 500], [scale_y, scale_y], color=INK, linewidth=2, clip_on=False)
    axis.text(scale_x + 250, scale_y + 0.12 * margin, "500 m", color=INK, fontsize=8, ha="center")
    figure.text(0.10, 0.029, "© OpenStreetMap contributors  ·  EPSG:32643", color=INK, fontsize=8)
    figure.text(0.10, 0.010, "Provisional entrance links and unverified pedestrian connectors",
                color=INK, fontsize=8)
    figure.savefig(path, dpi=145, facecolor="white")
    plt.close(figure)


def make_maps(study, buffers, roads, routes, output):
    rail = Line2D([], [], marker="o", linestyle="none", color=PURPLE, label="Metro station")
    gate = Line2D([], [], marker="^", linestyle="none", color=ORANGE, label="Mapped entrance")
    extent = Line2D([], [], color="#637382", linestyle="--", label="Study area")
    base = Line2D([], [], color=ROADS, label="Walking network")
    low, high = THRESHOLDS_M
    zone_legend = [Patch(facecolor=color, alpha=0.25, label=f"{threshold:,} m buffer")
                   for threshold, color in ((low, TEAL), (high, BLUE))]
    edge_legend = [Line2D([], [], color=color, linewidth=2, label=f"Within {threshold:,} m along roads")
                   for threshold, color in ((low, TEAL), (high, BLUE))]
    zone_lines = [Line2D([], [], color=color, linestyle="--", label=f"{threshold:,} m buffer edge")
                  for threshold, color in ((low, TEAL), (high, BLUE))]

    figure, axis = plt.subplots(figsize=(10.5, 7.5))
    draw_base(axis, study)
    station_markers(axis, study)
    finish(axis, figure, study, output / "metro_network_map.png",
           "Bengaluru Metro stations and walking network", [rail, gate, base, extent])

    figure, axis = plt.subplots(figsize=(10.5, 7.5))
    draw_base(axis, study, "#c9cfd3", 0.35)
    draw_buffers(axis, buffers)
    station_markers(axis, study)
    finish(axis, figure, study, output / "euclidean_buffers.png",
           "Straight-line accessibility from metro entrances", [*zone_legend, rail, gate])

    figure, axis = plt.subplots(figsize=(10.5, 7.5))
    draw_base(axis, study)
    draw_accessible_roads(axis, roads)
    station_markers(axis, study)
    finish(axis, figure, study, output / "walking_accessibility.png",
           "Walking accessibility toward metro entrances", [*edge_legend, rail, gate])

    figure, axis = plt.subplots(figsize=(10.5, 7.5))
    draw_base(axis, study, "#c9cfd3", 0.35)
    draw_buffers(axis, buffers, boundary_only=True)
    draw_accessible_roads(axis, roads)
    comparison_legend = [*zone_lines, *edge_legend]
    if not routes.empty:
        routes.plot(ax=axis, color=ORANGE, linewidth=2.5, zorder=6)
        for route in routes.itertuples():
            start, end = route.geometry.coords[0], route.geometry.coords[-1]
            axis.plot([start[0], end[0]], [start[1], end[1]], linestyle=":", color=INK, linewidth=1.4, zorder=6)
            axis.scatter(*start, s=17, color=INK, zorder=7)
        comparison_legend.extend([
            Line2D([], [], color=ORANGE, linewidth=2.3, label="Sample walking route"),
            Line2D([], [], color=INK, linestyle=":", label="Same origin and entrance, straight-line"),
        ])
    station_markers(axis, study, entrances=False)
    finish(axis, figure, study, output / "accessibility_comparison.png",
           "Walking distances and straight-line proximity", comparison_legend)

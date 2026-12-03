"""Consistent map plates and statistical figures for the integrated notebook."""

from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import Normalize
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
import numpy as np
import pandas as pd

from src.population import ALL_STATIONS, THRESHOLDS_M
from src.population.visualization import (
    CATEGORY_NAMES, COLORS, ENTRANCE, EXTENT, INK, STATION, TEAL, map_base, population_color,
)

from .data_quality import WEIGHT

BLUE = "#3b6d9a"
ORANGE = "#c08330"
RED = "#a73e54"
GRAY = "#dce4e9"


def legend(axis, *extra):
    axis.legend(handles=[STATION, ENTRANCE, EXTENT, *extra], loc="lower right", fontsize=7)


def map_grid(nrows, ncols, width=10):
    return plt.subplots(nrows, ncols, figsize=(width, 4.6 * nrows), squeeze=False)


def plot_shape(axis, geometry, crs, **kwargs):
    gpd.GeoSeries([geometry], crs=crs).plot(ax=axis, **kwargs)


def context_map(report):
    study = report["inputs"].study
    figure, axes = map_grid(1, 2, 13)
    overview, components = axes[0]
    map_base(overview, study)
    legend(overview, Line2D([], [], color="#7b8f9b", label="Mapped walking graph"))
    overview.set_title("Study extent and mapped pedestrian roads")
    labels = set(study.entrances.component_id)
    main = study.roads.component_id.isin(labels)
    study.roads.loc[main].plot(ax=components, linewidth=.6, color=BLUE)
    study.roads.loc[~main].plot(ax=components, linewidth=.7, color=RED)
    map_base(components, study, roads=False)
    legend(components, Line2D([], [], color=BLUE, label="Component containing a gate"),
           Line2D([], [], color=RED, label="Components without a gate"))
    components.set_title("Weakly connected components")
    return figure


def network_charts(report):
    graph = report["inputs"].study.graph
    figure, axes = plt.subplots(1, 3, figsize=(12, 4))
    degree = np.array([d for _, d in graph.degree()])
    axes[0].hist(degree, bins=np.arange(0, max(degree) + 2) - .5, color=BLUE)
    axes[0].set(xlabel="Directed node degree", ylabel="Nodes", title="Node degree")
    axes[1].hist(report["components"].nodes, bins=np.geomspace(1, report["components"].nodes.max() + 1, 19), color=TEAL)
    axes[1].set(xscale="log", xlabel="Nodes in weak component", ylabel="Components", title="Component sizes")
    stats = report["graph"]
    axes[2].bar(["Route to a gate", "No route"], [stats["road_origins_routable"], stats["road_origins_no_route"]],
                color=[TEAL, RED])
    axes[2].set(ylabel="Sampled road nodes", title="Directed reachability")
    return figure


def walking_charts(report):
    figure, axes = plt.subplots(1, 3, figsize=(13, 4))
    distances = report["station_distances"]
    finite = np.sort(distances[ALL_STATIONS].dropna().to_numpy())
    axes[0].hist(finite, bins=24, color=BLUE)
    axes[0].set(xlabel="Walking metres", ylabel="Routable origins", title="Nearest reachable gate")
    axes[1].step(finite, np.arange(1, len(finite) + 1) / len(distances) * 100, where="post", color=TEAL)
    axes[1].set(xlabel="Walking metres", ylabel="All road origins (%)", title="Cumulative road access")
    names = report["inputs"].study.stations.set_index("station_id").station_name.to_dict()
    labels = [key for key in distances if key != ALL_STATIONS]
    axes[2].boxplot([distances[key].dropna() for key in labels],
                    tick_labels=["SV Road" if key.startswith("swami") else names[key] for key in labels])
    axes[2].set(ylabel="Walking metres", title="Finite station-specific routes")
    for axis in axes[:2]:
        for threshold in THRESHOLDS_M:
            axis.axvline(threshold, color=ORANGE, ls="--", lw=.8)
    return figure


def accessibility_maps(report):
    data = report["inputs"]
    study = data.study
    figure, axes = map_grid(2, 2, 12)
    for row, threshold in enumerate(THRESHOLDS_M):
        zone = data.zones[threshold][ALL_STATIONS]
        plot_shape(axes[row, 0], zone, study.boundary.crs, color="#f2d8a8", alpha=.65, linewidth=0)
        map_base(axes[row, 0], study)
        legend(axes[row, 0], Patch(color="#e9c889", label="Dissolved entrance buffers"))
        axes[row, 0].set_title(f"{threshold:,} m straight-line zone")
        layer = data.layers[f"reachable roads {threshold} m"]
        map_base(axes[row, 1], study)
        layer.plot(ax=axes[row, 1], color=TEAL, linewidth=.85, zorder=4)
        legend(axes[row, 1], Line2D([], [], color=TEAL, label="Reachable road portions"))
        axes[row, 1].set_title(f"{threshold:,} m walking road segments")
    return figure


def circuity_charts(report):
    rows = report["circuity_origins"].dropna(subset="circuity_calculated")
    figure, axes = plt.subplots(1, 3, figsize=(13.5, 4))
    axes[0].hist(rows.circuity_calculated, color=TEAL, bins=22)
    axes[0].set(xlabel="Walking / straight-line distance", ylabel="Road origins", title="Same-gate circuity")
    group = list(rows.groupby("station_id"))
    axes[1].boxplot([part.circuity_calculated for _, part in group],
                    tick_labels=["SV Road" if key.startswith("swami") else key.title() for key, _ in group])
    axes[1].set(ylabel="Circuity", title="Nearest-direct-gate cohorts")
    maximum = rows[["straight_line_m", "network_m"]].max().max()
    axes[2].scatter(rows.straight_line_m, rows.network_m, s=10, alpha=.55, color=BLUE)
    axes[2].plot([0, maximum], [0, maximum], color=ORANGE, ls="--", label="Equal distances")
    axes[2].set(xlabel="Straight-line metres", ylabel="Walking metres", title="Same origin and gate")
    axes[2].legend(fontsize=8)
    return figure


def circuity_map(report):
    figure, axes = map_grid(1, 2, 13)
    axis, routes = axes[0]
    rows = report["circuity_origins"].dropna(subset="circuity_calculated")
    study = report["inputs"].study
    maximum = rows.circuity_calculated.max()
    dot = axis.scatter(rows.origin_x, rows.origin_y, c=rows.circuity_calculated, vmin=1,
                       vmax=maximum, cmap="plasma", s=13, zorder=5)
    figure.colorbar(dot, ax=axis, shrink=.62, label="Same-gate circuity")
    map_base(axis, study)
    legend(axis)
    axis.set_title("Same-gate circuity at sampled nodes")
    map_base(routes, study)
    handles = []
    for row, color in zip(report["detour_routes"].itertuples(), [RED, TEAL, BLUE, ORANGE]):
        plot_shape(routes, row.geometry, study.boundary.crs, color=color, lw=2, zorder=5)
        handles.append(Line2D([], [], color=color, label=f"Node {row.origin_id} ({row.detour_m:,.0f} m detour)"))
    legend(routes, *handles)
    routes.set_title("Three largest observed same-gate detours")
    return figure


def population_maps(report):
    study = report["inputs"].study
    cells = report["inputs"].layers["clipped population cells"].copy()
    cells["native_density"] = cells.population_original / cells.cell_area_m2 * 1e6
    figure, axes = map_grid(1, 2, 13)
    for axis, column, label in zip(axes[0], [WEIGHT, "native_density"],
                                  ["Estimated people in study-cell portion", "Estimated people per km² of native cell"]):
        scale = Normalize(0, cells[column].max())
        population_color(axis, cells, column, scale, "YlGnBu")
        map_base(axis, study, roads=False)
        figure.colorbar(plt.cm.ScalarMappable(norm=scale, cmap="YlGnBu"), ax=axis, shrink=.63, label=label)
        legend(axis)
        axis.set_title(label)
    return figure


def population_charts(report):
    figure, axes = plt.subplots(1, 2, figsize=(10, 4))
    cells = report["inputs"].layers["clipped population cells"]
    axes[0].hist(cells[WEIGHT].dropna(), bins=30, color=BLUE)
    axes[0].set(xlabel="Estimated people per clipped cell", ylabel="Cells", title="Population distribution")
    q = report["quality"]
    axes[1].bar(["Routable", "Linked, no route", "Unlinked"],
                [q["routable_population"], q["linked_no_route_population"], q["unlinked_population"]],
                color=[TEAL, ORANGE, RED])
    axes[1].set(ylabel="Estimated people", title="Population linkage and routing")
    return figure


def coverage_maps(report):
    data = report["inputs"]
    study = data.study
    figure, axes = map_grid(2, 2, 13)
    for idx, threshold in enumerate(THRESHOLDS_M):
        cells = data.layers[f"classified population {threshold} m"]
        direct, walking = axes[idx]
        cells.plot(ax=direct, color=GRAY, linewidth=0, zorder=1)
        part = cells.set_geometry(cells.geometry.intersection(data.zones[threshold][ALL_STATIONS]))
        part = part.loc[part.geometry.area.gt(0)]
        cutoff = data.layers["clipped population cells"][WEIGHT].max()
        population_color(direct, part, "area_weighted_euclidean_population", Normalize(0, cutoff), "YlGnBu")
        figure.colorbar(plt.cm.ScalarMappable(norm=Normalize(0, cutoff), cmap="YlGnBu"),
                        ax=direct, shrink=.55, label="Estimated people in intersected cell")
        map_base(direct, study, roads=False)
        legend(direct)
        direct.set_title(f"{threshold:,} m area-weighted straight-line coverage")
        cells.plot(ax=walking, color=cells.accessibility_class.map(COLORS), linewidth=0)
        map_base(walking, study)
        legend(walking, *(Patch(color=COLORS[key], label=CATEGORY_NAMES[key])
                          for key in CATEGORY_NAMES if key in set(cells.accessibility_class)))
        walking.set_title(f"{threshold:,} m matched-origin accessibility classes")
    return figure


def coverage_charts(report):
    figure, axes = plt.subplots(1, 3, figsize=(14, 4.8))
    table = report["coverage"]
    fields = ("area_weighted_euclidean_pct", "matched_euclidean_pct", "network_pct")
    labels = ("Area-weighted straight-line", "Matched straight-line", "Walking")
    all_rows = table.loc[table.station_id.eq(ALL_STATIONS)]
    for axis, part, title in ((axes[0], all_rows, "Combined population"),
                              (axes[1], table.loc[table.station_id.ne(ALL_STATIONS)], "Station population")):
        x = np.arange(len(part))
        for move, field, label, color in zip((-.24, 0, .24), fields, labels, (BLUE, ORANGE, TEAL)):
            axis.bar(x + move, part[field], width=.23, color=color, label=label)
        names = (["All"] * len(part) if title.startswith("Combined") else
                 [key.replace("swami-vivekananda-road", "SV Road").title() for key in part.station_id])
        axis.set_xticks(x, [f"{n}\n{t:,} m" for n, t in zip(names, part.threshold_m)], fontsize=7)
        axis.set(ylabel="Known study-area population (%)", title=title)
    axes[0].legend(fontsize=7)
    axes[2].bar(all_rows.threshold_m.astype(str), all_rows.matched_difference_people, color=RED)
    axes[2].set(xlabel="Threshold (m)", ylabel="Estimated people", title="Matched coverage gap")
    return figure


def agreement_heatmaps(report):
    figure, axes = plt.subplots(2, 2, figsize=(9.5, 7.8))
    for row, threshold in enumerate(THRESHOLDS_M):
        table = report["matrices"][threshold]
        for axis, field in zip(axes[row], ("cells", "people")):
            absolute = table[field].iloc[:4].to_numpy().reshape(2, 2)
            denom = absolute.sum()
            shares = absolute / denom * 100 if denom > 0 else np.zeros_like(absolute)
            axis.imshow(shares, cmap="Blues", vmin=0, vmax=100)
            for (i, j), number in np.ndenumerate(absolute):
                axis.text(j, i, f"{number:,.0f}\n{shares[i, j]:.1f}%", va="center", ha="center",
                          color="white" if shares[i, j] > 54 else INK)
            axis.set_xticks([0, 1], ["Network within", "Network outside"])
            axis.set_yticks([0, 1], ["Direct within", "Direct outside"])
            axis.set_title(f"{threshold:,} m · {field}\nUnknown links excluded: {table.at['network_link_unknown', field]:,.0f}",
                           fontsize=10)
    return figure


def gap_map(report):
    study = report["inputs"].study
    gaps = report["gap_layer"]
    figure, axes = map_grid(1, 2, 13)
    order = {"euclidean_only": ORANGE, "disconnected_component": "#5e519f", "failed_network_link": RED}
    for axis, threshold in zip(axes[0], THRESHOLDS_M):
        part = gaps.loc[gaps.threshold_m.eq(threshold)].sort_values(WEIGHT)
        for key, color in order.items():
            selected = part.loc[part.gap.eq(key)]
            if not selected.empty:
                selected.plot(ax=axis, color=color, lw=0, zorder=2)
        map_base(axis, study)
        legend(axis, *(Patch(color=color, label=name.replace("_", " ").title()) for name, color in order.items()))
        axis.set_title(f"{threshold:,} m · mapped categories can overlap")
    return figure


def gap_charts(report):
    figure, axis = plt.subplots(figsize=(10.5, 4.5))
    gaps = report["gaps"].loc[lambda d: d.gap.ne("network_only_review")].pivot(
        index="gap", columns="threshold_m", values="estimated_people")
    gaps.index = gaps.index.str.replace("_", " ").str.capitalize()
    gaps.plot.barh(ax=axis, color=[BLUE, TEAL])
    axis.set(xlabel="Estimated people", ylabel=None, title="Potential gap categories (overlap allowed)")
    axis.legend(title="Threshold (m)")
    return figure


def zoom_context(axis, study, geometry, radius, *, render_gate_points=True):
    area = geometry.centroid
    limits = (area.x - radius, area.y - radius, area.x + radius, area.y + radius)
    study.roads.cx[limits[0]:limits[2], limits[1]:limits[3]].plot(ax=axis, color="#7c8992", lw=.7)
    if render_gate_points:
        gates = study.entrances.cx[limits[0]:limits[2], limits[1]:limits[3]]
        if not gates.empty:
            gates.plot(ax=axis, color=ORANGE, marker="^", markersize=32, zorder=5)
    axis.set(xlim=(limits[0], limits[2]), ylim=(limits[1], limits[3]), aspect="equal")
    axis.set_axis_off()
    bar = 25 if radius < 100 else 100
    x, y = area.x - .85 * radius, area.y - .85 * radius
    axis.plot([x, x + bar], [y, y], color=INK, lw=1.8)
    axis.text(x + bar / 2, y + .08 * radius, f"{bar} m", ha="center", fontsize=7)
    axis.annotate("N", xy=(.91, .91), xytext=(.91, .79), xycoords="axes fraction",
                  ha="center", arrowprops={"arrowstyle": "-|>", "color": INK}, fontsize=8)


def connector_maps(report):
    study = report["inputs"].study
    figure, axes = map_grid(1, 3, 12)
    for axis, row in zip(axes[0], report["connectors"].itertuples()):
        zoom_context(axis, study, row.geometry, 60)
        plot_shape(axis, row.geometry, study.boundary.crs, color=RED, lw=3, zorder=4)
        title = "SV Road" if row.station_id.startswith("swami") else row.station_id.title()
        axis.set_title(f"{title} · {row.length_m:.2f} m\nOSM node {row.graph_node_id}", fontsize=10)
    figure.legend(handles=[ENTRANCE, Line2D([], [], color=RED, label="Provisional connection"),
                           Line2D([], [], color="#7c8992", label="Mapped walking graph")],
                  loc="lower center", bbox_to_anchor=(.5, .075), ncol=3, fontsize=8)
    return figure


def priority_map(report):
    study = report["inputs"].study
    figure, axes = map_grid(1, 3, 12)
    kinds = ("euclidean_only", "disconnected_component", "failed_network_link")
    for axis, kind in zip(axes[0], kinds):
        part = report["sites"].loc[lambda rows: rows.gap.eq(kind) & rows.threshold_m.eq(800)]
        if part.empty:
            axis.set_axis_off()
            continue
        row = part.sort_values(WEIGHT, ascending=False).iloc[0]
        zoom_context(axis, study, row.geometry, 250)
        plot_shape(axis, row.geometry, study.boundary.crs, color=ORANGE, alpha=.75)
        axis.scatter([row.origin_easting], [row.origin_northing], color=RED, s=14, zorder=6)
        axis.set_title(f"{kind.replace('_', ' ').capitalize()}\n{row[WEIGHT]:,.0f} estimated people", fontsize=9)
    figure.legend(handles=[ENTRANCE, Patch(color=ORANGE, label="Clipped population cell"),
                           Line2D([], [], marker="o", linestyle="none", color=RED, label="Representative origin")],
                  loc="lower center", bbox_to_anchor=(.5, .075), ncol=3, fontsize=8)
    return figure


def station_maps(report):
    study = report["inputs"].study
    figure, axes = map_grid(1, 3, 15)
    for axis, station in zip(axes[0], study.stations.sort_values("station_id").itertuples()):
        zone = report["inputs"].zones[1200][station.station_id]
        plot_shape(axis, zone, study.boundary.crs, color="#f2d8a8", linewidth=0, alpha=.65)
        map_base(axis, study)
        report["inputs"].layers["reachable roads 1200 m"].loc[
            lambda rows: rows.station_id.eq(station.station_id)
        ].plot(ax=axis, color=TEAL, linewidth=.85, zorder=4)
        legend(axis, Patch(color="#f2d8a8", label="1,200 m straight-line"),
               Line2D([], [], color=TEAL, label="1,200 m walking roads"))
        axis.set_title(station.station_name, fontsize=10)
    return figure


def sensitivity_charts(report):
    figure, axes = plt.subplots(1, 3, figsize=(15, 4.8))
    cases = report["scenarios"]
    combined = cases.loc[(cases.removed_connectors.ne(2)) & cases.station_id.eq(ALL_STATIONS)].copy()
    combined["label"] = combined.scenario.str.replace("entrance-node-", "", regex=False)
    combined.pivot(index="label", columns="threshold_m", values="network_pct").plot.barh(ax=axes[0], color=[BLUE, TEAL])
    axes[0].set(xlabel="Known population covered (%)", ylabel=None, title="Connector removals")
    base = cases.loc[cases.removed_connectors.isin([0, 3]) & cases.station_id.ne(ALL_STATIONS) &
                     cases.threshold_m.eq(1200)].copy()
    base["station"] = base.station_id.str.replace("swami-vivekananda-road", "SV Road")
    base.pivot(index="station", columns="scenario", values="network_population").plot.barh(ax=axes[1], color=[ORANGE, TEAL])
    axes[1].set(xlabel="Estimated people", ylabel=None, title="Station impact at 1,200 m")
    links = report["linking"].loc[lambda rows: rows.connectors.eq("none removed")]
    for (method, t), rows in links.groupby(["method", "threshold_m"]):
        rows = rows.sort_values("link_limit_m")
        axes[2].plot(rows.link_limit_m, rows.network_pct, marker="o", label=f"{method}, {t:,} m",
                     linestyle="-" if method == "nearest node" else "--")
    axes[2].set(xlabel="Link limit (m)", ylabel="Known population covered (%)", title="Nearest node vs edge")
    axes[2].legend(fontsize=7)
    return figure


FIGURES = {
    "maps/study_and_components": (context_map, "Study area and pedestrian network"),
    "charts/network_structure": (network_charts, "Network structure and reachability"),
    "charts/walking_distances": (walking_charts, "Walking distance distributions"),
    "maps/walking_and_straight_line": (accessibility_maps, "Road accessibility and entrance buffers"),
    "charts/circuity": (circuity_charts, "Walking detours at sampled road origins"),
    "maps/spatial_circuity": (circuity_map, "Same-gate circuity and example detours"),
    "maps/population_and_density": (population_maps, "Projected population distribution"),
    "charts/population_linkage": (population_charts, "Population weights and network linkage"),
    "maps/population_coverage": (coverage_maps, "Population coverage and agreement"),
    "charts/coverage_comparison": (coverage_charts, "Straight-line and network population coverage"),
    "evaluation/agreement_heatmaps": (agreement_heatmaps, "Matched accessibility agreement"),
    "maps/potential_gaps": (gap_map, "Potential areas for field review"),
    "charts/gap_populations": (gap_charts, "Estimated population in potential gap categories"),
    "maps/priority_site_details": (priority_map, "Highest-population review cells at 800 m"),
    "sensitivity/connector_locations": (connector_maps, "Unverified pedestrian connections"),
    "sensitivity/connector_and_linking": (sensitivity_charts, "Sensitivity to connectors and origin linkage"),
    "maps/station_comparison": (station_maps, "Station comparison on shared extents"),
}


def export_figures(report, folder: Path):
    population = report["inputs"].source
    for name, (draw, title) in FIGURES.items():
        target = folder / f"{name}.png"
        target.parent.mkdir(parents=True, exist_ok=True)
        figure = draw(report)
        figure.suptitle(title, fontsize=16, weight="bold", color=INK)
        figure.tight_layout(rect=(.02, .13 if "locations" in name or "site_details" in name else .055, .99, .91))
        figure.text(.03, .025, f"EPSG:32643  ·  © OpenStreetMap contributors  ·  "
                               f"European Commission JRC {population['product']}, {population['population_year']} projection",
                    color=INK, fontsize=8)
        figure.savefig(target, dpi=300, facecolor="white")
        plt.close(figure)
    return len(FIGURES)

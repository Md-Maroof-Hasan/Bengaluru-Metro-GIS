"""GIS maps and comparison charts for population cell estimates."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import Normalize
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from . import ALL_STATIONS, THRESHOLDS_M

COLORS = {
    "both": "#137d73", "euclidean_only": "#ebaa51", "network_only": "#8755a4",
    "neither": "#d6dfe6", "network_link_unknown": "#ca6271", "unknown_population": "#857d7d",
}
CATEGORY_NAMES = {
    "both": "Both methods", "euclidean_only": "Straight-line only", "network_only": "Network only",
    "neither": "Neither threshold", "network_link_unknown": "Link unknown", "unknown_population": "No population data",
}
GAP_COLORS = {"euclidean_only": "#df983c", "disconnected_component": "#594ba2", "failed_network_link": "#c45164"}
GAP_NAMES = {
    "euclidean_only": "Straight-line only", "disconnected_component": "Disconnected roads",
    "failed_network_link": "Link limit exceeded",
}
TEAL = COLORS["both"]
INK = "#243445"

STATION = Line2D([], [], marker="o", color="#552c70", linestyle="none", label="Metro station")
ENTRANCE = Line2D([], [], marker="^", color="#a94b23", linestyle="none", label="Mapped entrance")
EXTENT = Line2D([], [], color="#374756", linestyle="--", label="Study area")


def map_base(axis, study, *, roads=True):
    west, south, east, north = study.boundary.total_bounds
    spread = max(east - west, north - south)
    margin = 0.055 * spread
    if roads:
        study.roads.plot(ax=axis, color="#7b8f9b", linewidth=0.27, alpha=0.65, zorder=3)
    study.boundary.boundary.plot(ax=axis, color="#374756", linewidth=1.0, linestyle="--", zorder=4)
    study.entrances.plot(ax=axis, color="#a94b23", marker="^", markersize=25,
                         edgecolor="white", linewidth=0.6, zorder=6)
    study.stations.plot(ax=axis, color="#552c70", markersize=57, edgecolor="white", linewidth=1.0, zorder=7)
    for station in study.stations.itertuples():
        title = "SV Road" if station.station_id == "swami-vivekananda-road" else station.station_name
        axis.annotate(title, (station.geometry.x, station.geometry.y), xytext=(5, 8), textcoords="offset points",
                      fontsize=8, color=INK, weight="bold", zorder=8,
                      bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.86, "pad": 1.4})
    axis.set(xlim=(west - margin, east + margin), ylim=(south - margin, north + margin), aspect="equal")
    axis.set_axis_off()
    x, y = west + 0.05 * margin, south - 0.27 * margin
    axis.plot([x, x + 500], [y, y], color=INK, linewidth=2, zorder=9)
    axis.text(x + 250, y + 0.17 * margin, "500 m", ha="center", fontsize=8, color=INK)
    axis.annotate("N", xy=(0.96, 0.93), xytext=(0.96, 0.84), xycoords="axes fraction", ha="center",
                  arrowprops={"arrowstyle": "-|>", "color": INK}, color=INK, fontsize=9, zorder=9)


def save(figure, output, filename, source_line, note=None):
    figure.text(0.055, 0.035, f"{source_line}  ·  EPSG:32643  ·  © OpenStreetMap contributors", color=INK, fontsize=8)
    if note:
        figure.text(0.055, 0.015, note, color=INK, fontsize=8)
    figure.savefig(output / filename, dpi=175, facecolor="white")
    plt.close(figure)


def population_color(axis, cells, column, scale, cmap):
    known = cells.loc[cells[column].notna()]
    unknown = cells.loc[cells[column].isna()]
    if not known.empty:
        known.plot(ax=axis, column=column, cmap=cmap, norm=scale, linewidth=0, zorder=2)
    if not unknown.empty:
        unknown.plot(ax=axis, color=COLORS["unknown_population"], linewidth=0, zorder=2)


def map_panels(study, cells_by_threshold, zones, output, source_line):
    starting_cells = cells_by_threshold[THRESHOLDS_M[0]]
    maximum = max(1, float(starting_cells.population_in_study_area.max()))
    scale = Normalize(0, maximum)
    figure, axis = plt.subplots(figsize=(10.5, 8.6))
    population_color(axis, starting_cells, "population_in_study_area", scale, "YlGnBu")
    map_base(axis, study, roads=False)
    axis.set_title("Estimated population within the study area", loc="left", color=INK, weight="bold", fontsize=16)
    figure.colorbar(plt.cm.ScalarMappable(norm=scale, cmap="YlGnBu"), ax=axis,
                    fraction=0.034, pad=0.02, label="People in each study-area cell portion")
    axis.legend(handles=[STATION, ENTRANCE, EXTENT], loc="lower right", fontsize=8)
    save(figure, output, "population_distribution.png", source_line)

    for threshold, cells in cells_by_threshold.items():
        figure, axis = plt.subplots(figsize=(10.5, 8.6))
        cells.plot(ax=axis, color="#e6ecf0", linewidth=0, zorder=1)
        zone = zones[threshold][ALL_STATIONS]
        direct = cells.set_geometry(cells.geometry.intersection(zone))
        direct = direct.loc[~direct.geometry.is_empty & direct.geometry.area.gt(0)]
        population_color(axis, direct, "area_weighted_euclidean_population", scale, "YlGnBu")
        map_base(axis, study, roads=False)
        axis.set_title(f"Population in the {threshold:,} m straight-line zone", loc="left", color=INK, weight="bold", fontsize=16)
        figure.colorbar(plt.cm.ScalarMappable(norm=scale, cmap="YlGnBu"), ax=axis,
                        fraction=0.034, pad=0.02, label="Estimated people in each intersected cell portion")
        axis.legend(handles=[STATION, ENTRANCE, EXTENT], loc="lower right", fontsize=8)
        save(figure, output, f"euclidean_population_coverage_{threshold}m.png", source_line,
             "Area-weighted intersection of the dissolved entrance buffers and the population grid")

        figure, axis = plt.subplots(figsize=(10.5, 8.6))
        reachable = cells[f"covered_{threshold}m"].fillna(False).to_numpy(dtype=bool)
        status = np.select(
            [cells.population_status.ne("valid"), cells.mapping_status.ne("linked"), reachable],
            ["Unknown population data", "Network link unknown", "Within threshold"],
            default="Outside threshold or no route",
        )
        palette = {"Within threshold": TEAL, "Outside threshold or no route": COLORS["neither"],
                   "Network link unknown": COLORS["network_link_unknown"], "Unknown population data": COLORS["unknown_population"]}
        cells.plot(ax=axis, color=[palette[key] for key in status], linewidth=0, zorder=2)
        map_base(axis, study)
        axis.set_title(f"Modelled {threshold:,} m walking coverage by population cell",
                       loc="left", color=INK, weight="bold", fontsize=16)
        axis.legend(handles=[*(Patch(facecolor=color, label=label) for label, color in palette.items()
                               if label in status), STATION, ENTRANCE, EXTENT], loc="lower right", fontsize=8)
        save(figure, output, f"network_population_coverage_{threshold}m.png", source_line,
             "Representative cell origins · assumed links and provisional entrance connectors")

    figure, axes = plt.subplots(1, 2, figsize=(15.3, 7))
    for axis, (threshold, cells) in zip(axes, cells_by_threshold.items()):
        cells.plot(ax=axis, color="#e6ecf0", linewidth=0, zorder=1)
        for key, color in GAP_COLORS.items():
            selected = cells.loc[cells.gap_type.eq(key) & cells.high_population_priority]
            if not selected.empty:
                selected.plot(ax=axis, color=color, linewidth=0, zorder=2)
        map_base(axis, study)
        axis.set_title(f"{threshold:,} m threshold", color=INK)
    figure.suptitle("Potential walking-access gaps in higher-population cells", weight="bold", fontsize=17, color=INK)
    figure.legend(handles=[*(Patch(facecolor=color, label=GAP_NAMES[key]) for key, color in GAP_COLORS.items()),
                           STATION, ENTRANCE], loc="lower center", bbox_to_anchor=(0.5, 0.06), ncol=5, fontsize=9)
    save(figure, output, "potential_accessibility_gaps.png", source_line,
         "Priority cells are the upper quartile of study-area population among positive-population cells")


def comparison_chart(metrics, study, output, source_line):
    figure, axes = plt.subplots(1, 3, figsize=(16.5, 6.4))
    figure.subplots_adjust(left=0.06, right=0.97, top=0.83, bottom=0.24, wspace=0.37)
    names = study.stations.set_index("station_id").station_name.to_dict()
    names["swami-vivekananda-road"] = "SV Road"
    for axis, subset, title in (
        (axes[0], metrics.loc[metrics.station_id.ne(ALL_STATIONS)], "By station"),
        (axes[1], metrics.loc[metrics.station_id.eq(ALL_STATIONS)], "Combined coverage"),
    ):
        labels = [f"{names.get(row.station_id, '')}\n{row.threshold_m:,} m".strip() for row in subset.itertuples()]
        positions = np.arange(len(labels))
        for shift, field, label, color in (
            (-0.25, "area_weighted_euclidean_pct", "Area-weighted straight-line", "#7184ca"),
            (0, "matched_euclidean_pct", "Matched straight-line", "#e3a348"),
            (0.25, "network_pct", "Walking", TEAL),
        ):
            axis.bar(positions + shift, subset[field].astype(float), width=0.23, color=color, label=label)
        axis.set_xticks(positions, labels, fontsize=7.5)
        axis.set_ylim(0, 100)
        axis.set_ylabel("Known study-area population (%)")
        axis.set_title(title, color=INK)
        axis.grid(axis="y", color="#dce4e8", alpha=0.6)
        axis.set_axisbelow(True)
    totals = metrics.loc[metrics.station_id.eq(ALL_STATIONS)]
    bottom = np.zeros(len(totals))
    for category in ("both", "euclidean_only", "network_only", "neither", "network_link_unknown"):
        people = totals[f"{category}_population"].to_numpy()
        axes[2].bar(range(len(totals)), people, bottom=bottom, color=COLORS[category], label=CATEGORY_NAMES[category])
        bottom += people
    axes[2].set_xticks(range(len(totals)), [f"{m:,} m" for m in totals.threshold_m])
    axes[2].set_ylabel("Estimated people")
    axes[2].set_title("Matched accessibility classes", color=INK)
    for axis, centre in ((axes[0], 0.185), (axes[2], 0.84)):
        handles, labels = axis.get_legend_handles_labels()
        figure.legend(handles, labels, loc="lower center", bbox_to_anchor=(centre, 0.07), fontsize=8)
    figure.suptitle("Estimated population coverage at two thresholds", color=INK, weight="bold", fontsize=17)
    save(figure, output, "population_coverage_comparison.png", source_line,
         "Station estimates overlap. Combined estimates count each person-weight once.")


def sensitivity_chart(table, output, source_line):
    subset = table.loc[table.station_id.eq(ALL_STATIONS)]
    figure, axes = plt.subplots(1, 2, figsize=(11.5, 6.3))
    figure.subplots_adjust(top=0.82, bottom=0.22, wspace=0.3)
    for axis, (threshold, values) in zip(axes, subset.groupby("threshold_m", sort=True)):
        for case, path in values.groupby("scenario", sort=True):
            label = "Baseline" if case == "baseline" else "Without provisional connectors"
            axis.plot(path.link_limit_m, path.network_pct, marker="o", label=label,
                      color=TEAL if case == "baseline" else "#a94b23")
        axis.set(xlabel="Maximum origin link (m)", ylabel="Known population covered (%)", title=f"{threshold:,} m walking")
        axis.set_xticks(sorted(values.link_limit_m.unique()))
        axis.grid(axis="y", color="#dce4e8")
    handles, labels = axes[0].get_legend_handles_labels()
    figure.legend(handles, labels, loc="lower center", bbox_to_anchor=(0.5, 0.072), fontsize=8, ncol=2)
    figure.suptitle("Sensitivity to origin links and provisional connectors", weight="bold", color=INK, fontsize=16)
    save(figure, output, "sensitivity_comparison.png", source_line,
         "The conservative scenario removes the six provisional directed arcs and keeps the origin candidates fixed.")


def render_maps(study, cells, zones, metrics, sensitivity, output, source_line):
    map_panels(study, cells, zones, output, source_line)
    comparison_chart(metrics, study, output, source_line)
    if sensitivity is not None:
        sensitivity_chart(sensitivity, output, source_line)

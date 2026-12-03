"""Produce the Halasuru evidence plate and controlled boundary figure."""

import json
from pathlib import Path
import sqlite3

import geopandas as gpd
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from shapely.geometry import box

from src.population.visualization import INK

from .geographic_audit import audit

TEAL = "#11796e"
RED = "#ae3952"
GRAY = "#697b87"
GOLD = "#b28327"


def halasuru_figure(inputs, result):
    connector = result.evidence["connector"]
    center = connector.centroid
    radius = 64
    limits = center.x - radius, center.y - radius, center.x + radius, center.y + radius
    roads = inputs.study.roads
    roads = roads.loc[roads.geometry.intersects(box(*limits)) & roads.source.ne("manual_snap")]
    shape = gpd.GeoSeries([connector], crs=roads.crs)
    evidence = result.evidence["geometries"]
    figure, axes = plt.subplots(1, 2, figsize=(12, 6.4))
    for index, axis in enumerate(axes):
        roads.plot(ax=axis, color=GRAY, linewidth=1.2)
        for kind, color, width in (("railway", GOLD, 1.3), ("sidewalk", TEAL, 3), ("barrier", RED, 1.2)):
            group = evidence.loc[evidence.kind.eq(kind)]
            if len(group):
                group.plot(ax=axis, color=color, linewidth=width, zorder=4)
        shape.plot(ax=axis, color=RED, linestyle="-" if index == 0 else ":",
                   linewidth=3 if index == 0 else 2, zorder=5)
        for i, item in enumerate(result.endpoints.itertuples()):
            p = item.geometry
            axis.scatter(p.x, p.y, marker="o" if i == 0 else "s", s=40,
                         color=RED if i == 0 else TEAL, zorder=7)
        gate, junction = result.endpoints.geometry
        axis.annotate("Mapped Halasuru gate\nOSM 3820147040", (gate.x, gate.y), xytext=(-18, 30),
                      textcoords="offset points", ha="right", color=INK,
                      arrowprops={"arrowstyle": "-", "color": RED}, fontsize=9)
        axis.annotate("Modelled sidewalk junction", (junction.x, junction.y), xytext=(16, -29),
                      textcoords="offset points", color=INK,
                      arrowprops={"arrowstyle": "-", "color": TEAL}, fontsize=9)
        axis.annotate("N", xy=(.92, .91), xytext=(.92, .81), xycoords="axes fraction", ha="center",
                      arrowprops={"arrowstyle": "-|>", "color": INK}, color=INK)
        x, y = limits[0] + 5, limits[1] + 6
        axis.plot([x, x + 25], [y, y], linewidth=1.8, color=INK)
        axis.text(x + 12.5, y + 2, "25 m", ha="center", fontsize=8, color=INK)
        axis.set(xlim=(limits[0], limits[2]), ylim=(limits[1], limits[3]), aspect="equal")
        axis.set_axis_off()
        title = ("A · provisional connector included", "B · Halasuru connector excluded")[index]
        name = "Gate belongs to road component 1" if index == 0 else "Gate is isolated; road component remains"
        axis.set_title(f"{title}\n{name}", color=INK, fontsize=11)
    figure.suptitle("Halasuru pedestrian connection · 5.74 m gap", color=INK, weight="bold", fontsize=16)
    figure.legend(handles=[
        Line2D([], [], color=GRAY, label="Mapped walk network · component 1"),
        Line2D([], [], color=TEAL, lw=3, label="OSM sidewalk 1355380616"),
        Line2D([], [], color=GOLD, label="Mapped railway"),
        Line2D([], [], color=RED, lw=3, label="Provisional connector"),
        Line2D([], [], color=RED, ls=":", label="Excluded from graph"),
    ], loc="lower center", bbox_to_anchor=(.5, .083), ncol=3, fontsize=8)
    figure.text(.065, .028, "EPSG:32643 · © OpenStreetMap contributors · 27 November 2026 snapshot · current access unverified",
                color=INK, fontsize=8)
    figure.tight_layout(rect=(.035, .16, .97, .90))
    return figure


def boundary_figure(result):
    boundary = result.boundaries
    figure, axes = plt.subplots(1, 2, figsize=(10.2, 4.4))
    axes[0].plot(boundary.buffer_m, boundary.routable_population, marker="o", color=TEAL)
    axes[0].set(title="Potential routes to any metro gate", ylabel="Estimated linked people with a route")
    for distance, color in ((800, TEAL), (1200, RED)):
        axes[1].plot(boundary.buffer_m, boundary[f"population_{distance}m"], marker="o",
                     label=f"{distance:,} m walking", color=color)
    axes[1].set(title="Walking coverage within each threshold", ylabel="Estimated people within threshold")
    axes[1].legend()
    for axis in axes:
        axis.set(xlabel="Extra routing buffer (m)", xticks=boundary.buffer_m.tolist())
        axis.ticklabel_format(axis="y", style="plain", useOffset=False)
        axis.grid(axis="y", alpha=.2)
    figure.suptitle("Study-boundary sensitivity with population area and origin links fixed", color=INK, fontsize=14)
    figure.text(.065, .025, "© OpenStreetMap contributors · European Commission JRC GHS-POP R2023A, 2025 projection",
                color=INK, fontsize=8)
    figure.tight_layout(rect=(0, .07, 1, .90))
    return figure


def write_completion_results(root, tables, figures):
    inputs, result = audit(root)
    tables.mkdir(parents=True, exist_ok=True)
    figures.mkdir(parents=True, exist_ok=True)
    for name, table in (
        ("entrance_audit", result.entrances), ("halasuru_endpoints", result.endpoints.drop(columns="geometry")),
        ("halasuru_scenarios", result.halasuru), ("boundary_sensitivity", result.boundaries),
    ):
        table.to_csv(tables / f"{name}.csv", index=False, float_format="%.9f")
    path = tables / "geographic_audit.gpkg"
    result.endpoints.to_file(path, layer="halasuru_endpoints", engine="pyogrio")
    result.evidence["geometries"].to_file(path, layer="halasuru_osm_evidence", engine="pyogrio")
    gpd.GeoDataFrame({"status": ["provisional"]}, geometry=[result.evidence["connector"]],
                     crs=inputs.study.boundary.crs).to_file(path, layer="halasuru_connector", engine="pyogrio")
    db = sqlite3.connect(path)
    try:
        db.execute("PRAGMA journal_mode=DELETE")
    finally:
        db.close()
    evidence = {key: value for key, value in result.evidence.items() if key not in {"geometries", "barriers", "connector"}}
    (tables / "halasuru_source_evidence.json").write_text(json.dumps(evidence, indent=2) + "\n")
    for name, figure in (("halasuru_detail", halasuru_figure(inputs, result)),
                         ("boundary_sensitivity", boundary_figure(result))):
        figure.savefig(figures / f"{name}.png", dpi=300, facecolor="white")
        figure.savefig(figures / f"{name}.pdf", facecolor="white")
        plt.close(figure)
    return result

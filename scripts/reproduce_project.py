"""Rebuild all four project stages and the geographic audit in a fresh folder."""

import argparse
from pathlib import Path
from shutil import copy2, copytree
import subprocess
import sys

from src.accessibility.run_analysis import run_analysis as walking_analysis
from src.final_analysis import ROOT
from src.final_analysis.completion_figures import write_completion_results
from src.final_analysis.geographic_audit import SNAPSHOT
from src.final_analysis.run_analysis import analyze, write_results
from src.final_analysis.visualization import export_figures
from src.population.run_analysis import options as population_options, run_analysis as population_analysis
from src.reproduce_handoff import reproduce


def regenerate(root, output):
    output = output.resolve()
    reproduce(root, output)
    raw = root / "data/raw"
    processed = output / "data/processed"
    results = output / "data/results"
    maps = output / "outputs"
    subprocess.run([
        sys.executable, "-m", "src.prepare_data", "--mode", "sample", "--offline",
        "--osm-xml", str(raw / "downloaded_source_data" / SNAPSHOT),
        "--output-root", str(output / "source_preparation"),
    ], cwd=root, check=True)
    copytree(raw, output / "data/raw", ignore=lambda folder, files: {"osmnx_cache"}.intersection(files))
    copytree(root / "config", output / "config")
    for name in ("entrance_evidence_review.csv", "manual_connector_evidence_review.csv", "entrance_gaps.csv"):
        copy2(root / "data/processed" / name, processed / name)
    walking_analysis(processed, results, maps / "accessibility")
    population_analysis(population_options([
        "--offline", "--cache-dir", str(output / "data/raw/population"),
        "--input-dir", str(processed), "--teammate2-dir", str(results),
        "--results-dir", str(results / "population"), "--maps-dir", str(maps / "population"),
    ]))
    final = results / "final_analysis"
    figures = maps / "final_analysis"
    analytical = analyze(output)
    write_results(analytical, final)
    export_figures(analytical, figures)
    write_completion_results(output, final, figures / "sensitivity")
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", type=Path, required=True, help="Fresh destination for all four stages")
    args = parser.parse_args()
    print(f"Complete offline reproduction saved in {regenerate(ROOT, args.output_root)}")


if __name__ == "__main__":
    main()

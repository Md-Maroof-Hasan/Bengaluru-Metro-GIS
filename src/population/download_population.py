"""Fetch or rebuild the pinned, native-grid GHS-POP study window."""

import argparse
from hashlib import file_digest, sha256
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import rasterio
from rasterio.windows import Window
import requests

from . import DEFAULT_POPULATION_YEAR, PROJECT_ROOT

SOURCE_METADATA = PROJECT_ROOT / "data/raw/population/source_metadata.json"


def sha256_file(path):
    """Hash a caller-selected local dataset or an internal pipeline file."""
    local_file = Path(path).resolve(strict=True)
    if not local_file.is_file():
        raise ValueError(f"Expected a regular local file, got {local_file}.")
    with local_file.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


def source_metadata():
    return json.loads(SOURCE_METADATA.read_text(encoding="utf-8"))


def file_in_directory(directory, filename):
    """Keep generated files within the explicitly selected cache or staging directory."""
    path = directory / filename
    if filename in {"", ".", ".."} or Path(filename).name != filename or path.is_symlink():
        raise ValueError(f"Expected a direct, non-symlink file under {directory}.")
    return path


def read_window(archive_path, target, metadata):
    """Copy an aligned source window with Rasterio, preserving original values."""
    archive_path = Path(archive_path).resolve(strict=True)
    if sha256_file(archive_path) != metadata["archive_sha256"]:
        raise ValueError("The JRC archive checksum differs from the recorded source.")
    manifest = metadata["subset"]
    window = Window(*manifest["window_col_row_width_height"])
    with TemporaryDirectory() as temp, ZipFile(archive_path) as archive:
        tile_path = file_in_directory(Path(temp), metadata["raster_member"])
        with archive.open(metadata["raster_member"]) as member, tile_path.open("wb") as out:
            shutil.copyfileobj(member, out)
        if sha256_file(tile_path) != metadata["raster_sha256"]:
            raise ValueError("The native raster checksum differs from the recorded source.")
        with rasterio.open(tile_path) as source:
            if source.crs.to_string() != metadata["crs"] or list(source.res) != metadata["resolution_m"]:
                raise ValueError("The downloaded JRC tile has unexpected CRS or resolution.")
            pixels = source.read(1, window=window)
            if sha256(pixels.tobytes()).hexdigest() != manifest["pixels_sha256"]:
                raise ValueError("The rebuilt study-window values differ from the pinned grid.")
            profile = {
                "driver": "GTiff", "count": 1, "width": int(window.width), "height": int(window.height),
                "dtype": source.dtypes[0], "crs": source.crs, "nodata": source.nodata,
                "transform": source.window_transform(window), "compress": "deflate",
            }
            with rasterio.open(target, "w", **profile) as result:
                result.write(pixels, 1)
                result.update_tags(**source.tags())
                result.update_tags(
                    source_url=metadata["download_url"], population_year=metadata["population_year"],
                    population_units=metadata["units"], source_tile=metadata["tile_id"],
                    source_col_offset=int(window.col_off), source_row_offset=int(window.row_off),
                )


def verify_cached_subset(path, metadata):
    manifest = metadata["subset"]
    col, row, width, height = manifest["window_col_row_width_height"]
    with rasterio.open(path) as source:
        pixels = source.read(1)
        tags = source.tags()
        if not (
            source.crs and source.crs.to_string() == metadata["crs"]
            and [source.width, source.height] == [width, height]
            and list(source.transform)[:6] == manifest["transform"]
            and source.nodata == metadata["nodata"]
            and tags.get("source_col_offset") == str(col) and tags.get("source_row_offset") == str(row)
            and tags.get("population_year") == str(metadata["population_year"])
            and tags.get("population_units") == metadata["units"]
            and sha256(pixels.tobytes()).hexdigest() == manifest["pixels_sha256"]
        ):
            raise ValueError(f"Cached raster {path} differs from the pinned native study-window grid.")


def acquire_population(cache_dir, year=DEFAULT_POPULATION_YEAR, *, offline=False, archive_path=None):
    metadata = source_metadata()
    if year != metadata["population_year"]:
        raise ValueError(f"The pinned download is {metadata['population_year']}. For another year supply a local raster.")
    cache_dir = Path(cache_dir).resolve()
    target = file_in_directory(cache_dir, metadata["subset"]["filename"])
    if target.exists():
        if not target.is_file():
            raise ValueError(f"Expected a regular population cache file at {target}.")
        verify_cached_subset(target, metadata)
        return target
    if offline and archive_path is None:
        raise FileNotFoundError(f"No cached {year} population window at {target}. Supply a raster or the JRC tile.")
    cache_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=cache_dir, prefix=".ghs-") as temp:
        temporary = Path(temp)
        if archive_path is None:
            archive_path = temporary / "tile.zip"
            with requests.get(metadata["download_url"], stream=True, timeout=(20, 120)) as response:
                response.raise_for_status()
                with archive_path.open("wb") as out:
                    for chunk in response.iter_content(chunk_size=1_048_576):
                        out.write(chunk)
        staged = temporary / target.name
        read_window(Path(archive_path), staged, metadata)
        verify_cached_subset(staged, metadata)
        staged.replace(target)
    return target


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-dir", type=Path, default=SOURCE_METADATA.parent)
    parser.add_argument("--population-year", type=int, default=DEFAULT_POPULATION_YEAR)
    parser.add_argument("--archive", type=Path, help="Rebuild from a locally downloaded official tile ZIP.")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args(argv)
    try:
        target = acquire_population(args.cache_dir, args.population_year, offline=args.offline, archive_path=args.archive)
    except (OSError, ValueError) as error:
        print(f"Population acquisition failed. {error}", file=sys.stderr)
        return 1
    print(f"Verified 2025 GHS-POP raster: {target}\nSHA-256: {sha256_file(target)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

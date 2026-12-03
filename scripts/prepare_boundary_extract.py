"""Build a wider walking-only XML clip from the checksum-matched Karnataka PBF."""

import argparse
import gzip
from hashlib import file_digest
from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryDirectory

EXPECTED = "ad166a6c7b24e863f4c6b230bb6e000563567ed047056ae07f1221752ace8f55"
BOUNDS = 77.58, 12.93, 77.69, 13.032


def create_clip(source, destination):
    import osmium

    with source.open("rb") as handle:
        if file_digest(handle, "sha256").hexdigest() != EXPECTED:
            raise ValueError("Use the documented 2026-11-27 Karnataka snapshot with the matching SHA-256.")
    with osmium.io.Reader(source) as reader:
        timestamp = reader.header().get("osmosis_replication_timestamp")
    west, south, east, north = BOUNDS
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as tmp:
        staging = Path(tmp) / "highways.osm"
        with osmium.BackReferenceWriter(staging, source, remove_tags=False) as writer:
            for item in osmium.FileProcessor(source).with_locations("sparse_mem_array"):
                if item.is_way() and item.tags.get("highway") and any(
                    node.location.valid() and west <= node.lon <= east and south <= node.lat <= north
                    for node in item.nodes
                ):
                    writer.add(item)
        with staging.open("rb") as plain, destination.open("xb") as output:
            with gzip.GzipFile(fileobj=output, mode="wb", compresslevel=6, mtime=0) as archive:
                archive.write(plain.readline())
                archive.write(plain.readline())
                archive.write(f'  <bounds minlat="{south}" minlon="{west}" maxlat="{north}" maxlon="{east}"/>\n'.encode())
                archive.write(f'  <meta osm_base="{timestamp}"/>\n'.encode())
                copyfileobj(plain, archive)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    create_clip(args.snapshot, args.destination)

# Population source cache

`ghs_pop_2025_bengaluru.tif` is a lossless 68 × 62-cell window of the European Commission Joint Research Centre's GHS-POP R2023A V1.0 tile R8_C26, retrieved on 3 December 2026. Its 100 × 100 m World Mollweide grid (ESRI:54009), Float64 counts, and NoData value of −200 are unchanged. The 2025 people-per-cell values are projections. The subset adds provenance tags and includes a two-pixel margin around the study bounds. The included XLSX is the input metadata from the distribution ZIP.

The machine-readable manifest gives the exact download URL, version, tile dimensions, native and subset transforms, and SHA-256 values for the JRC ZIP, its native TIFF, the XLSX, the supplied subset, and its cell values. [Source manifest](source_metadata.json)

Verify the cached raster or download and extract a fresh copy into a separate directory.

```bash
python -m src.population.download_population --offline
python -m src.population.download_population --cache-dir ./ghsl-cache
```

To rebuild without network access, supply the original JRC ZIP with `--archive path/to/tile.zip --offline`. The download command checks the official archive and raster hashes and validates the cached window's grid and cell content.

Source: European Commission JRC, GHS-POP R2023A. Distributed under CC BY 4.0. [Official product](https://human-settlement.emergency.copernicus.eu/ghs_pop2023.php) · [DOI](https://doi.org/10.2905/2FF68A52-5B5B-4A22-8F40-C41DA8332CFE) · [Attribution and licence](https://human-settlement.emergency.copernicus.eu/GHSLhowToCite.php)

import os

import pytest

from src.population.download_population import acquire_population, file_in_directory, sha256_file, source_metadata


@pytest.mark.parametrize("filename", ["../outside.tif", "..", "/outside.tif"])
def test_generated_file_must_be_inside_its_selected_directory(tmp_path, filename):
    with pytest.raises(ValueError, match="direct, non-symlink file"):
        file_in_directory(tmp_path, filename)


def test_existing_population_cache_cannot_redirect_reads_through_a_symlink(tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    unrelated = tmp_path / "outside.tif"
    unrelated.write_bytes(b"outside cache")
    try:
        (cache / source_metadata()["subset"]["filename"]).symlink_to(unrelated)
    except OSError as error:
        if os.name != "nt" or getattr(error, "winerror", None) != 1314:
            raise
        pytest.skip("Creating symlinks requires an additional privilege on this Windows setup.")
    with pytest.raises(ValueError, match="direct, non-symlink file"):
        acquire_population(cache, offline=True)


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="Named pipes are unavailable on this OS.")
def test_hash_refuses_non_regular_files(tmp_path):
    pipe = tmp_path / "not-a-dataset.tif"
    os.mkfifo(pipe)
    with pytest.raises(ValueError, match="regular local file"):
        sha256_file(pipe)

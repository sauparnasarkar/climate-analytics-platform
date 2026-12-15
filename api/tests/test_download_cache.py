"""The Data Explorer's download cache (api/download_cache.py): what is kept, what is not, and what makes an entry stale."""

import io
import zipfile

import pytest

from api import explorer_datasets
from api.download_cache import DownloadCache
from api.routers import explorer


@pytest.fixture(autouse=True)
def _fresh_cache():
    explorer._downloads.clear()
    yield
    explorer._downloads.clear()


@pytest.fixture
def zip_builds(monkeypatch):
    """Counts how often the router really builds a zip."""
    calls = []
    real = explorer.build_zip

    def counting(*args, **kwargs):
        calls.append(args[1:])
        return real(*args, **kwargs)

    monkeypatch.setattr(explorer, "build_zip", counting)
    return calls


# --- the endpoint ---


def test_an_unfiltered_download_is_built_once_and_served_again(client, zip_builds):
    first = client.get("/api/explorer/download")
    second = client.get("/api/explorer/download")
    assert first.status_code == second.status_code == 200
    assert second.content == first.content
    assert second.headers["content-disposition"] == first.headers["content-disposition"]
    assert second.headers["content-type"] == "application/zip"
    assert len(zip_builds) == 1


def test_a_year_range_is_its_own_entry(client, zip_builds):
    client.get("/api/explorer/download")
    ranged = client.get("/api/explorer/download", params={"year_min": 2000})
    client.get("/api/explorer/download", params={"year_min": 2000})
    assert len(zip_builds) == 2
    csv_text = zipfile.ZipFile(io.BytesIO(ranged.content)).read("owid_country.csv").decode()
    assert "1990" not in csv_text


def test_a_download_naming_countries_or_columns_is_never_kept(client, zip_builds):
    for params in ({"countries": ["Kenya"]}, {"columns": ["co2"]}):
        client.get("/api/explorer/download", params=params)
        client.get("/api/explorer/download", params=params)
    assert len(zip_builds) == 4
    assert len(explorer._downloads) == 0


def test_a_filtered_download_does_not_return_a_kept_unfiltered_one(client):
    everything = client.get("/api/explorer/download")
    kenya = client.get("/api/explorer/download", params={"countries": ["Kenya"]})
    assert kenya.content != everything.content
    csv_text = zipfile.ZipFile(io.BytesIO(kenya.content)).read("owid_country.csv").decode()
    assert "Kenya" in csv_text and "China" not in csv_text


def test_a_rebuilt_table_makes_the_kept_download_stale(client, zip_builds):
    client.get("/api/explorer/download")
    explorer_datasets.clear_caches()  # what a restart or a reload of the loaders does: the next table is a new object
    client.get("/api/explorer/download")
    assert len(zip_builds) == 2
    assert len(explorer._downloads) == 1  # the stale entry was replaced, not kept beside the new one


def test_an_over_long_list_is_still_a_422_with_a_kept_download(client):
    client.get("/api/explorer/download")
    too_many = client.get("/api/explorer/download", params={"countries": [f"c{i}" for i in range(300)]})
    assert too_many.status_code == 422


# --- the cache itself ---


class _Table:
    pass


def test_cache_returns_what_was_put_for_the_same_table():
    cache, table = DownloadCache(), _Table()
    cache.put(("d", None, None), table, b"abc", "a.zip")
    assert cache.get(("d", None, None), table) == (b"abc", "a.zip")
    assert cache.get(("d", None, None), _Table()) is None  # another table object: stale
    assert len(cache) == 0 and cache.total_bytes == 0  # and the stale entry is gone


def test_cache_evicts_the_least_recently_used_entry_past_the_entry_limit():
    cache, table = DownloadCache(max_entries=2), _Table()
    cache.put(("d", 1, None), table, b"1", "1")
    cache.put(("d", 2, None), table, b"2", "2")
    cache.get(("d", 1, None), table)  # 1 is now the more recent
    cache.put(("d", 3, None), table, b"3", "3")
    assert cache.get(("d", 2, None), table) is None
    assert cache.get(("d", 1, None), table) is not None and cache.get(("d", 3, None), table) is not None


def test_cache_stays_within_the_byte_limit_and_never_keeps_a_file_larger_than_it():
    cache, table = DownloadCache(max_total_bytes=10), _Table()
    cache.put(("d", 1, None), table, b"x" * 6, "1")
    cache.put(("d", 2, None), table, b"x" * 6, "2")
    assert cache.total_bytes <= 10 and cache.get(("d", 1, None), table) is None
    cache.put(("d", 3, None), table, b"x" * 11, "3")
    assert cache.get(("d", 3, None), table) is None and cache.total_bytes <= 10


def test_putting_a_new_build_of_a_data_set_drops_the_old_builds_of_that_data_set_only():
    cache, old, new, other = DownloadCache(), _Table(), _Table(), _Table()
    cache.put(("a", 1, None), old, b"1", "1")
    cache.put(("b", 1, None), other, b"2", "2")
    cache.put(("a", 2, None), new, b"3", "3")
    assert cache.get(("a", 1, None), old) is None
    assert cache.get(("b", 1, None), other) is not None and cache.get(("a", 2, None), new) is not None

import json

import pandas as pd

from api import climate_loaders as cl
from api.constants import EMISSIONS_START_YEAR


def _provenance(tmp_path, monkeypatch, doc):
    d = tmp_path / "climate"
    d.mkdir()
    (d / "provenance.json").write_text(json.dumps(doc))
    monkeypatch.setattr(cl, "CLIMATE_DIR", str(d))
    cl.clear_caches()


def test_coverage_reports_the_emissions_start_and_the_temperature_start_from_provenance(client, tmp_path, monkeypatch):
    _provenance(tmp_path, monkeypatch, {"temperature_anomaly_annual": {"coverage": [1850, 2025]}})
    try:
        resp = client.get("/api/coverage")
    finally:
        cl.clear_caches()
    assert resp.status_code == 200
    assert resp.json() == {"emissions_start": EMISSIONS_START_YEAR, "temperature_start": 1850}
    assert EMISSIONS_START_YEAR == 1990


def test_coverage_temperature_start_is_null_without_provenance(client, tmp_path, monkeypatch):
    monkeypatch.setattr(cl, "CLIMATE_DIR", str(tmp_path / "nothing-here"))
    cl.clear_caches()
    try:
        resp = client.get("/api/coverage")
    finally:
        cl.clear_caches()
    assert resp.status_code == 200
    assert resp.json() == {"emissions_start": EMISSIONS_START_YEAR, "temperature_start": None}


def test_coverage_ignores_a_provenance_entry_without_a_usable_coverage(client, tmp_path, monkeypatch):
    _provenance(tmp_path, monkeypatch, {"temperature_anomaly_annual": {"coverage": None}})
    try:
        assert client.get("/api/coverage").json()["temperature_start"] is None
    finally:
        cl.clear_caches()


def test_the_emissions_loaders_start_at_the_reported_year(client):
    """The reported start and the data behind the annual per-country series cannot diverge: both loaders filter on the same constant."""
    from api import data_loaders as dl

    for loader in (dl.load_raw, dl.load_raw_sovereign):
        df: pd.DataFrame = loader()
        assert df["year"].min() >= EMISSIONS_START_YEAR

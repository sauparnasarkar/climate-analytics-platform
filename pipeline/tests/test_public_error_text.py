"""Security review 2026-12-14, finding 6, pipeline half: a file the API serves never carries an exception's own message.

Each stage turns a failure into an explicit-null output with a reason, and some stages put a line into the caveats too. Those files are public. The exception's text can name a
folder, a URL or a value, so the published text says only what kind of failure it was (`common.public_cause`) and the detail goes to the run's deviations (an alert the API
serves only the count of) and the log. Every test below raises an exception whose message holds a fake path and checks all of that.
"""

import json
import os

import pandas as pd
import pytest

from pipeline import composition as K
from pipeline import correlation as C
from pipeline import country_share as H
from pipeline import ets_baseline as E
from pipeline import scenario_temperature as T
from pipeline.common import error_detail, public_cause
from pipeline.tests import test_ets_baseline as ets_tests
from pipeline.tests import test_scenario_temperature as scenario_tests
from pipeline.tests.test_correlation import stage

SECRET = "/Users/someone/private-folder/secret.csv"


def leak(kind=OSError):
    def raiser(*args, **kwargs):
        raise kind(f"cannot read {SECRET}")

    return raiser


def published(*paths) -> str:
    return "\n".join(open(p).read() for p in paths)


def detail_in_deviations(rep) -> bool:
    return any(SECRET in d for d in rep.deviations)


# --- the helper ---


def test_public_cause_names_the_kind_and_never_the_message():
    assert "secret" not in public_cause(OSError(f"cannot read {SECRET}"))
    assert public_cause(OSError(2, "No such file", SECRET)) == "a source file could not be read (secret.csv)"  # the file's name, not its folder
    assert public_cause(ValueError(SECRET)) == public_cause(KeyError(SECRET)) == "the data did not pass a check"
    assert SECRET not in public_cause(RuntimeError(SECRET))
    assert SECRET in error_detail(RuntimeError(SECRET))  # the operator's text keeps everything


# --- correlation ---


@pytest.fixture
def staged(tmp_path):
    stage(tmp_path)
    return tmp_path


def run_correlation(tmp_path):
    rep = C.run(str(tmp_path), notices_path=str(tmp_path / "notices.json"))
    files = published(tmp_path / "correlation_headline.json", tmp_path / "correlation_all_gas.json")
    return rep, files, json.loads((tmp_path / "correlation_headline.json").read_text())


def test_a_harmonized_layer_that_cannot_be_loaded(staged, monkeypatch):
    monkeypatch.setattr(C, "load_harmonized", leak())
    rep, files, out = run_correlation(staged)
    assert out["headline"] is None and "harmonized layer unavailable" in out["headline_unavailable_reason"]
    assert SECRET not in files and "private-folder" not in files
    assert detail_in_deviations(rep)


def test_temperature_vintage_metadata_that_cannot_be_read(staged, monkeypatch):
    monkeypatch.setattr(C, "_vintage", leak())
    rep, files, out = run_correlation(staged)
    assert "Berkeley Earth vintage metadata could not be read" in out["temperature_source_vintage"]["caveat"]  # the caveat is still there, in our words
    assert "correlation metadata unavailable" in out["headline_unavailable_reason"]
    assert SECRET not in files
    assert detail_in_deviations(rep)


def test_attribution_metadata_that_cannot_be_read(staged, monkeypatch):
    monkeypatch.setattr(C, "_provenance", leak(ValueError))
    rep, files, out = run_correlation(staged)
    assert "attribution metadata" in out["headline_unavailable_reason"]
    assert SECRET not in files
    assert detail_in_deviations(rep)


@pytest.mark.parametrize("kind, wording", [(ValueError, "pairing refused"), (KeyError, "pairing refused"), (RuntimeError, "unexpected error")])
def test_a_regression_that_fails(staged, monkeypatch, kind, wording):
    monkeypatch.setattr(C, "_variant_block", leak(kind))
    rep, files, out = run_correlation(staged)
    assert wording in out["headline_unavailable_reason"] and wording in json.loads((staged / "correlation_all_gas.json").read_text())["recent_all_gas_unavailable_reason"]
    assert SECRET not in files
    assert detail_in_deviations(rep)


def test_a_bootstrap_block_length_that_the_data_cannot_support_is_reported_in_fixed_words(staged, monkeypatch):
    def refuse(x, y, b, years=None):
        raise ValueError(f"no run of {b} consecutive calendar years in {SECRET}")

    monkeypatch.setattr(C, "_bootstrap_block", refuse)
    rep, files, out = run_correlation(staged)
    assert SECRET not in files and out["headline"] is None
    assert detail_in_deviations(rep)  # the operator still sees why


def test_an_unsupported_non_primary_block_length_keeps_its_cause_in_the_log_only(staged, monkeypatch, caplog):
    real = C._bootstrap_block

    def refuse_the_longest(x, y, b, years=None):
        if b == max(C.BOOTSTRAP_BLOCKS):
            raise ValueError(f"no run of {b} consecutive calendar years in {SECRET}")
        return real(x, y, b, years=years)

    monkeypatch.setattr(C, "_bootstrap_block", refuse_the_longest)
    with caplog.at_level("INFO"):
        rep, files, out = run_correlation(staged)
    assert out["headline"] is not None and out["headline"]["stability"]["block_length_unavailable"]  # the primary held; the longest length is listed as unsupported
    assert SECRET not in files
    assert any(SECRET in r.getMessage() for r in caplog.records)  # the operator can still see why


# --- the other stages ---


def test_ets_baseline_metadata_and_failures(tmp_path, monkeypatch):
    monkeypatch.setattr(E, "_metadata", leak())
    rep, meta, _ = ets_tests.go(tmp_path)
    text = published(tmp_path / "ets_baseline_full_data.json")
    assert meta["unavailable_reason"] and any("could not be read" in c for c in meta["caveats"])
    assert SECRET not in text and detail_in_deviations(rep)


def test_ets_baseline_unexpected_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(E, "_backtest", leak(RuntimeError))
    rep, meta, _ = ets_tests.go(tmp_path)
    assert meta["unavailable_reason"] and SECRET not in published(tmp_path / "ets_baseline_full_data.json") and detail_in_deviations(rep)


def test_scenario_temperature_metadata_and_failures(tmp_path, monkeypatch):
    scenario_tests.write(tmp_path)
    monkeypatch.setattr(T, "_vintage", leak())
    rep = T.run(str(tmp_path), notices_path=str(tmp_path / "notices.json"), scenario_path=str(tmp_path / "scenario_projections.csv"), owid_path=str(tmp_path / "owid-co2-data.csv"))
    out_path = tmp_path / "correlation_scenario_temperature.json"
    out = json.loads(out_path.read_text())
    assert out["scenarios"] is None and "scenario metadata unavailable" in out["unavailable_reason"]
    assert any("could not be read" in c for c in out["caveats"])
    assert SECRET not in out_path.read_text() and detail_in_deviations(rep)


def test_scenario_temperature_unexpected_failure(tmp_path, monkeypatch):
    scenario_tests.write(tmp_path)
    monkeypatch.setattr(T, "_scenario_frame", leak(RuntimeError), raising=False)
    monkeypatch.setattr(T.pd, "read_csv", leak(OSError))
    rep = T.run(str(tmp_path), notices_path=str(tmp_path / "notices.json"), scenario_path=str(tmp_path / "scenario_projections.csv"), owid_path=str(tmp_path / "owid-co2-data.csv"))
    out_path = tmp_path / "correlation_scenario_temperature.json"
    assert json.loads(out_path.read_text())["unavailable_reason"] and SECRET not in out_path.read_text() and detail_in_deviations(rep)


def test_composition_that_cannot_be_built(tmp_path, monkeypatch):
    monkeypatch.setattr(K, "build", leak())
    rep = K.run(str(tmp_path))
    meta_path = tmp_path / "correlation_composition.json"
    meta = json.loads(meta_path.read_text())
    assert meta["unavailable_reason"] and SECRET not in meta_path.read_text() and detail_in_deviations(rep)


def test_country_share_combinations_that_cannot_be_built(tmp_path, monkeypatch):
    monkeypatch.setattr(H, "_owid_combo", leak())
    monkeypatch.setattr(H, "_primap_combos", leak(ValueError))
    rep = H.run(str(tmp_path), owid_path=str(tmp_path / "owid-co2-data.csv"))
    meta_path = tmp_path / "correlation_country_share.json"
    meta = json.loads(meta_path.read_text())
    assert all(not c["available"] and c["unavailable_reason"] for c in meta["combinations"])
    assert SECRET not in meta_path.read_text() and "_detail" not in meta_path.read_text()
    assert detail_in_deviations(rep)

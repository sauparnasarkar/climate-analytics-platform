"""The change summary against the OWID file itself (SPEC.md §5.39). The figures are worked out here from the CSV with no code shared with the endpoint, and the
MCP tool's own output, frozen in change_summary_frozen.json, must equal both. Skipped where the (gitignored) data is absent; the frozen half is
skipped after a data refresh until `freeze_change_summary.py` is run again."""

import csv
import hashlib
import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api import data_loaders
from api.main import app

REAL = os.path.join(data_loaders.DATA_DIR, "owid-co2-data.csv")
FROZEN = json.loads(Path(__file__).with_name("change_summary_frozen.json").read_text())
MIN_MT = 5.0

pytestmark = pytest.mark.skipif(not os.path.exists(REAL), reason="needs the real (gitignored) OWID data")


def _from_csv(countries: set[str], start: int) -> dict:
    mt: dict[tuple[str, int], float] = {}
    with open(REAL, newline="") as f:
        for r in csv.DictReader(f):
            if r["country"] in countries and r["co2"]:
                mt[r["country"], int(r["year"])] = float(r["co2"])
    latest = max(y for _, y in mt)
    pairs = {c: (mt[c, start], mt[c, latest]) for c in countries if (c, start) in mt and (c, latest) in mt}
    change = {c: b - a for c, (a, b) in pairs.items()}
    pct = {c: (b / a - 1) * 100 for c, (a, b) in pairs.items() if a >= MIN_MT}
    return {
        "latest_year": latest, "countries_with_data": len(pairs), "countries_ranked": len(pct),
        "increased_count": sum(v > 0 for v in change.values()), "decreased_count": sum(v < 0 for v in change.values()),
        "unchanged_count": sum(v == 0 for v in change.values()),
        "fell_mt": min(change.items(), key=lambda x: x[1]), "rose_mt": max(change.items(), key=lambda x: x[1]),
        "fell_pct": min(pct.items(), key=lambda x: x[1]), "rose_pct": max(pct.items(), key=lambda x: x[1]),
    }


def _check(got_mt: dict, got_pct: dict, want: dict) -> None:
    for k in ("latest_year", "countries_with_data", "increased_count", "decreased_count", "unchanged_count"):
        assert got_mt[k] == got_pct[k] == want[k], k
    assert got_pct["countries_ranked"] == want["countries_ranked"] and got_pct["min_start_mt"] == MIN_MT and got_mt["min_start_mt"] is None
    for body, field, kind in ((got_mt, "absolute_change", "mt"), (got_pct, "pct_change", "pct")):
        for rows, end in (("top_decreases", "fell"), ("top_increases", "rose")):
            country, value = want[f"{end}_{kind}"]
            assert body[rows][0]["country"] == country and body[rows][0][field] == pytest.approx(value, abs=1e-6), (rows, field)


@pytest.mark.parametrize("scope, start", [("sovereign", 2024), ("expanded", 2024), ("expanded", 2000), ("sovereign", 2000), ("sovereign", 1990)])
def test_the_endpoint_and_the_frozen_tool_output_equal_the_csv(scope, start):
    c = TestClient(app)
    want = _from_csv(set(c.get("/api/countries").json()[scope]), start)
    get = lambda rank: c.get("/api/historical/change-summary", params={"scope": scope, "start_year": start, "rank_by": rank}).json()  # noqa: E731
    _check(get("absolute"), get("percent"), want)
    if hashlib.sha256(Path(REAL).read_bytes()).hexdigest() != FROZEN["data_sha256"]:
        pytest.skip("the endpoint equals the CSV; the frozen output is of another data release: run freeze_change_summary.py")
    frozen = FROZEN["output"][f"{scope}-{start}"]
    _check(frozen["absolute"], frozen["percent"], want)

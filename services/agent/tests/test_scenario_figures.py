"""One country's scenario question gets figures -- SPEC.md §15.24."""

from agent.state import ToolCallRecord
from agent.summaries import SCENARIO_KIND, widget_summary

YEARS = list(range(2026, 2041))
RESULT = {
    "title_suffix": "India", "historical": {"name": "Historical (1990-2025)", "years": [1990, 2025], "values": [584.0, 3200.0]}, "level_1990": 584.0,
    "scenarios": [{"name": "BAU", "years": YEARS, "values": [3300.0 + 100 * i for i in range(15)]}, {"name": "Aggressive", "years": YEARS, "values": [3300.0 - 100 * i for i in range(15)]}],
}


def _summary(result):
    return widget_summary(ToolCallRecord(tool_name="get_scenario_projection", args={}, result=result, progress_label=""))


def test_each_pathway_has_its_figures():
    assert _summary(RESULT) == {
        "kind": SCENARIO_KIND, "covers": "India", "unit": "Mt CO₂", "last_observed_year": 2025, "last_observed": 3200.0,
        "pathways": [
            {"scenario": "BAU", "in_2026": 3300.0, "in_2030": 3700.0, "in_2040": 4700.0, "pct_change_2025_to_2040": 46.9},
            {"scenario": "Aggressive", "in_2026": 3300.0, "in_2030": 2900.0, "in_2040": 1900.0, "pct_change_2025_to_2040": -40.6},
        ],
    }


def test_no_history_leaves_out_the_change_and_no_pathway_means_no_summary():
    got = _summary(RESULT | {"historical": None})
    assert "last_observed" not in got and all("pct_change" not in k for p in got["pathways"] for k in p)
    assert _summary(RESULT | {"scenarios": []}) is None and _summary({}) is None

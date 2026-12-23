"""A forecast is not described in the words meant for scenario temperatures -- SPEC.md §15.22."""

import pytest

from agent.prompts import COMPOSE_RESPONSE_SYSTEM_PROMPT
from agent.state import ToolCallRecord
from agent.summaries import FORECAST_KIND, SCENARIO_KIND, widget_summary

ONE = {"country": "China", "hist_years": [2024], "hist_co2": [12000.0], "forecast_years": [2030, 2040], "forecast_mean": [13000.0, 15000.0]}


@pytest.mark.parametrize("tool, result, kind", [
    ("get_forecast", ONE, FORECAST_KIND),
    ("get_forecast_comparison", {"forecasts": [ONE]}, FORECAST_KIND),
    ("get_forecast_summary", {"rows": [{"country": "China", "forecast_2040": 15000.0}]}, FORECAST_KIND),
    ("get_scenario_cumulative_impact", {"rows": [{"country": "China", "values": {"BAU": 1.0}}]}, SCENARIO_KIND),
    ("compare_scenarios_across_countries", {"scenarios": {"BAU": [{"name": "China", "years": [2040], "values": [1.0]}]}}, SCENARIO_KIND),
])
def test_the_key_figures_say_what_they_are(tool, result, kind):
    assert widget_summary(ToolCallRecord(tool_name=tool, args={}, result=result, progress_label=""))["kind"] == kind


def test_cumulative_totals_have_their_unit():
    r = {"rows": [{"country": "China", "values": {"BAU": 193261.0}}]}
    assert widget_summary(ToolCallRecord(tool_name="get_scenario_cumulative_impact", args={}, result=r, progress_label=""))["unit"] == "Mt CO₂"


def test_an_empty_forecast_still_has_no_summary():
    for tool in ("get_forecast", "get_forecast_comparison"):
        assert widget_summary(ToolCallRecord(tool_name=tool, args={}, result={}, progress_label="")) is None


def test_the_prompt_keeps_the_wording_for_scenario_temperatures_only():
    assert "illustrative implied outcomes, not projections. That wording is for scenario TEMPERATURES only" in COMPOSE_RESPONSE_SYSTEM_PROMPT.replace("\\\n", "")
    assert "Call a forecast a forecast" in COMPOSE_RESPONSE_SYSTEM_PROMPT
    assert 'its scenario pathway, never "illustrative", "implied" or an "outcome"' in COMPOSE_RESPONSE_SYSTEM_PROMPT

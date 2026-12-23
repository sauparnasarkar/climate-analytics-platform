"""SPEC.md §15.4: the model sees a capped copy; the record/widget keeps the full result."""

import copy
import json

from agent.payload_cap import MAX_FULL_SERIES, MODEL_POINT_CAP, cap_for_model, sample_evenly
from agent.prompt_limit import estimate_tokens


def _points(n):
    return [{"year": 1850 + i, "value": float(i)} for i in range(n)]


def test_sample_evenly_keeps_first_and_last_and_the_cap():
    items = list(range(176))
    out = sample_evenly(items)
    assert len(out) <= MODEL_POINT_CAP and out[0] == 0 and out[-1] == 175
    assert out == sorted(set(out))  # ordered, no duplicates


def test_short_series_is_returned_untouched():
    assert sample_evenly(list(range(10))) == list(range(10))


def test_points_tools_are_capped_with_counts_and_the_summary_survives():
    result = {"points": _points(176), "summary": {"first_year": 1850}, "caveats": ["c"], "note": "n"}
    view, capped = cap_for_model("get_temperature_anomaly", result)
    assert capped and view["points_total"] == 176 and view["points_shown"] == len(view["points"]) <= MODEL_POINT_CAP
    assert view["points"][0]["year"] == 1850 and view["points"][-1]["year"] == 2025
    assert view["summary"] == {"first_year": 1850} and view["caveats"] == ["c"] and view["note"] == "n"
    assert "model_view_note" in view


def test_the_input_is_never_mutated():
    result = {"points": _points(176), "summary": {}}
    before = copy.deepcopy(result)
    cap_for_model("get_co2_concentration", result)
    assert result == before and len(result["points"]) == 176


def test_a_short_result_reports_no_change():
    result = {"points": _points(5)}
    view, capped = cap_for_model("get_co2_concentration", result)
    assert not capped and view is result


def test_relationship_drops_the_weight_scan_and_caps_points():
    result = {"points": _points(176), "fit_context": {"stability": {"x": 1}, "land_use_weight_scan": {"weights": list(range(500))}}}
    view, capped = cap_for_model("get_emissions_temperature_relationship", result)
    assert capped and isinstance(view["fit_context"]["land_use_weight_scan"], str)
    assert view["fit_context"]["stability"] == {"x": 1}  # the rest of the context is kept


def test_composition_years_and_share_series_are_capped_per_series():
    comp, c1 = cap_for_model("get_ghg_composition", {"years": [{"year": y} for y in range(1970, 2025)]})
    assert c1 and comp["years_total"] == 55 and comp["years_shown"] <= MODEL_POINT_CAP
    share = {"series": [{"country": "A", "points": _points(175)}, {"country": "B", "points": _points(10)}]}
    view, c2 = cap_for_model("get_country_cumulative_share", share)
    assert c2 and view["series"][0]["points_total"] == 175 and "points_total" not in view["series"][1]
    assert len(view["series"][1]["points"]) == 10


def test_metadata_drops_prose_but_keeps_licence_and_caveats():
    src = {"id": "s", "license": "L", "caveats": ["c"], "coverage": [1, 2], "methodology": "long prose", "source_urls": ["u"]}
    view, capped = cap_for_model("get_correlation_metadata", {"sources": [src]})
    kept = view["sources"][0]
    assert capped and "methodology" not in kept and "source_urls" not in kept
    assert kept["license"] == "L" and kept["caveats"] == ["c"] and kept["coverage"] == [1, 2]


def _emissions(n, first=1990, last=2025, gas="co2"):
    years = list(range(first, last + 1))
    return {"gas": gas, "series": [{"name": f"C{i}", "years": years, "values": [100.123 + i + j for j in range(len(years))], "per_capita": [1.234] * len(years),
                                    "yoy_pct_change": [None, *[2.345] * (len(years) - 1)], "per_gdp": [0.1234] * len(years)} for i in range(n)]}


def test_a_few_countries_keep_every_year():
    r = _emissions(MAX_FULL_SERIES)
    assert cap_for_model("get_historical_emissions", r) == (r, False)


def test_many_countries_become_one_row_each():
    r = _emissions(39)
    before = copy.deepcopy(r)
    view, capped = cap_for_model("get_historical_emissions", r, "largest increase between 2005 and the latest year?")
    assert capped and r == before
    table = view["series"]
    assert table["columns"] == ["country", "1990", "2000", "2005", "2010", "2020", "latest_year", "latest_value", "change_from_year", "change_pct_to_latest", "peak_year", "peak_value", "per_capita_latest_year", "per_capita_latest", "per_gdp_latest_year", "per_gdp_latest", "yoy_pct_latest_year", "yoy_pct_latest", "per_capita_2005", "per_gdp_2005"]
    assert len(table["rows"]) == 39 and table["rows"][0] == ["C0", 100.1, 110.1, 115.1, 120.1, 130.1, 2025, 135.1, 2005, 17.4, 2025, 135.1, 2025, 1.234, 2025, 0.123, 2025, 2.345, 1.234, 0.123]
    assert view["gas"] == "co2" and "at most 5 countries" in view["model_view_note"]
    assert estimate_tokens(json.dumps(view)) < 5500 and estimate_tokens(json.dumps(r, indent=2)) > 40000


def test_a_later_question_gets_the_year_it_names():
    assert "2013" in cap_for_model("get_historical_emissions", _emissions(10), "and in 2013?")[0]["series"]["columns"]
    assert "1850" not in cap_for_model("get_historical_emissions", _emissions(10), "since 1850")[0]["series"]["columns"]


def test_a_country_with_gaps_gets_blanks():
    r = _emissions(6)
    r["series"][0] |= {"values": [None] * 36, "per_capita": None}
    r["series"][1]["values"][-1] = None
    rows = cap_for_model("get_historical_emissions", r)[0]["series"]["rows"]
    assert rows[0][1:] == [None] * 12 + [2025, 0.123, 2025, 2.345]
    assert rows[1][5:9] == [2024, 135.1, 1990, 33.6]  # its own latest year, not a blank


def test_a_country_without_the_start_year_is_measured_from_its_own_first_year():
    r = _emissions(6)
    r["series"][0]["values"][:20] = [None] * 20  # nothing before 2010
    view = cap_for_model("get_historical_emissions", r, "largest increase since 2005?")[0]["series"]
    i = view["columns"].index("change_from_year")
    assert view["rows"][0][i : i + 2] == [2010, 12.5] and view["rows"][1][i] == 2005


def test_rates_keep_their_latest_available_year():
    r = _emissions(6)
    r["series"][0]["per_gdp"][-1] = None
    r["series"][0]["yoy_pct_change"][-1] = None
    row = cap_for_model("get_historical_emissions", r)[0]["series"]["rows"][0]
    columns = cap_for_model("get_historical_emissions", r)[0]["series"]["columns"]
    assert (row[columns.index("per_gdp_latest_year")], row[columns.index("yoy_pct_latest_year")]) == (2024, 2024)


def test_unlisted_tools_and_error_results_pass_through():
    big = {"series": [{"values": list(range(500))}]}
    assert cap_for_model("get_forecast_comparison", big) == (big, False)
    err = {"error": "boom", "points": _points(100)}
    assert cap_for_model("get_temperature_anomaly", err) == (err, False)
    assert cap_for_model("get_temperature_anomaly", "text") == ("text", False)

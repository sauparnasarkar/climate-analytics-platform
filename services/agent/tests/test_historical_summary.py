"""`get_historical_emissions` figures for the answer step (SPEC.md §15.17)."""

import pytest

from agent.summaries import MAX_SUMMARY_SERIES, _historical_summary


def _series(name, values, years=(1990, 2000, 2005, 2025), **extra):
    return {"name": name, "years": list(years), "values": list(values), **extra}


def _one(query="", gas="co2", **kw):
    return _historical_summary({"gas": gas, "series": [_series("X", **kw)]}, query)


def test_peak_and_the_change_from_it():
    row = _one(values=[5000, 6000, 6125.21, 4900.17])["series"][0]
    assert (row["peak_year"], row["peak_value"], row["change_from_peak_abs"], row["change_from_peak_pct"]) == (2005, 6125.2, -1225.0, -20.0)


def test_a_series_at_its_peak_has_no_gap():
    row = _one(values=[1, 2, 3, None])["series"][0]
    assert (row["peak_year"], row["change_from_peak_abs"], row["change_from_peak_pct"]) == (2005, 0, 0)


def test_per_capita_is_the_latest_available_and_names_its_year():
    s = _one(
        values=[1, 2, 3, 4],
        per_capita=[1, 2, 8.753, None],
        per_gdp=[0.1, 0.2, 0.3456, None],
        yoy_pct_change=[None, 1, 1, -0.08],
    )
    row = s["series"][0]
    assert (row["last_year"], row["last_per_capita_year"], row["last_per_capita"], row["last_yoy_pct"]) == (2025, 2005, 8.75, -0.1)
    assert (row["last_per_gdp_year"], row["last_per_gdp"]) == (2005, 0.346)
    assert s["per_capita_unit"] == "t CO₂ per person"


def test_missing_rates_are_left_out():
    s = _one(gas="methane", values=[1, 2, 3, 4], per_capita=[1, 1, 1, 1], yoy_pct_change=[None] * 4)
    assert "last_yoy_pct" not in s["series"][0] and s["per_capita_unit"] == "t CO₂e per person"
    bare = _one(values=[1, 2, 3, 4])
    assert "per_capita_unit" not in bare and "last_per_capita" not in bare["series"][0]


def test_an_older_years_change_is_not_given_as_the_latest():
    assert "last_yoy_pct" not in _one(values=[1, 2, 3, 4], yoy_pct_change=[None, 1, 2, None])["series"][0]


@pytest.mark.parametrize(
    "query, year",
    [("since 2000", 2000), ("between 2000 and 2025", 2000), ("between 2000 and the latest year", 2000), ("from 2005", 2005), ("2000 to 2025", 2000), ("2000–2025", 2000), ("from 2000 to today", 2000),
     ("in 2005", 1990), ("since 1995", 1990), ("what is it?", 1990), ("in 2005 to what extent", 1990)],
)
def test_the_year_a_change_is_measured_from(query, year):
    assert _one(query, values=[1, 2, 3, 4])["series"][0]["change_from_year"] == year


def _many(n=39):
    # the last name has the largest rise since 2000, the first the largest fall, C20 the largest latest value
    rows = [_series(f"C{i:02}", [100, 100, 100, 100 + i]) for i in range(1, n - 1)]
    rows[19] = _series("C20", [9000, 9000, 9000, 9001])
    rows += [_series("Aland", [100, 100, 100, 10]), _series("Vietnam", [20, 50, 80, 400])]
    for row in rows:
        row["yoy_pct_change"] = [None, 1.0, 1.0, {"C03": 8.0, "C07": -20.0}.get(row["name"], 0.5)]
    return {"gas": "co2", "series": [rows[-2], *rows[:-2], rows[-1]]}


@pytest.mark.parametrize(
    "query, first, how",
    [
        ("Which country had the largest increase between 2000 and 2025?", "Vietnam", "percentage change since 2000, largest first"),
        ("Which country's emissions fell the most?", "Aland", "percentage change since 1990, largest falls first"),
        ("Which countries changed the most since 2000?", "Vietnam", "percentage change since 2000, largest rises or falls first"),
        ("Did more countries rise or fall since 2000?", "Vietnam", "percentage change since 2000, largest rises or falls first"),
        ("Which country's emissions rose the most last year?", "C03", "percentage change in 2025 on the year before, largest first"),
        ("Since emissions fell everywhere last year, which country fell most?", "C07", "percentage change in 2025 on the year before, largest falls first"),
        ("Which had the biggest change in 2025?", "C07", "percentage change in 2025 on the year before, largest rises or falls first"),
        ("Which had the biggest year-on-year move?", "C07", "percentage change in 2025 on the year before, largest rises or falls first"),
        ("Which rose most since 2000, up to last year?", "Vietnam", "percentage change since 2000, largest first"),
        ("Which country's emissions fell the most in 2005?", "Aland", "percentage change since 1990, largest falls first"),
        ("Which country emitted the most last year?", "C20", "latest value, largest first"),
        ("Which country emits the most?", "C20", "latest value, largest first"),
    ],
)
def test_over_the_cap_the_question_decides_which_series_are_kept(query, first, how):
    s = _historical_summary(_many(), query)
    assert len(s["series"]) == MAX_SUMMARY_SERIES and s["series"][0]["name"] == first
    assert s["series_note"] == f"12 of 39 countries, chosen by {how}."


def test_under_the_cap_order_is_kept_and_there_is_no_note():
    s = _historical_summary({"gas": "co2", "series": _many()["series"][:5]}, "largest increase")
    assert [r["name"] for r in s["series"]] == ["Aland", "C01", "C02", "C03", "C04"] and "series_note" not in s


@pytest.mark.parametrize("query", ["highest carbon intensity", "largest per-capita emissions"])
def test_rate_questions_keep_the_right_metric(query):
    body = _many()
    for i, row in enumerate(body["series"]):
        row["per_capita"] = [1, 1, 1, i]
        row["per_gdp"] = [1, 1, 1, len(body["series"]) - i]
    summary = _historical_summary(body, query)
    expected = "Aland" if "intensity" in query else "Vietnam"
    assert summary["series"][0]["name"] == expected


@pytest.mark.parametrize(
    "query, field, year",
    [
        ("Which country had the highest carbon intensity in 2005?", "per_gdp_2005", 2005),
        ("Which country had the largest per-capita emissions in 2000?", "per_capita_2000", 2000),
    ],
)
def test_historical_rate_questions_use_the_named_year(query, field, year):
    body = _many()
    for i, row in enumerate(body["series"]):
        values = [1] * 4
        values[row["years"].index(year)] = len(body["series"]) - i
        row["per_gdp" if field.startswith("per_gdp") else "per_capita"] = values
    summary = _historical_summary(body, query)
    assert summary["series"][0]["name"] == "Aland"
    assert summary["series"][0][field] == len(body["series"])
    assert "in " in summary["series_note"]


A1 = ("Among the major emitters in the expanded country set, which country had the largest percentage increase in CO2 emissions between 2000 and the latest year, "
      "and how does its latest per-capita figure compare with the United States'?")


@pytest.mark.parametrize(
    "query, first, how",
    [
        (A1, "Vietnam", "percentage change since 2000, largest first"),
        ("Which country's emissions fell the most, and what is its carbon intensity?", "Aland", "percentage change since 1990, largest falls first"),
        ("Which country has the lowest per-capita emissions?", "C05", "latest per-capita emissions, smallest first"),
        ("Which emits the most per person?", "C09", "latest per-capita emissions, largest first"),
        ("Which country has the lowest carbon intensity in 2005?", "C07", "carbon intensity in 2005, smallest first"),
    ],
)
def test_a_change_question_that_mentions_a_rate_is_still_about_change(query, first, how):
    body = _many()
    for row in body["series"]:
        row["per_capita"] = [1, 1, 1, {"C05": 0.1, "C09": 50}.get(row["name"], 5)]
        row["per_gdp"] = [1, 1, 0.01 if row["name"] == "C07" else 1, 1]
    body["series"][3]["per_capita"] = body["series"][3]["per_gdp"] = [None] * 4  # no figure: never first
    s = _historical_summary(body, query)
    assert s["series"][0]["name"] == first and s["series_note"] == f"12 of 39 countries, chosen by {how}."


def test_a_neutral_change_question_keeps_the_largest_fall():
    data = {"gas": "co2", "series": [_series("Faller", [100, 100, 100, 10]), *[_series(f"C{i:02}", [100, 100, 100, 100 + i]) for i in range(20)]]}
    assert _historical_summary(data, "Which countries changed the most?")["series"][0]["name"] == "Faller"


def test_several_countries_are_labelled_as_the_ones_looked_up():
    assert "not all the data has" in _historical_summary({"gas": "co2", "series": _many()["series"][:5]})["countries_note"]
    assert "countries_note" not in _one(values=[1, 2, 3, 4])


def test_no_year_on_year_ranking_is_claimed_for_a_gas_without_the_figures():
    data = _many() | {"gas": "methane"}
    for s in data["series"]:
        s.pop("yoy_pct_change", None)
    s = _historical_summary(data, "Which country's methane fell the most last year?")
    assert s["series_note"] == "12 of 39 countries, chosen by percentage change since 1990, largest falls first."


def test_year_on_year_ranks_only_figures_for_the_same_year():
    data = _many()
    stale = next(s for s in data["series"] if s["name"] == "C10")
    stale["values"][-1], stale["yoy_pct_change"] = None, [None, 1.0, 90.0, None]  # its latest figure is 2005's
    s = _historical_summary(data, "Which country's emissions rose the most last year?")
    assert s["series"][0]["name"] == "C03" and "C10" not in [r["name"] for r in s["series"]]
    assert s["series_note"] == "12 of 39 countries, chosen by percentage change in 2025 on the year before, largest first; ranked last, with no such figure for 2025: 1."

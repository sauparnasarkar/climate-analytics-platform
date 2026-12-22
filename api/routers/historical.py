import math
from typing import Literal

import pandas as pd
from fastapi import APIRouter, HTTPException, Query

from ..constants import CUMULATIVE_YEAR_START, DEFAULT_MIN_START_MT, FEATURED_COUNTRIES, GAS_COLUMNS, MAX_SELECTED_COUNTRIES, PCT_CHANGE_BASELINE_YEAR
from ..cumulative_period import base_cumulative, check_from_year, rebase, share_of_period
from ..params import distinct
from ..data_loaders import DataNotFoundError, load_cumulative, load_expanded_countries, load_raw, load_raw_sovereign
from ..schemas import (
    ChangeSummaryRow,
    CumulativeSeries,
    DecadeGasShare,
    EmissionsChangeSummaryResponse,
    HistoricalCumulativeResponse,
    HistoricalDecadeCompositionResponse,
    HistoricalTimeseriesResponse,
    TimeseriesSeries,
)

router = APIRouter()

GasName = Literal["co2", "methane", "nitrous_oxide"]
Scope = Literal["featured", "expanded", "sovereign"]


def _scoped_pool(scope: Scope) -> pd.DataFrame:
    if scope == "sovereign":
        return load_raw_sovereign()
    df = load_raw()
    return df[df["country"].isin(FEATURED_COUNTRIES)] if scope == "featured" else df


def _optional_floats(s: pd.Series) -> list[float | None]:
    """NaN-safe Series -> list[float | None] conversion (mirrors data_loaders.py's
    load_world_map_series pd.isna() idiom) -- a raw NaN isn't valid JSON, and
    dropna(subset=[gas]) below only guarantees the *primary* gas column is non-null per
    row, not per_capita/growth/per_gdp, which can be independently missing."""
    return [None if pd.isna(v) else float(v) for v in s]


@router.get("/historical/timeseries", response_model=HistoricalTimeseriesResponse)
def get_timeseries(
    countries: list[str] | None = Query(default=None),
    gas: GasName = "co2",
    scope: Scope = "expanded",
):
    try:
        df_raw = _scoped_pool(scope)
    except DataNotFoundError as e:
        raise HTTPException(status_code=503, detail=e.message)

    # No expanded-country validation here (unlike country_profile.py) -- this endpoint
    # already accepts an arbitrary explicit `countries` list and silently omits any that
    # don't match, a pre-existing lenient convention this Release doesn't change.
    selected = distinct(countries) or FEATURED_COUNTRIES
    df_plot = df_raw[df_raw["country"].isin(selected)].dropna(subset=[gas])

    per_capita_col = f"{gas}_per_capita"  # gas is Literal-validated (422 before reaching here);
    # the three GasName values match OWID's three per-capita column names exactly.

    series = []
    for country in selected:
        d = df_plot[df_plot["country"] == country].sort_values("year")
        if d.empty:
            continue
        n = len(d)
        series.append(
            TimeseriesSeries(
                name=country,
                years=d["year"].tolist(),
                values=d[gas].tolist(),
                per_capita=_optional_floats(d[per_capita_col]),
                yoy_pct_change=_optional_floats(d["co2_growth_prct"]) if gas == "co2" else [None] * n,
                per_gdp=_optional_floats(d["co2_per_gdp"]) if gas == "co2" else [None] * n,
            )
        )

    return HistoricalTimeseriesResponse(gas=gas, gas_label=GAS_COLUMNS[gas], series=series)


@router.get("/historical/cumulative", response_model=HistoricalCumulativeResponse)
def get_cumulative(
    countries: list[str] | None = Query(default=None, max_length=MAX_SELECTED_COUNTRIES),
    scope: Scope = "expanded",
    from_year: int | None = Query(default=None, description="Count from this year (1970 to the latest): emissions from then, not the total since records began."),
):
    """Cumulative CO2 (Mt) and the two world shares (%) per country from 1970 (SPEC.md §5.28). Every series is aligned
    to the response's `years` (the World aggregate's years), None where OWID has no value, so the frontend can stack
    them without re-aligning. Unlike /historical/timeseries, a country outside `scope` is a 404, not silently dropped.
    With `from_year` the totals are emissions from that year: the years start there, each running total has the total at the year before
    subtracted (the World's too), and the cumulative share is a share of the World's emissions in that period."""
    try:
        full = load_cumulative()  # from 1969: the extra year is the base of from_year=1970
        expanded = load_expanded_countries()
    except DataNotFoundError as e:
        raise HTTPException(status_code=503, detail=e.message)
    df = full[full["year"] >= CUMULATIVE_YEAR_START]

    selected = list(dict.fromkeys(countries)) if countries else FEATURED_COUNTRIES
    if scope == "sovereign":
        allowed = set(df.loc[df["iso_code"].notna(), "country"])
    else:
        allowed = set(expanded if scope == "expanded" else FEATURED_COUNTRIES) & set(df["country"])
    unknown = [c for c in selected if c not in allowed]
    if unknown:
        raise HTTPException(status_code=404, detail=f"Unknown country: {', '.join(unknown)}")

    world = df[df["country"] == "World"].drop_duplicates("year").set_index("year").sort_index()
    latest_year = int(world.index.max()) if len(world) else None
    if from_year is not None:
        check_from_year(from_year, latest_year or from_year)
        world = world[world.index >= from_year]
    years = world.index.tolist()
    world_cum = world["cumulative_co2"] if from_year is None else rebase(world["cumulative_co2"], base_cumulative(full, "World", from_year))
    series = []
    for country in selected:
        d = df[df["country"] == country].drop_duplicates("year").set_index("year").reindex(years)
        if from_year is None:
            cum, share_cum = d["cumulative_co2"], d["share_global_cumulative_co2"]
        else:
            cum = rebase(d["cumulative_co2"], base_cumulative(full, country, from_year))
            share_cum = share_of_period(cum, world_cum)
        series.append(
            CumulativeSeries(
                name=country,
                cumulative_co2=_optional_floats(cum),
                share_of_world_cumulative=_optional_floats(share_cum),
                share_of_world_annual=_optional_floats(d["share_global_co2"]),
            )
        )
    return HistoricalCumulativeResponse(
        years=[int(y) for y in years], series=series, world_cumulative_co2=_optional_floats(world_cum), from_year=from_year, latest_year=latest_year
    )


@router.get("/historical/decade-composition", response_model=HistoricalDecadeCompositionResponse)
def get_decade_composition(
    countries: list[str] | None = Query(default=None),
    scope: Scope = "expanded",
):
    try:
        df_raw = _scoped_pool(scope)
    except DataNotFoundError as e:
        raise HTTPException(status_code=503, detail=e.message)

    # No `countries` filter provided preserves this endpoint's original unfiltered-across-
    # all-countries behavior; callers that want a subset (e.g. the Historical Trends page's
    # own country picker) now get one, matching get_timeseries()'s pattern above.
    countries = distinct(countries)
    df_filtered = df_raw[df_raw["country"].isin(countries)] if countries else df_raw

    gas_cols_list = list(GAS_COLUMNS.keys())
    dg = df_filtered.assign(decade=(df_filtered["year"] // 10) * 10)
    agg = dg.groupby("decade")[gas_cols_list].sum()
    agg_pct = agg.div(agg.sum(axis=1), axis=0) * 100

    series = [
        DecadeGasShare(gas=gas, gas_label=GAS_COLUMNS[gas], share=agg_pct[gas].tolist())
        for gas in gas_cols_list
    ]

    return HistoricalDecadeCompositionResponse(decades=agg_pct.index.tolist(), series=series)


@router.get("/historical/change-summary", response_model=EmissionsChangeSummaryResponse)
def get_change_summary(
    scope: Scope = "sovereign",
    top_n: int = Query(default=10, ge=1, le=25),
    start_year: int = Query(default=PCT_CHANGE_BASELINE_YEAR, description="Compare the latest year with this one (1990 to the year before the latest)."),
    rank_by: Literal["absolute", "percent"] = "absolute",
):
    """How many countries increased vs. decreased CO2 emissions between `start_year`
    and the latest year, plus the biggest movers in each direction, by Mt or by percentage
    (SPEC.md §5.39; the percentage ranking has a minimum size, the counts never do). Unlike overview.py's
    `top_movers` (capped at MAX_SELECTED_COUNTRIES=10 via its `countries` param), this ranks
    across the full `scope` pool and reduces server-side to counts + a bounded top-N per
    direction -- response size never scales with scope size. Defaults to `sovereign`
    (diverges from every sibling endpoint's `expanded` default) since "how many countries"
    means the real global count, not a curated subset.
    """
    try:
        df = _scoped_pool(scope)
    except DataNotFoundError as e:
        raise HTTPException(status_code=503, detail=e.message)

    latest_year = int(df["year"].max())
    if not PCT_CHANGE_BASELINE_YEAR <= start_year < latest_year:
        raise HTTPException(
            status_code=422,
            detail=f"start_year must be from {PCT_CHANGE_BASELINE_YEAR} to {latest_year - 1}. The latest year with data is {latest_year}; "
            f"for the change in that year alone, use start_year={latest_year - 1}.",
        )
    pool_size = int(df["country"].nunique())

    baseline = df[df["year"] == start_year].set_index("country")["co2"]
    latest = df[df["year"] == latest_year].set_index("country")["co2"]
    absolute_change = latest - baseline
    pct_change = absolute_change / baseline * 100

    changes = pd.DataFrame({
        "co2_start": baseline,
        "co2_latest": latest,
        "absolute_change": absolute_change,
        "pct_change": pct_change,
    }).dropna(subset=["co2_start", "co2_latest", "absolute_change"])
    # A zero baseline (co2_start == 0) makes pct_change +/-inf, which dropna() does NOT catch
    # (it only drops NaN) and which json.dumps can't serialize. No sovereign country has
    # co2==0 at 1990 in today's real data, but 52 rows elsewhere in the same dataset do have
    # co2==0 (e.g. Antarctica -- see WorldMapPoint's own docstring), and this repo runs a
    # weekly automated data refresh, so a future refresh could introduce one. absolute_change
    # stays finite and meaningful even from a zero baseline (0 -> 50 Mt is a real increase),
    # so null out just pct_change for that row rather than dropping the country from the
    # count/ranking entirely -- MoverRow.pct_change is already Optional for exactly this gap.
    changes = changes.assign(pct_change=changes["pct_change"].apply(lambda v: v if math.isfinite(v) else None))

    increased = changes[changes["absolute_change"] > 0]
    decreased = changes[changes["absolute_change"] < 0]
    unchanged = changes[changes["absolute_change"] == 0]

    by_percent = rank_by == "percent"

    def _ranked(d: pd.DataFrame) -> pd.DataFrame:
        return d[d["co2_start"] >= DEFAULT_MIN_START_MT] if by_percent else d

    def _rows(d: pd.DataFrame, ascending: bool) -> list[ChangeSummaryRow]:
        top = _ranked(d).sort_values("pct_change" if by_percent else "absolute_change", ascending=ascending).head(top_n)
        return [
            ChangeSummaryRow(country=country, co2_1990=row["co2_start"] if start_year == PCT_CHANGE_BASELINE_YEAR else None, **row)
            for country, row in top.iterrows()
        ]

    return EmissionsChangeSummaryResponse(
        scope=scope,
        baseline_year=start_year,
        latest_year=latest_year,
        country_pool_size=pool_size,
        countries_with_data=len(changes),
        increased_count=len(increased),
        decreased_count=len(decreased),
        unchanged_count=len(unchanged),
        rank_by=rank_by,
        min_start_mt=DEFAULT_MIN_START_MT if by_percent else None,
        countries_ranked=len(_ranked(changes)),
        top_increases=_rows(increased, ascending=False),
        top_decreases=_rows(decreased, ascending=True),
    )

"""Pydantic response models — one per endpoint shape."""

from typing import Literal, Optional

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str


class CountryValue(BaseModel):
    country: str
    value: Optional[float]


class WorldMapPoint(BaseModel):
    country: str
    # A couple of real OWID entries have no ISO-3 code (Kosovo, bare "Ryukyu Islands") --
    # Plotly's choropleth simply omits a location it can't place, no crash.
    iso_code: Optional[str]
    value: Optional[float]


class MoverRow(BaseModel):
    country: str
    co2_1990: Optional[float]
    co2_latest: Optional[float]
    absolute_change: Optional[float]
    pct_change: Optional[float]


class ChangeSummaryRow(MoverRow):
    # `co2_1990` (from MoverRow) is filled only when the start year is 1990; `co2_start` always is.
    co2_start: Optional[float]


class EmissionsChangeSummaryResponse(BaseModel):
    # A summary, not one row per country -- response size must stay bounded regardless of
    # `scope` size (sovereign is ~209 countries). `top_increases`/`top_decreases` reuse
    # MoverRow, which is already the right small per-row shape; the top-level fields are the
    # actual answer to "how many countries increased/decreased", which no existing endpoint
    # computes at anything past the 10-country-capped Selected tier (see overview.py).
    scope: str
    baseline_year: int
    latest_year: int
    country_pool_size: int
    countries_with_data: int
    increased_count: int
    decreased_count: int
    unchanged_count: int
    rank_by: Literal["absolute", "percent"]
    min_start_mt: Optional[float]  # the percentage ranking's minimum, in the start year; None for the ranking in Mt, which has none
    countries_ranked: int  # the counts above always cover every country with data
    top_increases: list[ChangeSummaryRow]
    top_decreases: list[ChangeSummaryRow]


class OverviewTierMetrics(BaseModel):
    label: Literal["All Countries", "Expanded", "Selected"]
    countries_count: int
    latest_year: int
    latest_co2_total: float
    co2_1990_total: float
    pct_change_since_1990: float


class OverviewResponse(BaseModel):
    all_countries: OverviewTierMetrics
    expanded_countries: OverviewTierMetrics
    selected: OverviewTierMetrics
    selected_country_list: list[str]
    latest_year_bar: list[CountryValue]
    top_movers: list[MoverRow]
    # Fixed top TOP_N_HEADLINE sovereign countries by latest-year CO2 -- always the same set
    # regardless of `countries`/Selected (SPEC.md §5.18.5), backing the Overview page's
    # always-on headline sentence. Sorted by co2_latest descending (biggest emitters first,
    # matching how the set itself was selected) -- deliberately NOT by pct_change like
    # top_movers; the frontend's buildHeadlineSentence derives every fact itself regardless of
    # input order, so this ordering is a response-shape clarity choice, not something frontend
    # correctness depends on.
    headline_movers: list[MoverRow]
    fastest_growth: MoverRow
    largest_reduction: MoverRow
    # Always every sovereign country's own latest year -- unfiltered, independent of
    # `countries`/Selected, matching the All Countries tier's own "never gets its own chart"
    # framing (the tier table already shows an aggregate; the map shows the full breakdown).
    world_map: list[WorldMapPoint]


class WorldMapTimeSeries(BaseModel):
    """SPEC.md §5.17.1 -- the animated choropleth's full 1990-2025 payload. Columnar (values
    indexed [yearIdx][countryIdx]), not a per-year list of WorldMapPoint objects: measured at
    8.3x smaller (50KB vs 414KB) for the full country x year grid, and it's the shape Plotly
    wants per animation frame, so the frontend does no reshaping. Selection-invariant --
    deliberately not part of OverviewResponse, which re-fetches on every country-selection
    change; this is fetched once and cached (see load_world_map_series)."""

    iso_codes: list[str]
    countries: list[str]  # parallel to iso_codes, for hover labels
    years: list[int]
    values: list[list[Optional[float]]]  # values[yearIdx][countryIdx], Mt CO2
    # Global min/max across ALL years, not just one -- load-bearing for Chart's colorRange
    # prop, which must stay fixed across every animation frame or the color scale re-normalizes
    # per frame and hides real magnitude growth (SPEC.md §5.17.2). The minimum excludes exact
    # zero (see load_world_map_series): a handful of real entries (Antarctica) report literal
    # 0.0 co2, which log10 can't represent -- the floor here is the smallest genuinely positive
    # value, safe to pass straight through to a zLog-scaled colorRange without a null zmin.
    value_range: tuple[float, float]


class TimeseriesSeries(BaseModel):
    name: str
    years: list[int]
    values: list[Optional[float]]
    per_capita: list[Optional[float]]
    yoy_pct_change: list[Optional[float]]
    per_gdp: list[Optional[float]]


class HistoricalTimeseriesResponse(BaseModel):
    gas: str
    gas_label: str
    series: list[TimeseriesSeries]


class DecadeGasShare(BaseModel):
    gas: str
    gas_label: str
    share: list[float]


class HistoricalDecadeCompositionResponse(BaseModel):
    decades: list[int]
    series: list[DecadeGasShare]


class CountryProfileTableRow(BaseModel):
    year: int
    co2: Optional[float]
    co2_per_capita: Optional[float]
    co2_yoy_pct_change: Optional[float]
    ghg_intensity: Optional[float]


class CumulativeSeries(BaseModel):
    """One country's cumulative-CO2 series on the response's shared `years` axis (None where OWID has no value).
    Units: cumulative_co2 in Mt; the two shares in percent."""
    name: str
    cumulative_co2: list[Optional[float]]
    share_of_world_cumulative: list[Optional[float]]
    share_of_world_annual: list[Optional[float]]


class HistoricalCumulativeResponse(BaseModel):
    """With `from_year` (counting from a year): `cumulative_co2` is the emissions from that year (each country's running total minus its total the year before; the
    World's likewise in `world_cumulative_co2`) and `share_of_world_cumulative` is a share of the World's emissions in that period. Otherwise the totals count
    from each country's first record. `latest_year` is the last year with data."""
    years: list[int]
    series: list[CumulativeSeries]
    world_cumulative_co2: list[Optional[float]]
    from_year: Optional[int] = None
    latest_year: Optional[int] = None


class CountryCumulativeLatest(BaseModel):
    year: int
    cumulative_co2: float
    share_of_world_cumulative: Optional[float]
    rank: int
    rank_of: int


class CountryCumulativeResponse(BaseModel):
    """With `from_year` the series and `latest` are emissions FROM that year (see HistoricalCumulativeResponse): `latest.cumulative_co2` is the period's emissions,
    its share a share of the World's emissions in the period, and `rank` is among countries by emissions in the period."""
    country: str
    years: list[int]
    cumulative_co2: list[Optional[float]]
    share_of_world_cumulative: list[Optional[float]]
    share_of_world_annual: list[Optional[float]]
    latest: Optional[CountryCumulativeLatest]
    from_year: Optional[int] = None


class CountryProfileResponse(BaseModel):
    country: str
    years: list[int]
    co2: list[Optional[float]]
    co2_per_capita: list[Optional[float]]
    yoy_years: list[int]
    yoy_values: list[float]
    table: list[CountryProfileTableRow]


class ForecastCountryResponse(BaseModel):
    country: str
    hist_years: list[int]
    hist_co2: list[Optional[float]]
    holdout_years: list[int]
    holdout_co2: list[Optional[float]]
    forecast_years: list[int]
    forecast_mean: list[float]
    ci_upper: list[float]
    ci_lower: list[float]


class ForecastSummaryRow(BaseModel):
    country: str
    forecast_2030: Optional[float]
    forecast_2035: Optional[float]
    forecast_2040: Optional[float]
    actual_2020: Optional[float]
    pct_change_2020_2040: Optional[float]


class ForecastSummaryResponse(BaseModel):
    rows: list[ForecastSummaryRow]
    # The scope the rows really cover. "expanded" only when scope=expanded was requested AND the selected-countries file gives a list that is a strict
    # superset of the featured ten: without that file the route still accepts scope=expanded but serves the featured ten (load_expanded_countries()'s fallback).
    effective_scope: Literal["featured", "expanded"]


class ModelComparisonResponse(BaseModel):
    columns: list[str]
    rows: list[dict]


class EtsParameterRow(BaseModel):
    country: str
    alpha: float
    beta_star: float
    phi: float


class EtsParametersResponse(BaseModel):
    rows: list[EtsParameterRow]


class FeatureImportanceRow(BaseModel):
    feature: str
    importance: float


class FeatureImportanceResponse(BaseModel):
    rows: list[FeatureImportanceRow]


class ScenarioSeries(BaseModel):
    name: str
    years: list[int]
    values: list[float]


class ScenarioTimeseriesResponse(BaseModel):
    title_suffix: str
    historical: Optional[ScenarioSeries]
    scenarios: list[ScenarioSeries]
    level_1990: Optional[float]


class ScenarioCumulativeRow(BaseModel):
    country: str
    values: dict[str, Optional[float]]
    # Per-scenario single-year 2040 value and the country's current/latest actual level --
    # `values` above is only ever a 2025-2040 sum, with no year-level or baseline figure the
    # frontend can compare a scenario's future trajectory against.
    year_2040: dict[str, Optional[float]]
    current_level: Optional[float]


class ScenarioCumulativeResponse(BaseModel):
    # The window the `values` sums cover: the first and last year in scenario_projections.csv, so a caller labels it from the data.
    first_year: int
    last_year: int
    sort_by: str
    order: list[str]
    scenarios: list[str]
    rows: list[ScenarioCumulativeRow]


class ScenarioCompareResponse(BaseModel):
    countries: list[str]
    # One list of ScenarioSeries per scenario ("BAU"/"Moderate"/"Aggressive"); each list has
    # one series per requested country (name=country), historical (<=2019) concatenated with
    # that scenario's own 2020-2040 projection into a single continuous line -- not summed
    # across countries, unlike /scenarios/cumulative and the view=global /scenarios/timeseries.
    scenarios: dict[str, list[ScenarioSeries]]


class CountriesResponse(BaseModel):
    featured: list[str]
    expanded: list[str]
    sovereign: list[str]


class CoverageResponse(BaseModel):
    """The first years the agent's tools can answer from, for the Ask page's subtitle. `emissions_start` is the annual per-country emissions
    series (the constant the loaders filter on); `temperature_start` is the first year of the Berkeley Earth record in the pipeline's provenance,
    null while that has not been generated."""
    emissions_start: int
    temperature_start: Optional[int] = None


class ExplorerColumnDetail(BaseModel):
    id: str
    label: str
    unit: str | None = None  # as the catalog (climate data sets) or OWID's codebook (OWID) writes it; None when there is none
    kind: str | None = None  # the catalog's indicator kind (level, cumulative, derived, ...); "key" for a row key
    decimals: int | None = None
    is_key: bool = False
    default: bool = False


class ExplorerMetaResponse(BaseModel):
    countries: list[str]  # [] for a global data set
    columns: list[str]
    year_min: int
    year_max: int
    dataset: str = "owid_country"
    grain: str = "country_year"
    keys: list[str] = ["country", "year"]
    columns_detail: list[ExplorerColumnDetail] = []


class ExplorerDatasetCoverage(BaseModel):
    first: str  # "YYYY", or "YYYY-MM" for a monthly data set
    last: str
    countries: int | None = None  # None for a global data set


class ExplorerDatasetSource(BaseModel):
    """The provenance entry behind a data set (the same SOURCE_KEYS `/correlation/meta` serves, trimmed to what the card and download use)."""

    provenance_id: str
    name: str | None = None
    short_citation: str | None = None
    short_license: str | None = None
    license: str | None = None
    required_citation_format: str | None = None
    landing_links: list[dict] = []
    source_urls: list[str] = []
    source_release: dict | str | None = None
    retrieved_at: str | None = None
    caveats: list[str] = []
    citations: list[str] = []


class ExplorerChartedOn(BaseModel):
    label: str
    path: str


class ExplorerDataset(BaseModel):
    id: str
    title: str
    source_label: str
    description: str
    row_label: str
    grain: str  # country_year | global_year | global_month
    keys: list[str]
    chain_step: str  # emissions | concentration | temperature
    available: bool
    unavailable_reason: str | None = None
    coverage: ExplorerDatasetCoverage | None = None
    default_year_range: list[int] | None = None
    licence_class: str | None = None  # open | non_commercial | non_commercial_share_alike; None without provenance
    source: ExplorerDatasetSource | None = None
    excluded_incomplete_years: list[int] = []
    charted_on: list[ExplorerChartedOn] = []
    method_note: str
    methods_anchor: str = "sources"


class ExplorerDatasetsResponse(BaseModel):
    datasets: list[ExplorerDataset]


class ExplorerDataResponse(BaseModel):
    columns: list[str]
    rows: list[dict]
    total_rows: int
    page: int
    page_size: int

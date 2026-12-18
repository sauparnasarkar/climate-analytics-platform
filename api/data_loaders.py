"""@lru_cache loaders mirroring app.py's @st.cache_data loaders 1:1."""

import json
import os
import warnings
from functools import lru_cache

import pandas as pd

from .constants import CUMULATIVE_BASE_YEAR, EMISSIONS_START_YEAR, FEATURED_COUNTRIES, WORLD_MAP_YEAR_EARLIEST, WORLD_MAP_YEAR_END, WORLD_MAP_YEAR_START

def default_data_dir(env=os.environ) -> str:
    """`<repo>/data`, unless `GHG_DATA_DIR` names another folder. The override exists for a second API instance that runs this checkout's code against another checkout's
    data (the preview's own API reads production's data, read-only); the climate folder follows it (`<DATA_DIR>/climate`) unless `CLIMATE_DATA_DIR` says otherwise."""
    return env.get("GHG_DATA_DIR") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


DATA_DIR = default_data_dir()


class DataNotFoundError(Exception):
    """Raised when a required CSV hasn't been generated yet — routers turn this into a 503."""

    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


def _path(name: str) -> str:
    return os.path.join(DATA_DIR, name)


@lru_cache(maxsize=1)
def load_features() -> pd.DataFrame:
    path = _path("ghg_features.csv")
    if not os.path.exists(path):
        raise DataNotFoundError("data/ghg_features.csv not found. Complete Week 2 of the notebook.")
    return pd.read_csv(path)


@lru_cache(maxsize=1)
def load_forecasts() -> pd.DataFrame:
    path = _path("ets_forecasts.csv")
    if not os.path.exists(path):
        raise DataNotFoundError("data/ets_forecasts.csv not found. Complete Week 4 of the notebook.")
    return pd.read_csv(path)


@lru_cache(maxsize=1)
def load_scenarios() -> pd.DataFrame:
    path = _path("scenario_projections.csv")
    if not os.path.exists(path):
        raise DataNotFoundError("data/scenario_projections.csv not found. Complete Week 5 of the notebook.")
    return pd.read_csv(path)


@lru_cache(maxsize=1)
def load_expanded_countries() -> list[str]:
    """Loads data/selected_countries.json (produced by week1_eda.ipynb §1.2's coverage +
    materiality selection). Unlike every other loader here, falls back to
    FEATURED_COUNTRIES with a warning rather than raising DataNotFoundError -- a missing
    expanded-country list should degrade gracefully (routers using it keep working, just
    scoped to the original 10) rather than 503 endpoints that don't otherwise need Week 1
    to have been re-run. Cached like every other loader: a selected_countries.json update
    needs a process restart to take effect."""
    path = _path("selected_countries.json")
    if not os.path.exists(path):
        warnings.warn("data/selected_countries.json not found. Falling back to FEATURED_COUNTRIES only.")
        return FEATURED_COUNTRIES
    with open(path) as f:
        return json.load(f)["expanded"]


@lru_cache(maxsize=1)
def load_raw() -> pd.DataFrame:
    path = _path("owid-co2-data.csv")
    if not os.path.exists(path):
        raise DataNotFoundError("data/owid-co2-data.csv not found.")
    cols = [
        "country", "year", "co2", "methane", "nitrous_oxide",
        "co2_per_capita", "methane_per_capita", "nitrous_oxide_per_capita",
        "co2_growth_prct", "co2_per_gdp",
    ]
    df_r = pd.read_csv(path, usecols=cols)
    return df_r[(df_r["country"].isin(load_expanded_countries())) & (df_r["year"] >= EMISSIONS_START_YEAR)].copy()


@lru_cache(maxsize=1)
def load_cumulative() -> pd.DataFrame:
    """OWID's cumulative-CO2 columns from CUMULATIVE_BASE_YEAR (1969) on, for every row (countries and the "World"
    aggregate -- the Rest-of-world band needs it). `cumulative_co2` (Mt) is the running total since each country's first
    record, so the 1970 display window (the endpoints cut to CUMULATIVE_YEAR_START) is a display window, not a counting start; the extra 1969 year is the base
    for counting from 1970 (`from_year`). iso_code marks sovereign rows (SPEC.md §6.1).
    Separate from load_raw() on purpose: that loader stays at 1990 for every other consumer."""
    path = _path("owid-co2-data.csv")
    if not os.path.exists(path):
        raise DataNotFoundError("data/owid-co2-data.csv not found.")
    cols = ["country", "year", "iso_code", "cumulative_co2", "share_global_cumulative_co2", "share_global_co2"]
    try:
        df_r = pd.read_csv(path, usecols=cols)
    except ValueError as e:  # usecols names a column the file doesn't have
        raise DataNotFoundError(f"data/owid-co2-data.csv is missing cumulative columns: {e}")
    return df_r[df_r["year"] >= CUMULATIVE_BASE_YEAR].copy()


@lru_cache(maxsize=1)
def load_raw_sovereign() -> pd.DataFrame:
    """All sovereign countries (iso_code.notna() filter, SPEC.md §6.1), year >= 1990. Backing
    dataframe for the Overview "All Countries" tier and the world map (both need every
    country, not just the ~40 expanded ones) -- Expanded/Selected keep reading
    load_features() (ghg_features.csv), unlike this loader which reads owid-co2-data.csv
    directly since ghg_features.csv is already restricted to the ~40 expanded countries.
    iso_code is included for the choropleth's `locations` and doubles as the sovereignty
    filter itself (see below) -- a real ISO-3 code is what distinguishes a sovereign country
    from an OWID aggregate row (mirrors notebook/constants.py's fix, SPEC.md §6.1)."""
    path = _path("owid-co2-data.csv")
    if not os.path.exists(path):
        raise DataNotFoundError("data/owid-co2-data.csv not found.")
    cols = [
        "country", "year", "co2", "methane", "nitrous_oxide", "iso_code",
        "co2_per_capita", "methane_per_capita", "nitrous_oxide_per_capita",
        "co2_growth_prct", "co2_per_gdp",
    ]
    df_r = pd.read_csv(path, usecols=cols)
    return df_r[df_r["iso_code"].notna() & (df_r["year"] >= EMISSIONS_START_YEAR)].copy()


@lru_cache(maxsize=1)
def _world_map_raw() -> pd.DataFrame:
    """The ISO-coded OWID rows from WORLD_MAP_YEAR_EARLIEST to WORLD_MAP_YEAR_END, read from disk ONCE. Every `start_year`
    the public endpoint accepts is a slice of this, so a caller cycling through start years cannot force repeated CSV reads
    (only a cheap in-memory slice and pivot)."""
    path = _path("owid-co2-data.csv")
    if not os.path.exists(path):
        raise DataNotFoundError("data/owid-co2-data.csv not found.")
    df_r = pd.read_csv(path, usecols=["country", "year", "co2", "iso_code"])
    return df_r[df_r["iso_code"].notna() & (df_r["year"] >= WORLD_MAP_YEAR_EARLIEST) & (df_r["year"] <= WORLD_MAP_YEAR_END)]


@lru_cache(maxsize=8)
def load_world_map_series(start_year: int = WORLD_MAP_YEAR_START) -> dict:
    """SPEC.md §5.17.1 -- the animated choropleth's full `start_year`..WORLD_MAP_YEAR_END payload
    (`start_year` defaults to WORLD_MAP_YEAR_START, 1990; the Area 2 globe and map ask for 1970,
    requirements §2.6), pivoted into a columnar shape once per start year and cached (this data is selection-invariant, so it's
    fetched once by the frontend regardless of country-selection changes, unlike
    load_raw_sovereign() which backs the selection-scoped /overview endpoint).

    No app.py mirror -- unlike every other loader in this file (whose docstring-level "mirrors
    app.py's @st.cache_data loaders 1:1" convention this loader deliberately breaks), since
    SPEC.md §5.17 is React-only with no equivalent Streamlit feature planned.

    Country order (iso_codes/countries) is fixed by sorting on iso_code once here, since
    `values[yearIdx][countryIdx]` is a positional index that must stay stable across requests.
    Each iso_code's country name is taken from its first matching row -- spot-checked against
    the real dataset before writing this (not assumed): zero iso_codes have more than one
    distinct country name across 1990-2025.

    Real no-data gaps (verified against the actual data, not just SPEC.md's draft claim of "6
    countries, all resolved by 1995"): 6 countries have a partial early-1990s gap (CXR, ERI,
    FSM, MHL, NAM, TLS -- resolved by 1995, matching the draft), but 3 more have *zero* co2 data
    across the entire range (MCO Monaco, SMR San Marino, VAT Vatican City) -- these simply never
    report emissions data in OWID. Not a bug in this loader; the no-data trace design (Chart)
    handles any number of always/sometimes-null countries generically, so this doesn't need
    special-casing here."""
    df_r = _world_map_raw()
    df_r = df_r[df_r["year"] >= start_year]

    country_meta = df_r[["iso_code", "country"]].drop_duplicates(subset="iso_code").sort_values("iso_code")
    iso_codes = country_meta["iso_code"].tolist()
    countries = country_meta["country"].tolist()
    years = list(range(start_year, WORLD_MAP_YEAR_END + 1))

    pivot = df_r.pivot(index="year", columns="iso_code", values="co2").reindex(index=years, columns=iso_codes)
    values = [[None if pd.isna(v) else float(v) for v in row] for row in pivot.to_numpy()]

    # The floor excludes exact zero, not just null -- confirmed against the real data:
    # Antarctica (a real ISO-3 code, iso_code.notna() lets it through this filter same as
    # every other entity in it) reports literal 0.0 co2 for 2008-2024, genuinely rather than
    # a missing value. log10(0) is undefined, and this range exists specifically to feed a
    # log-scaled color axis (see the class docstring) -- a 0.0 floor would make `colorRange`'s
    # lower bound produce a null zmin once log-transformed. The smallest genuinely *positive*
    # value (confirmed against real data: 0.004 Mt, vs. 0.0 including the zero rows) is the
    # correct log-scale floor.
    positive_co2 = df_r[df_r["co2"] > 0]["co2"]
    value_range = (float(positive_co2.min()), float(df_r["co2"].max()))

    return {
        "iso_codes": iso_codes,
        "countries": countries,
        "years": years,
        "values": values,
        "value_range": value_range,
    }


@lru_cache(maxsize=1)
def load_filtered() -> pd.DataFrame:
    """Week 1 output: all ~218 sovereign countries (iso_code.notna() filter, SPEC.md §6.1),
    year >= 1990 — the full raw+derived OWID panel, not reduced to the 10 focus countries
    or the 10-column feature set. Backs the Data Explorer endpoints. Deliberately does NOT
    apply load_raw()'s COUNTRIES restriction — exposing the wider country set is the point."""
    path = _path("ghg_filtered.csv")
    if not os.path.exists(path):
        raise DataNotFoundError("data/ghg_filtered.csv not found. Complete Week 1 of the notebook.")
    return pd.read_csv(path)


@lru_cache(maxsize=1)
def load_owid_codebook() -> dict[str, str]:
    """OWID's own unit for each column of its CO₂ dataset (`data/owid-co2-codebook.csv`, downloaded by the refresh job; SPEC.md §5.37).

    Units are a label, not data, so unlike every other loader here this never raises: a missing, unreadable or unit-less codebook gives `{}`
    and the Data Explorer shows OWID's columns without units. The unit text is kept exactly as OWID writes it."""
    path = _path("owid-co2-codebook.csv")
    if not os.path.exists(path):
        return {}
    try:
        book = pd.read_csv(path, usecols=lambda c: c in ("column", "unit"))
    except (OSError, ValueError, pd.errors.ParserError, UnicodeDecodeError):
        return {}
    if not {"column", "unit"} <= set(book.columns):
        return {}
    return {str(c): u.strip() for c, u in zip(book["column"], book["unit"]) if isinstance(u, str) and u.strip()}


@lru_cache(maxsize=1)
def load_model_comparison() -> pd.DataFrame:
    path = _path("model_comparison.csv")
    if not os.path.exists(path):
        raise DataNotFoundError("data/model_comparison.csv not found. Complete Week 4 of the notebook.")
    return pd.read_csv(path)


@lru_cache(maxsize=1)
def load_ets_parameters() -> pd.DataFrame:
    path = _path("ets_parameters.csv")
    if not os.path.exists(path):
        raise DataNotFoundError("data/ets_parameters.csv not found. Complete Week 4 of the notebook.")
    return pd.read_csv(path)


@lru_cache(maxsize=1)
def load_feature_importance() -> pd.DataFrame:
    path = _path("feature_importance.csv")
    if not os.path.exists(path):
        raise DataNotFoundError("data/feature_importance.csv not found. Complete Week 3 of the notebook.")
    return pd.read_csv(path)

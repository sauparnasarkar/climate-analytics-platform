# ── Project constants — shared across all week notebooks ──────────────────
#
# Imported by week1_eda.ipynb through week5_scenarios.ipynb via
# `from constants import *`. Single source of truth: do not redefine
# FEATURED_COUNTRIES, NON_SOVEREIGN, FEATURES, TARGET, etc. inside any notebook.

import json
import os
import zlib

OWID_URL = "https://raw.githubusercontent.com/owid/co2-data/master/owid-co2-data.csv"
# OWID's codebook (one row per column: description and unit), the source of the Data Explorer's OWID column units (SPEC.md §5.37).
OWID_CODEBOOK_URL = "https://raw.githubusercontent.com/owid/co2-data/master/owid-co2-codebook.csv"

FEATURED_COUNTRIES = [
    "China", "United States", "India", "Russia", "Japan",
    "Germany", "Brazil", "United Kingdom", "South Africa", "Australia",
]
# Note: OWID uses "United States" (not "USA") and "United Kingdom" (not "UK")
COUNTRIES = FEATURED_COUNTRIES  # back-compat alias — nothing new should reference this name

_SELECTED_COUNTRIES_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "data", "selected_countries.json"
)


def get_expanded_countries():
    """Loads data/selected_countries.json, produced by week1_eda.ipynb §1.2's
    coverage + materiality selection (computed from live OWID data, persisted rather than
    hardcoded). Raises FileNotFoundError if Week 1 hasn't been run yet — by design: Weeks
    2-5 genuinely cannot proceed without it, so failing loudly here is correct."""
    if not os.path.exists(_SELECTED_COUNTRIES_PATH):
        raise FileNotFoundError(
            "data/selected_countries.json not found. Run week1_eda.ipynb §1.2 first."
        )
    with open(_SELECTED_COUNTRIES_PATH) as f:
        return json.load(f)["expanded"]


TRAIN_CUTOFF = 2018   # train: 1990–2018  |  test: 2019 onward (every later year with data; the window grows with each refresh)
FORECAST_END = 2043   # 20 years beyond 2023

# Forecast intervals (week4 §4.3) come from simulation. Each country's draw is seeded from this base and the
# country's name, so a refresh on unchanged data reproduces the same interval bounds, and adding or removing a
# country leaves every other country's bounds unchanged. The mean forecast does not use the seed.
FORECAST_SIMULATION_SEED = 4318


def forecast_seed(country: str) -> int:
    """Stable per-country seed for the interval simulation (an unsigned 32-bit integer)."""
    return (FORECAST_SIMULATION_SEED + zlib.crc32(country.encode("utf-8"))) % 2**32

# Week 3 regression only (see SPEC.md §6.1). Deliberately a separate constant from TARGET,
# not a replacement -- week4_ets_forecasting.ipynb still needs TARGET='co2' for same-year
# ETS evaluation, a genuinely different task (pure time-series extrapolation) that happened
# to share this symbol only incidentally. target_co2_next = co2 shifted forward one year per
# country, computed inline in week3_regression.ipynb (never persisted to ghg_features.csv).
REGRESSION_TARGET = 'target_co2_next'

NON_SOVEREIGN = [
    # Continental / regional aggregates (OWID)
    "World", "Asia", "Europe", "Africa", "North America", "South America",
    "Oceania",
    # Continental / regional aggregates (GCP variants)
    "Africa (GCP)", "Asia (GCP)", "Europe (GCP)",
    "North America (GCP)", "South America (GCP)", "Oceania (GCP)",
    "Central America (GCP)", "Middle East (GCP)",
    # Sub-regional exclusion variants
    "Asia (excl. China and India)",
    "Europe (excl. EU-27)", "Europe (excl. EU-28)",
    "North America (excl. USA)",
    # European Union aggregates
    "European Union (27)", "European Union (28)",
    # Income / development groupings
    "High-income countries", "Low-income countries",
    "Upper-middle-income countries", "Lower-middle-income countries",
    "Least developed countries (Jones et al.)",
    # OECD / Non-OECD groupings
    "OECD (GCP)", "OECD (Jones et al.)", "Non-OECD (GCP)",
    # International transport (components — "International transport" does not exist in OWID)
    "International aviation", "International shipping",
    # Special / historical entries
    "Kuwaiti Oil Fires", "Kuwaiti Oil Fires (GCP)",
    "Ryukyu Islands (GCP)",
]

GAS_COLUMNS = {
    "CO₂":                "co2",
    "Methane (CH₄)":      "methane",
    "Nitrous Oxide (N₂O)": "nitrous_oxide",
}

FEATURES = [
    'years_since_1990', 'co2_5yr_rolling_mean',
    'co2_lag1', 'co2_lag2', 'co2_lag3', 'co2_yoy_pct_change',
]
TARGET = 'co2'

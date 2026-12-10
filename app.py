"""
GHG Emissions Trend Analysis & Forecasting — Streamlit Dashboard

Week 6 Stretch Goal: Fill in the # TODO sections for each page.

Prerequisites:
  - data/ghg_features.csv          (generated in Week 2)
  - data/ets_forecasts.csv         (generated in Week 4, for Forecasts page)
  - data/scenario_projections.csv  (generated in Week 5, optional)
  - data/ets_parameters.csv        (generated in Week 4, optional — Forecasts page insights)
  - data/feature_importance.csv    (generated in Week 3, optional — Forecasts page insights)

Run with:
    streamlit run app.py
"""

import json
import os
import warnings

# Work around a segfault in pyarrow's bundled mimalloc allocator, hit when Streamlit
# converts a DataFrame containing NaNs to Arrow for st.dataframe() (observed crashing in
# arrow::py::NumPyNullsConverter::Convert on macOS 26 / Python 3.14 / pyarrow 25.0.0).
# Must be set before pyarrow is imported / initializes its default memory pool.
os.environ.setdefault("ARROW_DEFAULT_MEMORY_POOL", "system")

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

# ── Constants ─────────────────────────────────────────────────────────────────
FEATURED_COUNTRIES = [
    "China", "United States", "India", "Russia", "Japan",
    "Germany", "Brazil", "United Kingdom", "South Africa", "Australia",
]

MAX_SELECTED_COUNTRIES = 10

# Mirrors notebook/constants.py's NON_SOVEREIGN verbatim — kept in sync by hand, same
# three-way-mirror convention as FEATURED_COUNTRIES across notebook/, api/, and app.py.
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
    "CO₂":                 "co2",
    "Methane (CH₄)":       "methane",
    "Nitrous Oxide (N₂O)": "nitrous_oxide",
}

SCENARIO_COLORS = {
    "BAU":        "blue",
    "Moderate":   "orange",
    "Aggressive": "green",
}

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="GHG Emissions Analysis",
    page_icon="🌍",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Data loaders ──────────────────────────────────────────────────────────────
@st.cache_data
def load_features():
    """Load the feature-engineered dataset produced in Week 2."""
    path = "data/ghg_features.csv"
    if not os.path.exists(path):
        return None
    return pd.read_csv(path)


@st.cache_data
def load_forecasts():
    """Load ETS(A,Ad,N) forecast results produced in Week 4."""
    path = "data/ets_forecasts.csv"
    if not os.path.exists(path):
        return None
    return pd.read_csv(path)


@st.cache_data
def load_scenarios():
    """Load scenario projections produced in Week 5 (optional)."""
    path = "data/scenario_projections.csv"
    if not os.path.exists(path):
        return None
    return pd.read_csv(path)


@st.cache_data
def get_expanded_countries():
    """Loads data/selected_countries.json (produced by week1_eda.ipynb §1.2's coverage +
    materiality selection). Falls back to FEATURED_COUNTRIES with a warning rather than
    crashing the app — a missing expanded-country list should degrade gracefully (every
    page keeps working, just scoped to the original 10) rather than block the whole
    dashboard on Week 1 having been re-run."""
    path = "data/selected_countries.json"
    if not os.path.exists(path):
        warnings.warn("data/selected_countries.json not found. Falling back to FEATURED_COUNTRIES only.")
        return FEATURED_COUNTRIES
    with open(path) as f:
        data = json.load(f)
    expanded = data.get("expanded")
    if not isinstance(expanded, list) or not expanded:
        warnings.warn(
            "data/selected_countries.json 'expanded' key is missing, not a list, or empty. "
            "Falling back to FEATURED_COUNTRIES only."
        )
        return FEATURED_COUNTRIES
    return expanded


@st.cache_data
def load_raw():
    """OWID raw data for methane/N₂O columns, filtered to the expanded country list, 1990+."""
    path = "data/owid-co2-data.csv"
    if not os.path.exists(path):
        return None
    cols = ["country", "year", "co2", "methane", "nitrous_oxide"]
    df_r = pd.read_csv(path, usecols=cols)
    return df_r[(df_r["country"].isin(get_expanded_countries())) & (df_r["year"] >= 1990)].copy()


@st.cache_data
def load_raw_sovereign():
    """All sovereign countries (iso_code.notna() filter, SPEC.md §6.1), year >= 1990. Backs
    the Overview page's "All Countries" tier only -- Expanded/Selected keep reading
    load_features() (ghg_features.csv), unlike this loader which reads owid-co2-data.csv
    directly since ghg_features.csv is already restricted to the ~40 expanded countries."""
    path = "data/owid-co2-data.csv"
    if not os.path.exists(path):
        return None
    cols = ["country", "year", "co2", "iso_code"]
    df_r = pd.read_csv(path, usecols=cols)
    return df_r[df_r["iso_code"].notna() & (df_r["year"] >= 1990)].copy()


@st.cache_data
def load_filtered():
    """Week 1 output: all ~218 sovereign countries (iso_code.notna() filter, SPEC.md §6.1),
    year >= 1990 — the full raw+derived OWID panel, not reduced to the 10 focus countries
    or the 10-column feature set. Backs the Data Explorer page."""
    path = "data/ghg_filtered.csv"
    if not os.path.exists(path):
        return None
    return pd.read_csv(path)


@st.cache_data
def load_model_comparison():
    """Load five-model MAE/RMSE comparison table produced in Week 4 §4.6."""
    path = "data/model_comparison.csv"
    if not os.path.exists(path):
        return None
    return pd.read_csv(path)


@st.cache_data
def load_ets_parameters():
    """Load ETS(A,Ad,N) fitted smoothing parameters (α, β*, φ) for each country — Week 4."""
    path = "data/ets_parameters.csv"
    if not os.path.exists(path):
        return None
    return pd.read_csv(path)


@st.cache_data
def load_feature_importance():
    """Load pooled Random Forest feature importances produced in Week 3 §3.6."""
    path = "data/feature_importance.csv"
    if not os.path.exists(path):
        return None
    return pd.read_csv(path)


def overview_tier_metrics(df, countries, label):
    """Mirrors api/routers/overview.py's _tier_metrics -- one dict of Overview KPI values
    for a given (dataframe, country-list) pair. `df` is already the full backing dataframe
    for the tier (load_raw_sovereign() for All Countries, load_features() for
    Expanded/Selected). `countries=None` means "use the whole df, no further filtering" --
    the All Countries tier, whose only filtering is already load_raw_sovereign()'s own
    iso_code.notna() exclusion."""
    if countries is None:
        df_tier = df
        countries_count = df_tier["country"].nunique()
    else:
        df_tier = df[df["country"].isin(countries)]
        countries_count = len(countries)
    latest_year = int(df_tier["year"].max())
    latest_total = float(df_tier[df_tier["year"] == latest_year]["co2"].sum())
    base_total = float(df_tier[df_tier["year"] == 1990]["co2"].sum())
    # A single selected country (possible via the Selected tier's multiselect) may have no
    # 1990 row -- guard against division by zero rather than crashing the page.
    pct_change = (latest_total - base_total) / base_total * 100 if base_total else 0.0
    return {
        "label": label,
        "countries_count": countries_count,
        "latest_year": latest_year,
        "latest_co2_total": latest_total,
        "co2_1990_total": base_total,
        "pct_change_since_1990": pct_change,
    }


def render_tier_metrics(tier):
    """Renders one overview_tier_metrics() dict as a 3-column st.metric row."""
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric(f"CO₂ ({tier['latest_year']})", f"{tier['latest_co2_total']:,.0f} MtCO₂")
    with col2:
        st.metric("% Change since 1990", f"{tier['pct_change_since_1990']:+.1f}%")
    with col3:
        st.metric("Countries", tier["countries_count"])


# ── Sidebar ───────────────────────────────────────────────────────────────────
st.sidebar.title("🌍 GHG Emissions Analysis")
st.sidebar.divider()

page = st.sidebar.radio(
    "Navigate",
    ["Overview", "Historical Trends", "Country Profile", "Forecasts", "Scenario Comparison", "Data Explorer", "About"],
)

st.sidebar.divider()
st.sidebar.caption("Sauparna Sarkar")

# ── Load data ─────────────────────────────────────────────────────────────────
df            = load_features()
df_forecasts  = load_forecasts()
df_scenarios  = load_scenarios()
df_raw        = load_raw()
df_raw_sov    = load_raw_sovereign()
df_filtered   = load_filtered()
df_model_cmp  = load_model_comparison()
df_ets_params = load_ets_parameters()
df_feat_imp   = load_feature_importance()

# ─────────────────────────────────────────────────────────────────────────────
# OVERVIEW
# ─────────────────────────────────────────────────────────────────────────────
if page == "Overview":
    st.title("GHG Emissions Trend Analysis and Forecasting")
    st.markdown(
        f"An end-to-end analysis of greenhouse gas emissions for {len(get_expanded_countries())} major countries "
        "using the OWID CO₂ dataset, regression models, and ETS(A,Ad,N) forecasting."
    )
    st.divider()

    if df is None:
        st.warning(
            "⚠️ `data/ghg_features.csv` not found.\n\n"
            "Complete **Week 2** of the notebook to generate this file, then restart the app."
        )
    elif df_raw_sov is None:
        st.warning(
            "⚠️ `data/owid-co2-data.csv` not found.\n\n"
            "Download the OWID dataset per the README, then restart the app."
        )
    else:
        expanded = get_expanded_countries()

        st.subheader("All Countries")
        render_tier_metrics(overview_tier_metrics(df_raw_sov, None, "All Countries"))

        st.divider()
        st.subheader("Expanded (Coverage + ≥100 Mt)")
        render_tier_metrics(overview_tier_metrics(df, expanded, "Expanded"))

        st.divider()
        picker_col, reset_col = st.columns([4, 1])
        with picker_col:
            selected_countries = st.multiselect(
                f"Select countries (up to {MAX_SELECTED_COUNTRIES}/{len(expanded)})",
                options=expanded,
                default=FEATURED_COUNTRIES,
                max_selections=MAX_SELECTED_COUNTRIES,
                key="overview_selected_countries",
            )
        with reset_col:
            st.write("")  # vertical alignment spacer to match the multiselect's label row
            st.button(
                "Reset to default",
                on_click=lambda: st.session_state.update(overview_selected_countries=FEATURED_COUNTRIES),
            )
        st.markdown("  |  ".join(selected_countries))

        if not selected_countries:
            st.warning("Select at least one country.")
        else:
            st.divider()
            st.subheader("Selected")
            selected_tier = overview_tier_metrics(df, selected_countries, "Selected")
            render_tier_metrics(selected_tier)
            latest_year = selected_tier["latest_year"]

            df_bar = (df[(df["year"] == latest_year) & (df["country"].isin(selected_countries))][["country", "co2"]]
                      .sort_values("co2", ascending=False))
            fig = px.bar(df_bar, x="country", y="co2",
                         labels={"co2": "CO₂ (MtCO₂)", "country": "Country"},
                         title=f"CO₂ Emissions by Country ({latest_year})")
            st.plotly_chart(fig, use_container_width=True)

            st.divider()
            st.subheader(f"Top Movers Since 1990 ({len(selected_countries)} Selected Countries)")
            st.caption(
                "Fastest growth and largest reduction in CO₂ emissions, 1990 → "
                f"{latest_year}, among the {len(selected_countries)} selected countries."
            )

            co2_1990_by_country   = df[(df["year"] == 1990) & (df["country"].isin(selected_countries))].set_index("country")["co2"]
            co2_latest_by_country = df[(df["year"] == latest_year) & (df["country"].isin(selected_countries))].set_index("country")["co2"]
            absolute_change = co2_latest_by_country - co2_1990_by_country
            pct_change_by_country = absolute_change / co2_1990_by_country * 100

            movers = pd.DataFrame({
                "1990 (MtCO₂)": co2_1990_by_country,
                f"{latest_year} (MtCO₂)": co2_latest_by_country,
                "Absolute Change (MtCO₂)": absolute_change,
                "% Change": pct_change_by_country,
            }).dropna().sort_values("% Change", ascending=False)

            if movers.empty:
                # Every real expanded country currently has both a 1990 and latest-year
                # row (verified against live data), so this can't happen today -- but
                # selected_countries is arbitrary user input, and a future
                # selected_countries.json regeneration isn't guaranteed to preserve that.
                st.info("Not enough data to compute Top Movers for this selection.")
            else:
                col_growth, col_reduction = st.columns(2)
                with col_growth:
                    top_growth = movers.iloc[0]
                    st.metric(
                        f"Fastest Growth — {movers.index[0]}",
                        f"{top_growth['% Change']:+.1f}%",
                        f"{top_growth['Absolute Change (MtCO₂)']:+,.0f} MtCO₂",
                    )
                with col_reduction:
                    top_reduction = movers.iloc[-1]
                    st.metric(
                        f"Largest Reduction — {movers.index[-1]}",
                        f"{top_reduction['% Change']:+.1f}%",
                        f"{top_reduction['Absolute Change (MtCO₂)']:+,.0f} MtCO₂",
                    )

                fig_movers = px.bar(
                    movers.reset_index(), x="country", y="% Change",
                    labels={"country": "Country", "% Change": f"% Change in CO₂ (1990→{latest_year})"},
                    title=f"CO₂ % Change by Country, 1990–{latest_year}",
                    color="% Change", color_continuous_scale=["green", "lightgrey", "crimson"],
                )
                st.plotly_chart(fig_movers, use_container_width=True)

# ─────────────────────────────────────────────────────────────────────────────
# HISTORICAL TRENDS
# ─────────────────────────────────────────────────────────────────────────────
elif page == "Historical Trends":
    st.title("Historical Emissions Trends")

    if df is None:
        st.warning("Complete Week 2 to enable this page.")
    else:
        _expanded = get_expanded_countries()
        selected_countries = st.multiselect(
            f"Select countries (up to {MAX_SELECTED_COUNTRIES}/{len(_expanded)})",
            options=_expanded,
            default=FEATURED_COUNTRIES[:5],
            max_selections=MAX_SELECTED_COUNTRIES,
        )

        gas_label = st.selectbox("Emissions metric", options=list(GAS_COLUMNS.keys()))
        gas_col   = GAS_COLUMNS[gas_label]

        st.subheader(f"{gas_label} Emissions Over Time")
        if selected_countries:
            if df_raw is not None:
                df_plot = (df_raw[df_raw["country"].isin(selected_countries)]
                           .dropna(subset=[gas_col]))
                fig = px.line(df_plot, x="year", y=gas_col, color="country",
                              title=f"{gas_label} Emissions by Country",
                              labels={"year": "Year", gas_col: f"{gas_label} (MtCO₂e)"})
                fig.update_layout(legend_title="Country")
                st.plotly_chart(fig, use_container_width=True)
            else:
                st.warning("⚠️ `data/owid-co2-data.csv` not found.")
        else:
            st.warning("Select at least one country.")

        st.divider()
        st.subheader("GHG Share by Gas Type per Decade")
        if df_raw is not None:
            gas_cols_list = list(GAS_COLUMNS.values())
            dg = df_raw.assign(decade=(df_raw["year"] // 10) * 10)
            agg = dg.groupby("decade")[gas_cols_list].sum()
            agg_pct = agg.div(agg.sum(axis=1), axis=0) * 100
            gas_labels_inv = {v: k for k, v in GAS_COLUMNS.items()}
            agg_long = (agg_pct.reset_index()
                        .melt(id_vars="decade", var_name="gas", value_name="share"))
            agg_long = agg_long.assign(gas=agg_long["gas"].map(gas_labels_inv))
            fig2 = px.bar(agg_long, x="decade", y="share", color="gas", barmode="stack",
                          title=f"GHG Composition by Decade — {len(get_expanded_countries())} Countries (% share)",
                          labels={"decade": "Decade", "share": "Share (%)", "gas": "Gas"})
            st.plotly_chart(fig2, use_container_width=True)
        else:
            st.warning("⚠️ `data/owid-co2-data.csv` not found.")

# ─────────────────────────────────────────────────────────────────────────────
# COUNTRY PROFILE
# ─────────────────────────────────────────────────────────────────────────────
elif page == "Country Profile":
    st.title("Country Profile")

    if df is None:
        st.warning("Complete Week 2 to enable this page.")
    else:
        expanded   = get_expanded_countries()
        _default_idx = next((i for i, c in enumerate(expanded) if c == FEATURED_COUNTRIES[0]), 0)
        country    = st.selectbox(f"Select a country ({len(expanded)} available)", options=expanded, index=_default_idx)
        df_country = df[df["country"] == country].sort_values("year").copy()

        col1, col2 = st.columns(2)

        with col1:
            st.subheader(f"CO₂ Emissions")
            fig = px.line(df_country, x="year", y="co2",
                          title=f"CO₂ Emissions — {country}",
                          labels={"year": "Year", "co2": "CO₂ (MtCO₂)"})
            st.plotly_chart(fig, use_container_width=True)

        with col2:
            st.subheader("CO₂ per Capita")
            fig = px.line(df_country, x="year", y="co2_per_capita",
                          title=f"CO₂ per Capita — {country}",
                          labels={"year": "Year", "co2_per_capita": "tCO₂/person"})
            st.plotly_chart(fig, use_container_width=True)

        st.subheader("Year-on-Year Change (%)")
        df_yoy = df_country.dropna(subset=["co2_yoy_pct_change"]).copy()
        df_yoy.loc[:, "direction"] = df_yoy["co2_yoy_pct_change"].apply(
            lambda v: "Decrease" if v < 0 else "Increase")
        fig = px.bar(df_yoy, x="year", y="co2_yoy_pct_change", color="direction",
                     color_discrete_map={"Increase": "steelblue", "Decrease": "crimson"},
                     title=f"Year-on-Year CO₂ Change — {country}",
                     labels={"year": "Year", "co2_yoy_pct_change": "YoY % Change"})
        fig.update_layout(showlegend=True)
        st.plotly_chart(fig, use_container_width=True)

        st.subheader("Key Statistics")
        display_cols = ["year", "co2", "co2_per_capita", "co2_yoy_pct_change", "ghg_intensity"]
        available    = [c for c in display_cols if c in df_country.columns]
        df_display = df_country[available].set_index("year").round(2).rename(
            columns={"ghg_intensity": "ghg_intensity (kg CO₂e/$ GDP)"}
        )
        st.dataframe(df_display, use_container_width=True)

# ─────────────────────────────────────────────────────────────────────────────
# FORECASTS
# ─────────────────────────────────────────────────────────────────────────────
elif page == "Forecasts":
    st.title("ETS(A,Ad,N) Emissions Forecasts (2019–2043)")
    st.markdown(
        "Forecasts from Holt's Damped Trend ETS(A,Ad,N) trained on 1990–2018, "
        "with 95% confidence intervals extending to 2043."
    )

    if df_forecasts is None:
        st.warning(
            "⚠️ `data/ets_forecasts.csv` not found.\n\n"
            "Complete **Week 4** of the notebook and save your forecast results, "
            "then restart the app."
        )
    else:
        expanded = get_expanded_countries()
        _default_idx = next((i for i, c in enumerate(expanded) if c == FEATURED_COUNTRIES[0]), 0)
        country = st.selectbox(f"Select a country ({len(expanded)} available)", options=expanded, index=_default_idx)

        st.subheader(f"Forecast — {country}")
        fc_c   = df_forecasts[df_forecasts["country"] == country].sort_values("year")
        hist_c = df[(df["country"] == country) & (df["year"] <= 2018)].sort_values("year")
        hold_c = df[(df["country"] == country) & (df["year"] >  2018)].sort_values("year")

        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=hist_c["year"], y=hist_c["co2"],
            name="Historical (1990–2018)", line=dict(color="steelblue", width=2)))
        fig.add_trace(go.Scatter(
            x=hold_c["year"], y=hold_c["co2"],
            name=f"Holdout actuals ({int(hold_c['year'].min())}–{int(hold_c['year'].max())})" if not hold_c.empty else "Holdout actuals", line=dict(color="darkorange", width=2)))
        fig.add_trace(go.Scatter(
            x=fc_c["year"], y=fc_c["mean"],
            name="ETS Forecast", line=dict(color="green", width=2)))
        fig.add_trace(go.Scatter(
            x=pd.concat([fc_c["year"], fc_c["year"].iloc[::-1]]),
            y=pd.concat([fc_c["ci_upper"], fc_c["ci_lower"].iloc[::-1]]),
            fill="toself", fillcolor="rgba(0,128,0,0.15)",
            line=dict(color="rgba(255,255,255,0)"), name="95% CI"))
        fig.update_layout(
            title=f"ETS(A,Ad,N) Forecast — {country}",
            xaxis_title="Year", yaxis_title="CO₂ (MtCO₂)",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1))
        st.plotly_chart(fig, use_container_width=True)

        st.divider()
        st.subheader(f"Forecast Summary — All {len(get_expanded_countries())} Countries")
        rows = []
        for c in get_expanded_countries():
            fc = df_forecasts[df_forecasts["country"] == c].set_index("year")["mean"]
            actual_2020 = df[(df["country"] == c) & (df["year"] == 2020)]["co2"].values
            if len(actual_2020) == 0:
                continue
            a2020 = actual_2020[0]
            f2040 = fc.get(2040, float("nan"))
            rows.append({
                "Country":               c,
                "2030 Forecast (MtCO₂)": round(fc.get(2030, float("nan")), 1),
                "2035 Forecast":         round(fc.get(2035, float("nan")), 1),
                "2040 Forecast":         round(f2040, 1),
                "2020 Actual":           round(a2020, 1),
                "% Change 2020→2040":    round((f2040 - a2020) / a2020 * 100, 1),
            })
        df_fc_summary = (pd.DataFrame(rows)
                         .set_index("Country")
                         .sort_values("2040 Forecast", ascending=False))
        st.dataframe(df_fc_summary, use_container_width=True)

        if df_model_cmp is not None:
            with st.expander("Five-Model Comparison Table (MAE / RMSE)"):
                st.dataframe(df_model_cmp.set_index("country"), use_container_width=True)

        if df_ets_params is not None:
            with st.expander(f"ETS(A,Ad,N) Fitted Parameters — All {len(df_ets_params)} Countries"):
                st.markdown(
                    "**α** (level smoothing), **β\\*** (trend smoothing), and **φ** (damping) "
                    "for each country's Holt's Damped Trend model, fit on 1990–2018."
                )
                df_params_display = df_ets_params.rename(columns={
                    "alpha": "α (level)", "beta_star": "β* (trend)", "phi": "φ (damping)",
                }).set_index("country")
                st.dataframe(df_params_display.round(4), use_container_width=True)

        if df_feat_imp is not None:
            with st.expander("Random Forest Feature Importance (Pooled Model)"):
                fig = px.bar(
                    df_feat_imp.sort_values("importance"),
                    x="importance", y="feature", orientation="h",
                    labels={"importance": "Importance (mean decrease in impurity)", "feature": "Feature"},
                    title="RF Pooled Feature Importances (Pooled Model)",
                )
                st.plotly_chart(fig, use_container_width=True)

# ─────────────────────────────────────────────────────────────────────────────
# SCENARIO COMPARISON
# ─────────────────────────────────────────────────────────────────────────────
elif page == "Scenario Comparison":
    st.title("Scenario Comparison (2025–2040)")
    st.markdown(
        "Compare **Business as Usual (BAU)**, **Moderate Mitigation (−2%/yr)**, "
        "and **Aggressive Mitigation (−5%/yr)** starting from 2025."
    )

    if df_scenarios is None:
        st.warning(
            "⚠️ `data/scenario_projections.csv` not found.\n\n"
            "Complete **Week 5** of the notebook to generate this file, then restart the app."
        )
    else:
        view_mode = st.radio("View", ["Single Country", "Global Aggregate"], horizontal=True)

        if view_mode == "Single Country":
            expanded = get_expanded_countries()
            _default_idx = next((i for i, c in enumerate(expanded) if c == FEATURED_COUNTRIES[0]), 0)
            country = st.selectbox(f"Select a country ({len(expanded)} available)", options=expanded, index=_default_idx)
            countries_in_view = [country]
            title_suffix = country
        else:
            countries_in_view = get_expanded_countries()
            title_suffix = f"All {len(countries_in_view)} Countries"

        hist = (
            df[(df["country"].isin(countries_in_view)) & (df["year"] <= 2024)]
            .groupby("year")["co2"].sum()
            if df is not None else pd.Series(dtype=float)
        )
        level_1990 = hist.loc[1990] if 1990 in hist.index else None

        fig = go.Figure()
        if not hist.empty:
            fig.add_trace(go.Scatter(
                x=hist.index, y=hist.values,
                name="Historical (1990–2024)", line=dict(color="grey", width=2)))
        for scenario, color in SCENARIO_COLORS.items():
            # All three lines come from scenario_projections.csv (2025 onward), so BAU is the same baseline the other two are derived from.
            series = (
                df_scenarios[
                    (df_scenarios["country"].isin(countries_in_view)) &
                    (df_scenarios["scenario"] == scenario)
                ].groupby("year")["co2_projected"].sum()
            )
            fig.add_trace(go.Scatter(
                x=series.index, y=series.values,
                name=scenario, line=dict(color=color, width=2)))
        if level_1990 is not None:
            fig.add_hline(
                y=level_1990, line_dash="dot", line_color="gray",
                annotation_text="1990 level", annotation_position="bottom right")
        fig.update_layout(
            title=f"CO₂ Emissions Scenarios — {title_suffix}",
            xaxis_title="Year", yaxis_title="CO₂ (MtCO₂)",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        )
        st.plotly_chart(fig, use_container_width=True)

        st.divider()
        st.subheader("Cumulative Emissions Impact, 2025–2040")
        sort_scenario = st.radio(
            "Sort by cumulative emissions under scenario",
            list(SCENARIO_COLORS.keys()), horizontal=True,
        )
        cumulative = (
            df_scenarios.groupby(["country", "scenario"])["co2_projected"].sum()
            .reset_index().rename(columns={"co2_projected": "cumulative_co2"})
        )
        order = (
            cumulative[cumulative["scenario"] == sort_scenario]
            .sort_values("cumulative_co2", ascending=False)["country"].tolist()
        )
        fig2 = px.bar(
            cumulative, x="country", y="cumulative_co2", color="scenario", barmode="group",
            category_orders={"country": order, "scenario": list(SCENARIO_COLORS.keys())},
            color_discrete_map=SCENARIO_COLORS,
            labels={"country": "Country", "cumulative_co2": "Cumulative CO₂, 2025–2040 (MtCO₂)",
                    "scenario": "Scenario"},
            title=f"Cumulative CO₂ Emissions by Scenario, 2025–2040 (sorted by {sort_scenario})",
        )
        st.plotly_chart(fig2, use_container_width=True)

        table = cumulative.pivot(index="country", columns="scenario", values="cumulative_co2")
        table = table[list(SCENARIO_COLORS.keys())].loc[order].round(0)
        st.dataframe(table, use_container_width=True)

# ─────────────────────────────────────────────────────────────────────────────
# DATA EXPLORER
# ─────────────────────────────────────────────────────────────────────────────
elif page == "Data Explorer":
    st.title("Data Explorer")
    st.markdown(
        "Browse the full underlying dataset behind this dashboard: **every sovereign "
        "country** (regional and income-group aggregates like \"World\" or \"European "
        "Union\" excluded), from **1990 onward** — the raw and derived OWID columns, not "
        f"just the {len(FEATURED_COUNTRIES)} focus countries or the reduced feature set used elsewhere in this app."
    )

    if df_filtered is None:
        st.warning(
            "⚠️ `data/ghg_filtered.csv` not found.\n\n"
            "Complete **Week 1** of the notebook to generate this file, then restart the app."
        )
    else:
        selected_countries = st.multiselect(
            "Countries (leave empty to show all)",
            options=sorted(df_filtered["country"].unique()),
        )

        data_year_min = int(df_filtered["year"].min())
        data_year_max = int(df_filtered["year"].max())
        year_range = st.slider(
            "Year range",
            min_value=data_year_min,
            max_value=data_year_max,
            value=(data_year_min, data_year_max),
        )

        default_columns = [
            c for c in ["country", "year", "co2", "co2_per_capita", "population", "gdp", "total_ghg"]
            if c in df_filtered.columns
        ]
        selected_columns = st.multiselect(
            "Columns",
            options=df_filtered.columns.tolist(),
            default=default_columns,
        )

        explorer_filtered = df_filtered[
            (df_filtered["year"] >= year_range[0]) & (df_filtered["year"] <= year_range[1])
        ]
        if selected_countries:
            explorer_filtered = explorer_filtered[explorer_filtered["country"].isin(selected_countries)]

        if len(selected_columns) == 0:
            st.info("Select at least one column to preview the data.")
        else:
            st.subheader("Dataset Preview")
            st.dataframe(explorer_filtered[selected_columns], use_container_width=True)

            st.download_button(
                "Download filtered data as CSV",
                data=explorer_filtered[selected_columns].to_csv(index=False).encode("utf-8"),
                file_name="ghg_filtered_export.csv",
                mime="text/csv",
            )

            st.subheader("Dataset Summary")
            st.write(f"Rows: {explorer_filtered.shape[0]}")
            st.write(f"Columns: {len(selected_columns)}")

            st.subheader("Summary Statistics")
            st.dataframe(explorer_filtered[selected_columns].describe(include="all"), use_container_width=True)

# ─────────────────────────────────────────────────────────────────────────────
# ABOUT
# ─────────────────────────────────────────────────────────────────────────────
elif page == "About":
    st.title("About This Project")
    countries_row = (
        f"{len(get_expanded_countries())} countries analyzed (data-quality coverage + "
        f"emissions-materiality selection). Featured for comparison: {', '.join(FEATURED_COUNTRIES)}."
    )
    st.markdown(f"""
## GHG Emissions Trend Analysis and Forecasting

This dashboard is a reference implementation for a 7-week data science project.

---

### Methodology Summary

| Step | Detail |
|------|--------|
| Dataset | OWID CO₂ dataset, filtered to sovereign nations from 1990 onwards |
| Countries | {countries_row} |
| Feature Engineering | Lag features (1–3 yrs), 5-yr rolling mean, YoY % change, GHG intensity |
| Train / Test Split | Temporal — train 1990–2018, test 2019 onward |
| Models | Naive Baseline · Linear Regression · Random Forest · ETS(A,Ad,N) |
| Forecasting | Holt's Damped Trend ETS(A,Ad,N) trained on 1990–2018, forecast to 2043 with 95% CI |
| Scenarios | BAU · Moderate (−2%/yr) · Aggressive (−5%/yr) from 2025 |

---

### Data Sources

| Dataset | URL |
|---------|-----|
| OWID CO₂ and GHG Emissions | https://github.com/owid/co2-data |
| Climate Watch Historical Emissions | https://climatewatchdata.org |

---

*Sauparna Sarkar*
""")

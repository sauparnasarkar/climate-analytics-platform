# GHG Emissions Trend Analysis and Forecasting — Project Specification

**Specification · Aug 2026 · v59**

---

## 1. Project Overview

### Goal

Build an end-to-end analytical project that ingests open Greenhouse Gas (GHG) emissions datasets, performs exploratory data analysis, trains forecasting models to project future emissions, and assembles findings into a well-documented Jupyter Notebook and an optional interactive Streamlit dashboard.

> **Scope note:** This project deliberately focuses on classical machine learning and time-series methods — specifically regression models and Holt's Damped Trend (ETS) forecasting. These approaches are well-suited to structured tabular data and annual time-series with a limited number of data points.

### Core Deliverables

| Deliverable | Required? |
|-------------|-----------|
| Jupyter Notebook (fully documented with markdown cells) | Yes |
| Final presentation (1 hour) | Yes |
| Streamlit interactive dashboard | Stretch goal only |

> This table is the complete list of the notebook project's deliverables. A separate FastAPI + React
> stack also exists in this repo — see §5 for that addendum. It is not part of this table.

### Datasets

| Dataset | Source | Format |
|---------|--------|--------|
| OWID CO₂ and GHG Emissions | github.com/owid/co2-data | CSV |
| Climate Watch Historical Emissions | climatewatchdata.org | CSV |

### Countries of Focus

**China · USA · India · Russia · Japan · Germany · Brazil · United Kingdom · South Africa · Australia**

These represent a mix of major emitters, economies at different stages of development, and countries with documented emissions reduction trajectories (e.g. UK, Germany).

> These 10 remain the required baseline — nothing in §§1–2 changes.
> Separately, the reference implementation (notebooks + `app.py` + the §5
> addendum) has since expanded per-country training/evaluation to a data-driven ~40-country
> set alongside these 10, computed in Week 1 §1.2 and persisted to
> `data/selected_countries.json`. See §5.6.

### Tools and Libraries

| Tool / Library | Purpose |
|----------------|---------|
| Python 3.x, Jupyter Notebook | Primary development environment |
| Pandas, NumPy | Data loading, cleaning, feature engineering |
| Matplotlib, Plotly Express | Visualisation (static and interactive) |
| Scikit-learn | Linear Regression, Random Forest (Week 3) |
| Statsmodels — ExponentialSmoothing | ETS(A,Ad,N) Holt Damped Trend forecasting (Week 4) |
| Streamlit | Interactive dashboard (Week 6 stretch goal only) |
| GitHub | Version control — commit at end of every week |

---

## 2. Weekly Breakdown

### Week 1: Data Acquisition, Exploration and Understanding

*Learning Objective: Understand the structure and content of GHG datasets and produce a clean, profiled dataset ready for analysis.*

**1.1 Data Loading**
- Download the OWID CO₂ dataset from GitHub (owid/co2-data) as a CSV file
- Load into a Pandas DataFrame and display the first 10 rows, column names, data types, and shape
- Write a markdown cell explaining what each key column represents: `co2`, `co2_per_capita`, `methane`, `nitrous_oxide`, `total_ghg`, `year`, `country`

**1.2 Data Profiling**
- Report the number of null values per column as a percentage of total rows
- Identify which countries and years have the most complete data coverage
- Filter dataset to retain only rows where `year ≥ 1990` and `iso_code` is non-null (the
  operative sovereignty filter as of §6.1 — cross-checked at runtime against `NON_SOVEREIGN`,
  a hand-maintained list kept as an audit record, not the primary filter)
- Document filtering decisions in a markdown cell with justification

**1.3 Exploratory Data Analysis (EDA)**
- Plot a line chart of global CO₂ emissions from 1990 to the latest year available
- Plot a multi-line chart comparing CO₂ emission trends for the top 5 emitting countries: China, USA, India, Russia, Japan
- Plot a stacked bar or area chart showing share of total global GHG by gas type (CO₂, CH₄, N₂O) per decade: 1990s, 2000s, 2010s, 2020s
- Write a 3–5 sentence summary of key patterns observed in each chart

**1.4 Notebook Standards (apply from Week 1 onward)**
- Every code cell must be preceded by a markdown cell explaining what the code does and why
- All charts must have titles, axis labels, and legends
- All variable names must be descriptive (no single-letter names except loop counters)
- Commit notebook to GitHub at end of every week

**Week 1 Checkpoint:** Loaded and profiled dataset demonstrated in notebook · Three completed EDA charts with written observations · GitHub repository set up with first commit

---

### Week 2: Feature Engineering

*Learning Objective: Transform raw emissions data into a structured, model-ready feature set that captures temporal patterns and relationships between variables.*

**2.1 Time-Based Features**
- Add a `decade` column derived from the `year` column (e.g. 1990 → 1990s)
- Add a `years_since_1990` column as a simple numeric time index for regression modelling
- For each country, compute a `co2_5yr_rolling_mean` column using a 5-year rolling average on annual CO₂ values

**2.2 Lag Features**
- For each country, create `co2_lag1` (previous year CO₂), `co2_lag2`, and `co2_lag3` columns
- Write a markdown cell explaining what lag features are and why they are useful for time-series prediction

**2.3 Per-Capita and Intensity Features**
- Verify `co2_per_capita` is correctly computed by cross-checking against `co2` and `population` for at least 3 countries and 3 years
- Create a `ghg_intensity` column defined as `total_ghg / gdp * 1e9` where both columns are available — `total_ghg` is in MtCO₂e (1 Mt = 1e9 kg), so this expresses intensity in **kg CO₂e per $ of GDP**, a standard, comparable unit (the unscaled ratio is ~1e-9 and rounds to 0.00 at any sane display precision)
- Note countries and years where `ghg_intensity` cannot be computed due to missing GDP data

**2.4 Growth Rate Features**
- Compute annual `co2_yoy_change` (year-on-year absolute change) and `co2_yoy_pct_change` for each country
- Identify and list the top 5 countries with the highest average annual CO₂ growth rate since 1990
- Identify and list the top 5 countries with the largest CO₂ reductions since 1990

**2.5 Final Feature Dataset**

Produce a clean modelling DataFrame for the 10 project countries. Required columns:

`country · year · co2 · co2_per_capita · co2_5yr_rolling_mean · co2_lag1 · co2_lag2 · co2_lag3 · co2_yoy_pct_change · ghg_intensity (kg CO₂e/$ GDP, where available)`

- Save as `ghg_features.csv` and commit to GitHub

**Week 2 Checkpoint:** Demonstrate the feature DataFrame with all engineered columns · Walk through the rolling mean and lag feature logic · Show the top 5 growth and top 5 reduction countries

---

### Week 3: Baseline ML Models — Regression

*Learning Objective: Train, evaluate, and compare supervised regression models to predict future CO₂ emissions; understand model evaluation metrics.*

**3.1 Problem Framing**
- Write a markdown cell clearly stating the prediction task: *Given features X for country C in year Y, predict CO₂ emissions for year Y+1*
- Identify the target variable — `target_co2_next` (`co2` shifted forward one year per country, per §6.1) — and input features from the Week 2 feature set. The target is deliberately *not* same-year `co2`: one of the Week 2 features (`co2_yoy_pct_change`) is a same-row function of `co2` itself, so pairing it with a same-year target would leak the answer into a feature
- Note on training strategy: three models are trained this week using two approaches — Linear Regression is trained per country (~25 rows each, adequate for a 6-feature linear model); two Random Forest variants are trained: one per country (~25 rows, §3.5, intentionally included to demonstrate overfitting on small data) and one pooled across all 10 countries (~250 rows, §3.6, the production approach); all models are evaluated per country on the 2019-onward test set for direct comparison
- Explain the choice of a supervised regression approach in a markdown cell

**3.2 Train-Test Split**
- For each of the 10 countries, use years **1990–2018** for training and **2019 onward** for testing
- The 2019-onward test window (2019–2023 when this was specified; 2019–2024 on the Dec 2026 data) is deliberately chosen to include the COVID-19 pandemic emissions dip (2020) and subsequent recovery
- Do NOT use random splitting — explain in a markdown cell why temporal splitting is essential for time-series data
- Report the number of training and test samples per country

**3.3 Naive Baseline Model**
- Implement a naive baseline: predict next year CO₂ = current year CO₂ (no-change model,
  i.e. predict `target_co2_next` using the row's own `co2`)
- Compute MAE and RMSE for the baseline on the test set for each country
- Plot actual vs predicted values for the baseline for 3 countries

**3.4 Linear Regression**
- Train a Linear Regression model using scikit-learn on the training set for each of the 10 countries
- Compute MAE and RMSE on the test set
- Plot regression line alongside actual test values for 3 countries
- Print model coefficients and write a markdown cell interpreting which features most influence predictions

**3.5 Random Forest Regressor — Per Country**

Train a separate `RandomForestRegressor(n_estimators=100, random_state=42)` for each of the 10 countries using only that country's ~25 training rows and `FEATURES` (no `country_encoded`). Evaluate per country on the 2019-onward test set. Store results in `rf_pc_results` and `rf_pc_preds` dictionaries. Display the results table.

> **Pedagogical intent:** This section is intentionally included to demonstrate the consequences of training a 100-tree ensemble on insufficient data. Compare these results against §3.6 (pooled RF) in the §3.7 comparison table to make the case for pooling.

**3.6 Random Forest Regressor — Pooled**

> **v4 change:** RF production training strategy is pooled (all 10 countries, ~250 rows), not per-country. Rationale: ~25 rows per country is insufficient for reliable RF; pooling provides adequate training data. `country_encoded` added as RF feature. Mandatory limitations cell added before this section.

- **Pooled Training Approach:** With only ~25 rows per country (years 1990–2018 after dropna), training Random Forest per country risks severe overfitting and produces unreliable feature importance scores. Instead, train a **single** Random Forest Regressor (`n_estimators=100`, `random_state=42`) on a pooled dataset covering all 10 countries. Implementation notes:
  - Fit a `LabelEncoder` on the full `COUNTRIES` constant to create `country_encoded`; add this column to `train` and `test` using `.loc[:, 'country_encoded']` (CoW-safe). Do **not** refit the encoder on test data — refitting on a single-country slice always returns 0 and silently corrupts evaluation.
  - Do **not** extend the shared `FEATURES` constant — it is also used by the per-country Linear Regression, which has no `country_encoded` column. Instead define `RF_FEATURES = FEATURES + ['country_encoded']` and use it exclusively for the pooled RF.
  - **Extended training data (v7):** Load raw `owid-co2-data.csv` back to `year >= 1975` inline in §3.6 and compute features on the fly to build `_train_ext` (years 1979–2018, ~40 rows/country, ~400 rows total). Train on `_train_ext[RF_FEATURES]`. LR and ETS are unaffected — they continue to use `train` (from `ghg_features.csv`, year ≥ 1990) and `df_filtered` respectively. *Rationale: full-notebook experiment (`experiment/1980-start` branch) showed RF Pooled MAE improves for all 10 countries with extended data; LR and ETS worsen for most due to pre-1990 structural breaks (German reunification, Soviet collapse).*
- Evaluate the pooled RF model per country: for each country filter `test` to that country's rows (`test_c`), pass `test_c[RF_FEATURES]` to the fitted model (using the pre-computed `country_encoded` values from the same encoder), then compute MAE and RMSE against `test_c[TARGET]`; results are directly comparable to the per-country Linear Regression evaluation
- Plot feature importance from the pooled RF model as a horizontal bar chart (one chart for the single pooled model, not per country); write a markdown cell interpreting which features drive cross-country emissions predictions
- **Mandatory limitations cell:** Include a notebook cell immediately before the RF training code that explains (1) why ~25 rows per country is insufficient for per-country RF (overfitting, unstable bootstrap samples, unreliable feature importance), (2) what pooling achieves and its trade-offs (learns cross-country patterns but cannot capture purely country-specific dynamics), and (3) the key teaching point that model complexity must match data availability — simple models trained on small data often outperform complex models that lack sufficient training examples

**3.7 Model Comparison Table**

Produce a results table with columns:

`Country · Baseline MAE · LR MAE · RF-PC MAE · RF MAE · Baseline RMSE · LR RMSE · RF-PC RMSE · RF RMSE · Best Model`

*Note: LR = per-country Linear Regression; RF-PC = Random Forest trained per country (~25 rows); RF = single pooled Random Forest (~250 rows). Best Model is selected by lowest MAE across all four models (Baseline, LR, RF-PC, RF).*

- Write a 3–5 sentence conclusion interpreting the results; compare all four models; note that RF-PC vs RF directly illustrates the impact of training data size on ensemble methods

**3.8 Regression Model Forecasts to 2043**

Extend the trained **RF Pooled** model beyond the test set (2019 onward) using **recursive (iterative) forecasting**: predict one year at a time, feed each prediction back as the next step's lag feature, and repeat to 2043.

Implementation notes:
- Use the same `build_forecast_features(history, yr)` helper that assembles one `FEATURES` row from a running `history` dict `{year: co2}`
- At each step append the prediction to `history` before computing the next row
- Use `RF_FEATURES = FEATURES + ['country_encoded']` with the pre-fitted `LabelEncoder`
- Plot results in a 5×2 subplot grid (matching §4.3 layout): train actuals (blue), holdout actuals (orange), RF forecast (purple)

> **Why RF, not LR?** LR can predict negative CO₂ values for countries with declining trends (UK, Germany, Japan). Negative lag values feed back into subsequent predictions and cause rapid divergence. RF cannot extrapolate below its training range, so its recursive predictions stay bounded — making it far more stable at long horizons despite LR's superior 5-year holdout performance.

**Week 3 Checkpoint:** Demonstrate train-test split logic and explain why temporal splitting was used · Walk through the model comparison table and interpret at least one country result · Show the feature importance chart · Show the §3.8 recursive RF forecast plot and explain why LR is unsuitable for long-horizon recursive prediction

---

### Week 4: Time-Series Forecasting with ETS(A,Ad,N) — Holt's Damped Trend

*Learning Objective: Apply ETS(A,Ad,N) to generate multi-year emissions forecasts with confidence intervals; understand why a damped trend model is well-suited to long-range annual emissions data.*

> **v3 change:** ARIMA replaced by ETS(A,Ad,N). Rationale: the damping parameter prevents unbounded trend extrapolation over a 20-year horizon, which is more realistic for emissions data — particularly for countries with documented slowdowns (UK, Germany). The implementation is also simpler, requiring no stationarity testing or order selection.

**4.1 Concept Introduction**

Write a markdown cell explaining the ETS (Error, Trend, Seasonality) state space framework:

- **E (Error):** additive — the model's residuals are added to the state
- **T (Trend):** additive damped — the trend decays toward zero over the forecast horizon via a damping parameter φ (0 < φ < 1)
- **S (Seasonality):** none — annual data has no within-year seasonal cycle

Explain why ETS(A,Ad,N) is appropriate for annual emissions data:
- No within-year seasonality to model
- Damped trend prevents unbounded long-range projections
- Works reliably with ~30 data points — fewer free parameters than alternatives
- Physically sensible: emissions trajectories tend to slow, plateau, or gradually reverse

**4.2 Model Fitting**

For each of the 10 countries, fit on the 1990–2018 training series:

```python
from statsmodels.tsa.holtwinters import ExponentialSmoothing

model = ExponentialSmoothing(
    train_co2,
    trend='add',
    damped_trend=True,
    seasonal=None
)
fit = model.fit(optimized=True)
```

Print the fitted smoothing level (α), smoothing trend (β\*), and damping (φ) parameters for at least 3 countries. Write a markdown cell interpreting what a high vs low φ value implies for that country's emissions trajectory.

**4.3 Forecasting to 2043**
- Generate out-of-sample forecasts from **2024 to 2043** (20 years beyond the test period) for each of the 10 countries
- Include 95% confidence intervals using `fit.forecast()` or `fit.get_forecast()`
- Produce a forecast plot per country showing: historical actuals (1990–2018), fitted values, holdout actuals (2019 onward) overlaid, out-of-sample forecast to 2043 with CI shading
- Use distinct colours for actuals, fitted, holdout, and forecast

**4.4 Trend Interpretation**
- For at least 3 countries, write a markdown cell interpreting the forecast trend
- Discuss whether the damped projection aligns with known real-world context (e.g. UK carbon legislation, India's growth trajectory, China's peak-emissions target)
- Comment on whether the CI widens significantly over the 20-year horizon and what that implies

**4.5 Forecast Summary Table**

Produce a summary table with columns:

`Country · 2030 Forecast (MtCO₂) · 2035 Forecast · 2040 Forecast · 2020 Actual · % Change 2020 → 2040`

**4.6 Model Validation**
- Compute MAE and RMSE of ETS forecasts against the 2019-onward holdout values for each country
- Add ETS MAE and ETS RMSE to the model comparison table from Week 3, creating a consolidated five-model table:

**Naive Baseline · Linear Regression · RF Per-Country · RF Pooled · ETS(A,Ad,N)**

- Write a 3–5 sentence conclusion comparing model performance across the five approaches

**Week 4 Checkpoint:** Show fitted α, β\*, φ parameters for 3 countries and interpret the damping values · Show forecast plots for at least 3 countries with holdout overlay · Walk through the forecast summary table · Present the consolidated five-model comparison table

---

### Week 5: Scenario Analysis *(Optional — Complete Only if Time Permits)*

*Proceed to Week 5 only if Weeks 3 and 4 are fully complete, documented, and committed to GitHub. If time is limited, skip directly to Week 6.*

*Learning Objective: Build a what-if scenario module to simulate the emissions impact of policy interventions; develop skills in parameterised analysis and result interpretation.*

**5.1 Scenario Design**

- **Scenario A – Business as Usual (BAU):** No policy change; use the ETS(A,Ad,N) model of Week 4 **refitted on all observed years (1990–2024)** as the baseline — a second fit, not Week 4's export (Week 4's fit stops at 2018 so that 2019 onward can be held out; see §6.2)
- **Scenario B – Moderate Mitigation:** Apply a linear annual reduction rate of 2% per year to the BAU forecast starting from 2025
- **Scenario C – Aggressive Mitigation:** Apply a linear annual reduction rate of 5% per year to the BAU forecast starting from 2025

Write a markdown cell explaining the basis and limitations of each scenario; note these are illustrative, not scientifically calibrated.

**5.2 Scenario Calculation**
- For each of the 10 countries and each scenario, compute projected annual CO₂ values from 2025 to 2040
- Store results in a tidy DataFrame with columns: `country · year · scenario · co2_projected`
- Save as `scenario_projections.csv` and commit to GitHub

**5.3 Scenario Visualisations**
- For each of the 10 countries, produce a single line chart overlaying all 3 scenarios from 2020 to 2040 with historical actuals from 1990 to 2024 as a grey reference line
- Colours: blue for BAU, orange for Moderate, green for Aggressive
- Add a horizontal reference line indicating the country's 1990 emissions level as a policy benchmark
- Produce one global aggregate chart showing the sum of all 10 countries' projections under each scenario

**5.4 Impact Summary**
- For each country and scenario, compute total cumulative CO₂ emissions from 2025 to 2040
- Produce a grouped bar chart comparing cumulative emissions per country across the 3 scenarios
- Write a 3–5 sentence interpretation: which countries benefit most from aggressive mitigation?

**Week 5 Checkpoint:** Walk through the scenario DataFrame and explain the calculation logic · Show the per-country overlay charts and global aggregate chart · Present the cumulative emissions grouped bar chart with written interpretation

---

### Week 6: Notebook Finalisation and Optional Streamlit Dashboard

*Learning Objective: Finalise the notebook to professional documentation standards; optionally assemble analytical outputs into an interactive Streamlit dashboard.*

**6.1 Notebook Finalisation**
- Ensure every section from Weeks 1–4 (and Week 5 if completed) has a clear markdown introduction and written summary conclusion
- Add a Table of Contents cell at the top of the notebook with links to each section
- Ensure all charts have consistent colour schemes, font sizes, and labelling style throughout
- Remove all debugging print statements and dead code cells

**6.2 Streamlit App *(Stretch Goal)***

*Attempt only if Weeks 3–4 are complete and time remains. Notebook quality takes priority.*

Sections to include:
- **Overview:** title, project description, headline KPIs (total global CO₂ latest year, % change since 1990, number of countries analysed)
- **Historical Trends:** multi-line chart for user-selected countries; stacked area chart of GHG by gas type
- **Country Profile:** select a country to show emissions trend, per-capita trend, YoY change chart, key stats table
- **Forecasts:** select a country to show ETS(A,Ad,N) forecast chart to 2040 with CI and forecast summary table
- **Scenario Comparison** (if Week 5 complete): overlay chart of 3 scenarios and cumulative emissions bar chart
- **About:** data sources, methodology summary, attribution

> **Note:** `app.py` also has a further "Data Explorer" page beyond this list — an
> addition, not a required §6.2 section (see §5.5).

**6.3 Interactivity Requirements (if building Streamlit app)**
- At minimum: one `st.selectbox` for country selection, one `st.multiselect` for gas type, one `st.radio` for scenario selection
- All charts must use Plotly Express (not static Matplotlib)
- App must run without errors with `streamlit run app.py` on a fresh environment

**6.4 GitHub Repository Requirements (by end of Week 6)**

| File / Folder | Contents |
|---------------|----------|
| `notebook/week1_eda.ipynb` … `notebook/week5_scenarios.ipynb` | Complete Jupyter Notebooks, one per week (v8: split from the original single combined notebook) |
| `notebook/constants.py` | Shared constants imported by every week notebook |
| `app.py` | Streamlit application (if built) |
| `data/` | Downloaded CSV datasets |
| `requirements.txt` | All Python dependencies with version numbers |
| `README.md` | Project description, setup instructions, data sources |

**Week 6 Checkpoint:** Walk through the finalised notebook — all sections, charts, and written summaries · Live demo of Streamlit app if completed · Review GitHub repository structure and README

---

### Week 7: Final Presentation

*Learning Objective: Deliver a structured presentation demonstrating the full analytical workflow and consolidated findings.*

**Format**
- Duration: 1 hour
- Format: Slides with live notebook walkthrough

**Content to Cover**
- Project objective and dataset overview
- EDA key findings (Week 1)
- Feature engineering decisions (Week 2)
- Model comparison results — Naive Baseline · Linear Regression · RF Per-Country · RF Pooled · ETS(A,Ad,N) (Weeks 3–4)
- ETS forecast plots and summary table (Week 4)
- Scenario analysis findings (Week 5, if completed)
- Key takeaways and limitations

**Final Submission Checklist**
- [ ] Jupyter Notebook: fully documented, all cells run cleanly from top to bottom
- [ ] Streamlit app (if built): runs without errors, `requirements.txt` complete
- [ ] GitHub repository: all files committed, README complete, link shared before the session
- [ ] Presentation slides: shared before the session
- [ ] Project report: submitted in the required report format

---

## 3. Pre-Read Resource List

### Tier 1 — Must Read Before Starting

| Resource | Est. Time |
|----------|-----------|
| Kaggle: Intro to Machine Learning — kaggle.com/learn/intro-to-machine-learning | ~3 hrs |
| Dataquest: Pandas Time Series Tutorial — dataquest.io/blog/tutorial-time-series-analysis-with-pandas | ~1.5 hrs |
| Scikit-learn Beginner Tutorial — scikit-learn.org/stable/tutorial/basic/tutorial.html | ~1 hr |
| Statsmodels Exponential Smoothing docs — statsmodels.org/stable/tsa.html#exponential-smoothing | Reference (Week 4) |

### Tier 2 — Pick Up During Project as Needed

- Hyndman & Athanasopoulos, *Forecasting: Principles and Practice* Ch 7–8 (ETS models) — otexts.com/fpp3/ets.html
- Plotly Express documentation — plotly.com/python/plotly-express (Week 6)
- Streamlit Get Started tutorial — docs.streamlit.io/get-started (Week 6, if attempting Streamlit)
- W3Schools Python Machine Learning — w3schools.com/python/python_ml_getting_started.asp

### Domain Reference

- Our World in Data: CO₂ and GHG Emissions — ourworldindata.org/co2-and-greenhouse-gas-emissions
- Machine Learning for Climate Change — Rolnick et al. (2022), arXiv:1906.05433
- IPCC AR6 Summary for Policymakers — ipcc.ch/report/ar6/wg1

---

## 4. Version History

| Version | Date | Change |
|---------|------|--------|
| v1 | Jun 2026 | Initial scope document |
| v2 | Jun 2026 | Train/test split rationale added; Week 5 marked optional; Streamlit marked stretch goal |
| v3 | Jun 2026 | Week 4 forecasting model changed from ARIMA(1,1,1) to ETS(A,Ad,N) Holt Damped Trend. Rationale: damped trend prevents unbounded long-range extrapolation and better captures emissions slowdowns. Pre-read updated to FPP3 Ch 7–8 (ETS) in place of ARIMA tutorial. |
| v4 | Jun 2026 | Week 3 Random Forest training strategy changed from per-country to pooled (all 10 countries, ~250 rows). Rationale: ~25 rows per country is insufficient for reliable RF; pooling provides adequate training data. `country_encoded` added as RF feature. Mandatory limitations markdown cell added to §3.6. Model comparison table updated to note LR is per-country and RF is pooled. |
| v5 | Jun 2026 | Added §3.5 RF Per-Country as an intentional pedagogical comparison step. Renumbered previous §3.5 (RF Pooled) → §3.6, §3.6 (Comparison) → §3.7. Comparison table expanded to 4 models (Baseline, LR, RF-PC, RF Pooled); §4.6 extended to 5-model table when ETS is added. |
| v6 | Jul 2026 | Added §3.8 RF Pooled Recursive Forecasts to 2043. LR excluded from recursive forecasting due to numerical instability (negative lag feedback causes divergence on declining-trend countries). RF is naturally bounded by training range and stable at long horizons. |
| v7 | Jul 2026 | RF Pooled (§3.6) now trains on extended 1975+ dataset (~400 rows, 1979–2018) built inline from raw OWID data, up from ~250 rows (1994–2018). LR and ETS training windows unchanged. Validated via `experiment/1980-start` branch. |
| v8 | Jul 2026 | Notebook split from a single `notebook/ghg_analysis.ipynb` into one notebook per week (`week1_eda.ipynb` … `week5_scenarios.ipynb`), each runnable independently. Shared constants (`COUNTRIES`, `NON_SOVEREIGN`, `FEATURES`, `TARGET`, `TRAIN_CUTOFF`, `FORECAST_END`) extracted into `notebook/constants.py`. New intermediate artifacts `data/ghg_filtered.csv` (Week 1 output) and `data/model_comparison_regression.csv` (Week 3's 4-model table, extended with ETS in Week 4) persist hand-offs that were previously in-memory only. Original combined notebook kept as an inert backup at `notebook/archive/ghg_analysis_combined.ipynb`. |
| v9 | Jul 2026 | Added §5, documenting the `api/` (FastAPI) + `climate-dashboard-react/` (React) reference architecture. This is an **addendum, not a scope change** — §5 is separate from the notebook curriculum (§§1–2 are unchanged); it exists here so the further work on this repo is specified somewhere, clearly separated from the notebooks. |
| v10 | Jul 2026 | Added §5.5, documenting a new "Data Explorer" page (`app.py`, `api/`, `climate-dashboard-react/`) browsing the full ~220-country Week 1 output (`data/ghg_filtered.csv`) instead of the 10-focus-country dataset every other page uses — another addition (§6.2 cross-references it). Required two `syena-design-system` additions: a new `RangeSlider` component (dual-thumb year-range filter) and type-to-search added to the existing `MultiSelect` (on by default for all consumers, not just this page). |
| v11 | Jul 2026 | Added §5.6, documenting the expansion of per-country training/evaluation to a data-driven ~40-country set (`get_expanded_countries()` / `load_expanded_countries()`, computed in Week 1 §1.2, persisted to `data/selected_countries.json`) alongside the original 10 (`FEATURED_COUNTRIES`, still the default/narrative selection) — not a requirement change (§1's "Countries of Focus" cross-references it). `syena-design-system`'s `Select` gained the same type-to-search pattern §5.5 gave `MultiSelect`; `MultiSelect` gained a `maxSelected` cap. |
| v12 | Jul 2026 | Added §5.7, restructuring the Overview page into three simultaneous tiers (All Countries / Expanded / Selected) in place of §5.6's `scope=featured\|expanded` toggle. Mirrors `NON_SOVEREIGN` from `notebook/constants.py` into `api/constants.py`/`app.py` for the new unfiltered "All Countries" tier. |
| v13 | Jul 2026 | Added §5.8, consolidating a full UX review into bug fixes (Forecast Summary scope, GHG Composition following selection, Data Explorer "Invalid Number", CI band opacity), a standardized green/crimson decrease/increase color convention, a Scenario Comparison redesign (treemap + three-panel comparison), a world map choropleth on Overview, and a sidebar Exploration/Projection regrouping. React-only (`climate-dashboard-react` + `api/`) — Streamlit untouched. Required four `syena-design-system` prerequisite PRs (`KpiStat`, `MultiSelect`, `SidebarNav`, `Chart`), all merged. Shipped; world map needs a production CSP update (`connect-src` allowing `cdn.plot.ly`) outside either repo. |
| v14 | Jul 2026 | Added §5.9, a follow-up review found after §5.8 shipped and was checked live: Overview's map+tier-table layout redone as a 2/3 map + 1/3 KPI summary row (map-as-hero); two real world-map bugs fixed (hover showed the log10-transformed value, not real MtCO₂; colorbar was taller than the map, worse on mobile); Scenario Comparison's treemap redesigned from a fixed BAU-vs-Aggressive-only, green-only color scale to a BAU/Moderate/Aggressive-selectable green/red indicator; the "projection" chart palette's contrast fixed; the original grouped bar chart (superseded by the treemap/3-panel views) dropped, its `DataTable` kept standalone. React-only. Required one `syena-design-system` PR (`Chart` choropleth hover/colorbar fix). |
| v15 | Jul 2026 | Documented §5.9's post-ship follow-up: two more rounds of KPI-panel/typography polish (icon repositioned + recolored, several font-size bumps); two real chart bugs found and fixed in `Chart.tsx` — a mobile-only legend rendering as a bare scrollbar over the plot (fixed height allocation didn't grow with wrapped rows), and a diverging colorscale silently auto-ranging away from a true zero midpoint on skewed data (the actual root cause of the treemap showing backwards red/green, confirmed against real API data before fixing); and a treemap hover enhancement showing both the tile-size and tile-color metrics instead of just size. Required three more `syena-design-system` PRs. |
| v16 | Jul 2026 | Added §6, a **curriculum correction**, not an addition: Week 3's regression `TARGET` was same-year `co2` while `FEATURES` included a same-row function of it (`co2_yoy_pct_change`) — genuine target leakage, found by comparing against an independent implementation and confirmed algebraically. Fixed by reframing to a next-year target (`target_co2_next`), which also required restructuring §3.8's recursive forecaster (it was already forced to approximate around the same leak) and fixing an incidental rolling-mean off-by-one uncovered along the way. Separately, Week 1's `NON_SOVEREIGN` sovereignty filter was missing two null-`iso_code` entities (`Kosovo`, bare `Ryukyu Islands`) — switched to `iso_code.notna()` as the operative filter (220→218 sovereign countries), with the same fix applied to `api/data_loaders.py` and `app.py`'s independently-hand-mirrored copies of the same filter. §3.1's curriculum text already said "year Y+1" before this fix — the implementation is what changed to match it, not the spec. |
| v17 | Jul 2026 | Added §5.10: two genuine interaction "traps" (treemap tap-to-drill with no way back; world map pinch/scroll-zoom with no reset), iPad layout (tiny map, dead space, from a stretched grid row + width-only resize logic + a breakpoint that trips at neither reported iPad orientation), three PWA gaps (iOS install not launching standalone, no safe-area handling, stale "10 major countries" copy), and eight accessibility findings (reduced-motion ignored, animated numbers exposed to screen readers, silent route changes, undersized touch targets, color-only good/bad delta, low card-border contrast, sidebar nav items missing real hrefs, no skip link, skipped/back-jumping heading order). Every finding independently re-verified against current source before planning; four corrections made along the way (`SidebarNav`'s href fix needs no `syena-design-system` change; one treemap caller not two; 1400px breakpoint not the originally-suggested 1200px, which wouldn't have fixed iPad landscape; `height={420}` dead code confirmed real in production). |
| v18 | Jul 2026 | Added §5.11: generalizes §5.10's hand-rolled scenario-treemap expand/restore control into a reusable `expandable` prop on `syena-design-system`'s `ChartCard` itself, then applies it to every other non-full-width chart across the app (Scenario Comparison's 3 comparison panels, Country Profile's 2 grid charts, Overview's world map) instead of leaving the pattern duplicated per page. Live verification surfaced and fixed a real z-index bug (expanded overlay rendering behind the sidebar nav); Copilot's review of the `syena-design-system` PR added modal accessibility semantics (dialog role, focus trap, Escape-to-close), reviewed and verified before shipping. |
| v19 | Jul 2026 | §5.11 follow-up: two real bugs found on the user's own iPhone shortly after §5.11 shipped — in landscape, an expanded chart didn't reliably cover the full viewport and couldn't be scrolled to reveal the rest, and the treemap's own tapped-tile detail box bled through a different chart's expanded overlay. Root cause was the overlay's viewport-offset-based sizing and unlocked background scroll on iOS Safari; fixed with `inset: 0` sizing plus a proper `position: fixed`-based scroll lock (bare `overflow: hidden` doesn't hold against iOS Safari's touch scrolling). Confirmed fixed on the reporting device after deploy. |
| v20 | Jul 2026 | Added §5.12: chart palette lacks luminance contrast (mean 3.83:1 vs. an FT reference chart's independently-measured 7.40:1) plus stroke/marker/gridline defaults tuned for a light-background origin, found by comparing against an external reference chart. Every claim independently re-verified against current `syena-design-system` source before planning. Two of the nine replacement palette tokens were reshaped after review found they collided in hue with this dashboard's own sentiment-positive/negative tokens — the exact "reads as good/bad news" risk the original proposal's own constraint was meant to prevent, but hadn't actually been checked against real token values. |
| v21 | Jul 2026 | §5.12 shipped: a design system change (palette + `Chart`/`ChartCard` defaults) and an app change (retiring the now-redundant projection-palette override). Copilot caught a real bug in that PR — `xaxis.showgrid: false` hardcoded regardless of orientation, which would have broken Forecasts' `orientation="h"` feature-importance chart's value-axis gridlines — fixed and re-reviewed clean. Deploy itself surfaced a real process bug, unrelated to the code: the Mac Mini rebuild needs `DEPLOY_BASE_PATH` set at build time, not just serve time, or the built assets 404 under the wrong path. Verified live across all seven pages by reading actual Plotly/DOM state, not just visually; the override's redundancy was confirmed with a live A/B rather than assumed. |
| v22 | Jul 2026 | Added §5.13: a climate-specific theme variant (brand-derived earth-green surfaces, seafoam accent, muted ramp), built and previewed locally on feature branches in both repos per explicit instruction — no PR, no merge, no deploy. Three surface-lightness variants tried live (dark forest-green, light pastel, medium sage); a reproducible AG Grid blank-render issue surfaced on the medium variant, not root-caused before the whole direction was abandoned in favor of keeping the existing navy dark theme. Both branches left parked at the original dark-green variant's contents. |
| v23 | Jul 2026 | Added §5.14 (**Shipped**) and §5.15 (**Shipped**), documentation catch-up for two already-deployed fixes: the BAU-only static legend on Scenario Comparison's three panels (`showLegend={i === 0}`, misaligning all three axes), and the unified-hover tooltip's position/security/transparency work — Plotly's own label box repositioned unpredictably near a chart's edges, replaced with a React tooltip pinned to the chart's middle; Copilot caught a real `innerHTML` injection risk, a `pointer-events`/scroll contradiction, and a stale file-path comment, all fixed; the tooltip's opacity was tuned twice (0.85, then 0.65) after live verification showed 0.85 still read as opaque. Added §5.16, now the service-worker static-asset fallback fix (the presentation link it came from has been removed). |
| v24 | Jul 2026 | §5.16 shipped; its presentation link has since been removed and the section keeps the general fix: the service worker's navigation fallback no longer intercepts links to static files, with or without a query string. |
| v25 | Aug 2026 | Added §5.17 (**Shipped**): the Overview world map animates through 1990–2024, synced with the KPI/tier numbers. Three PRs — a design system change (`Chart` `colorRange`/`animationFrame`/no-data trace, `Slider` keyboard nav, `useReducedMotion`), an app change (`/overview/world-map-series`, `co2_by_year`; Overview page wiring) — each reviewed via the `copilot-review-loop` skill's review caught two real issues (a `colorRange` zmin/null footgun, a no-data trace only provisioned when the *initial* frame had nulls), both fixed and re-verified live before a clean re-review came back clean. Two corrections to the original draft found by checking the real data before implementing: 9 no-data countries, not 6 (three microstates report zero data for the *entire* range, not an early-1990s gap); Antarctica's literal `0.0` CO₂ required excluding exact zero from `value_range`'s floor (log10(0) is undefined). Verified live pre- and post-deploy: zoom held across a full animation run, `world-map-series` fetched exactly once regardless of selection changes, no-data countries render correctly. |
| v26 | Aug 2026 | §5.17 follow-up (an app change, **Shipped**): autoplay now steps by decade (1990, 2000, 2010, 2020, 2024) instead of year by year, prompted by feedback that year-over-year change was too gradual to notice live — manual scrubbing is unaffected, still any year in range. Fixed a genuine one-tick lag surfaced while implementing this (Play/Pause only updated one dwell period after the animation actually finished, invisible at 35 fast ticks but obvious at 5 slower ones). Copilot review clean. Verified live pre- and post-deploy. |
| v27 | Aug 2026 | §5.17 second follow-up (an app change, **Shipped**, same day as v26): split the KPI count-up duration (1200ms) from the autoplay dwell interval (4200ms) — previously the same 1800ms constant, so the count-up was still easing when the next decade jump fired. The ~3s gap between them is now genuine settled, readable time per stop. No Copilot review requested for this one, per explicit instruction. Verified live across multiple real decade stops. |
| v28 | Aug 2026 | §5.17 third follow-up (same day): `ANIMATION_STOP_MS` tuned down from 4200ms to 2400ms after live feedback that the resulting ~3s settled hold read as too long a pause — `KPI_COUNT_UP_MS` unchanged at 1200ms, leaving a ~1.2s settled window per stop. Committed and pushed directly to `main` per explicit instruction (no feature branch/PR/review for this one). Verified live. |
| v29 | Aug 2026 | §5.17 fourth follow-up (same day): autoplay now steps every 5 years (`STEP_YEARS = 5` in `useYearAnimation`, renamed `computeDecadeStops` → `computeAutoplayStops`) instead of every 10; the KPI tier numbers (Countries/CO₂/% Change) no longer count up at all — they snap directly to the new value each tick, since a 1200ms-interval animation was either lagging behind the map or still easing when the next tick fired. `KPI_COUNT_UP_MS` removed; `ANIMATION_STOP_MS` set to 1200ms. `CountUpText` itself is untouched and still used for the two KpiStat cards (Fastest Growth/Largest Reduction), which count up once on load and aren't tied to the year animation. Committed and pushed directly to `main` per explicit instruction. Verified live. |
| v30 | Aug 2026 | §5.17 fifth follow-up: `MAGNITUDE_SCALE` widened from a 3-stop cream/orange/deep-red interpolation to ColorBrewer's YlOrRd 9-stop sequential palette (pale yellow → orange → deep maroon), after live feedback that the 1990-vs-2024 difference wasn't visually clear enough — `colorRange` itself stays the true global min/max (SPEC.md §5.17.2, unchanged, must not be narrowed/widened or the per-frame color re-normalization problem it exists to prevent would return); only the color resolution across that fixed range increased. Verified live pre- and post-deploy comparing 1991 directly against 2020/2024. |
| v31 | Aug 2026 | §5.17 sixth follow-up: `syena-design-system` Slider gained `showRangeLabels` (min/max at the track's ends) and `showThumbValue` (a floating label tracking the thumb live) — a design system change, an app change wiring them into the Overview year slider, both reviewed via `copilot-review-loop` (both clean, no findings) and merged. A same-turn follow-up removed the slider's old static "Year ... 2024" value label (`showValue={false}`), now redundant once the moving label shows the same number in context. Verified live pre- and post-deploy: no clipping at either range extreme, no layout clash with the Play button, console clean. |
| v32 | Aug 2026 | Added §5.18 (**Shipped**): a deterministic, data-derived headline sentence above a compressed tier table on Overview (an app change), plus two independent `syena-design-system` fixes — the Slider thumb raised from 16×16/20×20 to 24×24 to meet WCAG 2.2 §2.5.8, and `Chart`'s no-data choropleth trace given an explicit "No data reported" hover in place of a silent `hoverinfo: 'skip'`. Both PRs reviewed via `copilot-review-loop`; the first came back clean (one cosmetic wording observation confirmed as spec-intentional, not a bug); the second's first review attempt failed at the infrastructure level (runner never acquired) and was re-requested, second attempt clean. Verified live pre- and post-deploy: headline matches the hand-verified default-selection example, disappears at 0 selected countries, compressed table doesn't stretch the hero row past the map's height, slider thumb measures exactly 24×24, no-data hovertemplate confirmed via the live Plotly trace. |
| v33 | Aug 2026 | §5.18 follow-up (an app change, **Shipped**): fixed two issues found in live review of §5.18 — the "Since 1990" eyebrow and the headline sentence itself both stated the timeframe (fixed by dropping the redundant inline "since 1990" from the sentence), and "Expanded (Coverage + ≥100 Mt)" truncated to "Expanded (Cover..." in the compressed table's Tier column (measured 204px needed vs. 133px available), losing the coverage/materiality qualifier that tier's definition rests on — fixed by replacing the shared 4-column table with a full-width tier-name heading per row above a compact 3-column metric strip. Copilot review clean. Verified live via direct DOM measurement (`scrollWidth`/`clientWidth` equality), not just visual inspection. |
| v34 | Aug 2026 | Added §5.18.5 (**Shipped**): decoupled the headline sentence from `selected`/`top_movers` — it silently changed (and could look inconsistent) the moment a user changed the picker, since it sits above the fold, easy to miss re-reading. New `headline_movers` API field: a fixed top 10 sovereign countries by latest-year CO₂, computed from `df_all`/`df_map` (the same selection-invariant universe `world_map` already uses), never `df_selected`; `top_movers` untouched, still backing the below-the-fold Top Movers cards/chart. `buildHeadlineSentence` gained a required `scope` parameter ("Among {scope}, ...") kept out of the pure function for the same reason the "Since 1990" eyebrow already is. The `selected.length > 0` guard on the headline is removed entirely — it now stays visible even at 0 selected countries. Verified against real 2024 data before writing: the true top 10 emitters is not `FEATURED_COUNTRIES` — the United Kingdom drops out of the headline entirely, Germany becomes the steepest decliner, Russia enters in the UK's place. Copilot review clean. Verified live pre- and post-deploy: headline text confirmed byte-identical before/after deselecting every country (the core fix), stays visible at 0 selected, below-the-fold Top Movers section confirmed still reacting to the picker (United Kingdom still shown there), console clean. |
| v35 | Aug 2026 | Added §5.18.6 (**Shipped**): highlighted the headline sentence — country names bolded, increase/decrease values colored via the app's existing `NEGATIVE_COLOR` (increase, bad)/`POSITIVE_COLOR` (decrease, good) convention, the same rule `TierSummaryPanel`'s % Change column already applies. `buildHeadlineSentence` now returns tagged `HeadlineSegment[]` (text/country/value, with a derived `sentiment` on values) instead of a plain string, so the renderer styles each part directly rather than parsing prose back apart — `sentiment` is a derived fact, kept separate from the actual color choice, the same wording/derivation split the "Since 1990" eyebrow and `scope` parameter already follow. A new `headlineSegmentsToText` helper flattens segments back to plain text, confirmed byte-identical to the prior string output in tests. Copilot review came back with a clean `success` check-run conclusion and no comments — confirmed genuine (not silence masking an infra failure, per the §5.18.5 precedent) by checking the conclusion field directly, not just the absence of a comment. Verified live pre- and post-deploy: bold country names, red increase values, green decrease values, console clean. |
| v36 | Aug 2026 | Added §5.19 (**Shipped**): per-page "Jump To" navigation on all six main pages, built on `syena-design-system`'s existing but completely unused `JumpLinks` component rather than a new `Chip`-based nav — a design system change (`ChartCard.id` passthrough, `JumpLinks` smooth-scroll/focus/click-interception, `Accordion` controlled `openIds` for Forecasts' onBeforeJump-driven panel-opening), an app change (wiring all six pages, plus hash-on-load handling for bookmarked `#anchor` URLs). |
| v37 | Aug 2026 | Added §5.20 (**Shipped**): a floating "Back to Top" button, page-agnostic unlike `JumpLinks` — a design system change (new `BackToTop` component, reusing `scrollToJumpTarget` rather than `window.scrollTo` directly after live testing found `window.scrollTo({behavior:'smooth'})` doesn't reliably animate in this app's browser contexts; two more real issues from Copilot's review, a keyboard-focus-drop bug and a test-only `matchMedia` leak, both fixed), an app change (one-line wiring into the shared app shell, reusing the existing `#main-content` focus landmark). |
| v38 | Aug 2026 | §5.20 first post-ship fix (a design system change, **Shipped**): reported directly, clicking a `JumpLinks` link scrolled the page but the button never appeared. Root-caused precisely: `Element.scrollIntoView()` moved `scrollY` genuinely past the threshold but fired zero native `scroll` events on `window` in this app's browser contexts (confirmed via a counting listener), so `BackToTop`'s passive scroll listener never re-checked. Fixed in `scrollToJumpTarget` itself (shared by every `JumpLinks` click, not `BackToTop`-specific): dispatches a synthetic `scroll` event immediately and again on `scrollend`. Storybook's own test harness doesn't reproduce the missing-event behavior, confirmed and noted directly in the added test rather than presented as self-sufficient proof. |
| v39 | Aug 2026 | §5.20 second post-ship fix (a design system change, **Shipped**): reported with a screen recording, jump targets near the bottom of a page undershot the top by up to `226px` — the browser silently clamping the scroll short wherever there wasn't enough page left below the target. Fixed with a temporary `aria-hidden` spacer giving just enough extra scrollable room. Copilot's review caught a real correctness gap (shortfall measured via `el.offsetTop`, wrong for any target inside a positioned ancestor) and a real regression in its own suggested fix (removing the spacer synchronously for the reduced-motion path raced the browser's layout update, caught by the same regression test the fix added). |
| v40 | Aug 2026 | §5.20 third post-ship fix (a design system change, **Shipped**): the user's clarification of the first bug report turned out to describe a third, distinct bug — clicking "Emissions"/"Per Capita" on Country Profile scrolled the page slightly even though both were already fully visible, hiding the `JumpLinks` nav for no benefit. Fixed by skipping the scroll entirely when the target is already fully within the viewport (focus still moves either way). Took three attempts to get a genuinely discriminating regression test right, surfacing a previously-unknown limitation of this project's own Storybook test harness along the way: it doesn't unmount previous stories' DOM between `play`-function runs in the same file, silently corrupting absolute-position measurements in earlier tests too. |
| v41 | Aug 2026 | §5.20 fourth post-ship fix and an anchor-placement fix, found together (**Shipped**): the third fix's "skip if visible" logic was too broad, also suppressing the scroll for genuinely later sections (Country Profile's "YoY Change", Historical Trends' "GHG Share by Decade") whenever they merely happened to already be on screen. A first attempt (a design system change) redefined "top section" geometrically and was itself confirmed wrong by this session's own live verification immediately after deploying it (a 1920x963 viewport still misclassified a genuinely later section); corrected in a follow-up change to a structural definition (only `items[0]`, never inferred from viewport geometry). Separately, an app change fixed "By Country"/"Country Comparison" landing on a heading with the country picker they need scrolled out of view above it — moved the anchor `id` onto the picker itself. |
| v42 | Aug 2026 | §5.20 fifth post-ship fix (a design system change, **Shipped**), found by accident while live-verifying the fourth: the shortfall spacer's own timed cleanup (`scrollend`/rAF removal, from that fix) silently re-clamped `scrollY` back down the instant it fired, reproducing the exact undershoot bug it was supposed to prevent — a structural consequence of removing a spacer that's the only thing making a position reachable, not a timing race fixable with a different delay. Fixed by never auto-removing the spacer, reclaiming it lazily at the start of the next jump instead. Two Copilot follow-up commits during review, one reverted (a persistent `scroll`-listener cleanup approach that introduced a real regression in `BackToTop`, caught by running its own story suite in isolation) and one kept (an unrelated test-flakiness fix, independently verified). |
| v43 | Aug 2026 | §5.20 sixth post-ship refinement (a design system change + an app change, **Shipped**): the fourth fix's `items[0]`-only rule was too strict once Country Profile needed a second top-section neighbor — "Per Capita", stacked directly under "Emissions" — but this couldn't be solved with better geometry again (already demonstrated wrong once this release). Added an explicit `JumpLinkItem.topSection` opt-in instead, which only widens eligibility for the existing visibility check rather than replacing it, so it still scrolls normally on a short/mobile viewport where the marked item is genuinely below the fold. |
| v44 | Aug 2026 | §5.20 seventh post-ship fix (a design system change + an app change, **Shipped**): reported with screenshots, jumping to a page's last section could leave `BackToTop` stranded deep inside the large scrollable gap the fifth fix's permanent shortfall spacer can leave below the footer. Fixed with a new `BackToTop.avoidSelector` prop (wired to `footer`): once the matched element's top edge rises above the viewport's bottom edge, the button's `bottom` offset grows to stay docked just above it, scrolling out of view entirely once even that element has scrolled past. Copilot's review caught a real math error before merge (the initial `dockOffset` calculation double-counted the button's base margin, docking it 24px higher than intended), independently verified before merging. |
| v45 | Aug 2026 | §5.20 eighth post-ship fix (a design system change, **Shipped**): the seventh fix treated a symptom without touching the gap itself — reported directly, with screenshots, jumping to a short page's last section still left a large blank area below the real content with the footer scrolled far out of view above it; the user asked directly whether scrolling could instead be controlled so the footer always stays at the bottom. Root-caused to the second post-ship fix's shortfall spacer, which exists specifically to defeat the browser's own scroll clamp. Fixed by removing the spacer mechanism entirely rather than resizing it — the browser's native clamp already produces the requested behavior once nothing artificially extends `scrollHeight` — accepting that a short page's last section may no longer land perfectly flush at the top. Also deleted a meaningful amount of complexity that existed only to manage the spacer's lifecycle. `BackToTop.avoidSelector` (v44) was kept — independently useful, not specific to the removed mechanism. Copilot's review was clean; independently re-verified before merging. |
| v46 | Aug 2026 | §5.20 ninth post-ship fix (a design system change, **Shipped**): a direct consequence of the eighth fix, reported the moment it could be observed — on Historical Trends, "GHG Share by Decade" now correctly scrolled down, but `BackToTop` still never appeared. Root-caused: that page's entire natural scroll range (`~294px`) sits under `BackToTop`'s `400px` default threshold — the now-removed shortfall spacer used to inflate `scrollY` well past it as a side effect on every short page, masking that the pixel-only check could never fire there at all. Fixed by adding a second, independent trigger: the button now also shows once `scrollY` reaches the document's own natural maximum, regardless of pixel count. Writing the regression test surfaced a smaller lesson about the same test file: its first draft silently produced zero real overflow in this exact test environment and passed vacuously either way — fixed with more content plus a deliberately unreachable `threshold` to reliably isolate the new trigger. Copilot's review was clean; independently re-verified before merging. |
| v47 | Aug 2026 | §5.21 (an app change, **Shipped**): cleared the 2 Medium dependency findings from a `/security-infra-audit` run the same day — backend transitive-dependency CVEs (`mistune`, `pillow`, `gitpython`, `jupyter-server`, `setuptools`) pinned past their fixed versions, `jupyterlab` floor raised to 4.5.10 (staying under `notebook`'s `<4.6` cap), `pytest` bumped 8.3.4 → 9.0.3; frontend `react-router-dom` and 5 transitive build-tool packages resolved via lockfile-only `npm audit fix`. Verified: `pip-audit`/`npm audit` clean, full `api/tests` (104/104) and `npm test` (90/90) pass, Week 1 notebook executes end-to-end. |
| v48 | Aug 2026 | §5.22 (an app change, **Shipped**): prerequisite `api/` work for a planned MCP server sub-project — `load_raw_sovereign()` extended to carry methane/nitrous_oxide (was `co2`-only), a new `scope` (`featured`\|`expanded`\|`sovereign`) parameter added to **both** `/historical/timeseries` and `/historical/decade-composition` (widened from the original proposal, which only covered `timeseries`, after verification found `decade-composition` shared the identical gap), and a new `sovereign` field on `/countries`. Fully backward-compatible — the dashboard never sends `scope`, confirmed by inspection. Verified: 112/112 tests pass (8 new/changed, each confirmed to fail against pre-change code), live-smoke-tested against real data. |
| v49 | Aug 2026 | §5.22 follow-up (an app change, **Shipped**): `get_timeseries`'s no-`countries` default widened from `FEATURED_COUNTRIES[:5]` to the full 10-country `FEATURED_COUNTRIES`, matching the React frontend's picker default (zero frontend impact — it always sends `countries` explicitly). Adds a pinning test for a separate, pre-existing fact surfaced during review: `scope` has no observable effect on this endpoint's no-`countries` default at any list size, unlike `get_decade_composition`'s scope-aware whole-pool default — confirmed via `mcp-server-spec.md` §3.2 that the MCP tool layer never relies on this combination, so this needed a test, not a behavior change. 113/113 tests pass. |
| v50 | Aug 2026 | §5.23 (an app change, **Shipped**): three new fields on `GET /historical/timeseries` — `per_capita` (all three gases), `yoy_pct_change`/`per_gdp` (CO2-only, `None`-filled otherwise) — straight passthroughs of existing `data/owid-co2-data.csv` columns, closing a real multi-country data gap surfaced by MCP server testing. Explicitly distinct from `ghg_features.csv`'s `ghg_intensity`/`co2_yoy_pct_change` (numerically confirmed different metrics, similar names). Verified: 115/115 tests pass (2 new, confirmed to fail against pre-change code), live-smoke-tested against real data pre- and post-deploy. |
| v51 | Aug 2026 | §5.24 (an app change, **Shipped**): `api/main.py`'s `CORSMiddleware.allow_origins` gained the production origin (`https://labs.syena.io`) explicitly — the one `api/`-side prerequisite for the AuthZ architecture designed in `services/mcp-server/SPEC.md` §8 (a separate sub-project's spec, cross-referenced rather than duplicated here). `/api/*` itself stays unauthenticated by design; see that document for the full four-trust-boundary rationale and the Cloudflare Access design for the MCP server's own external clients, still pending the Cloudflare/Mac Mini deploy steps as of this writing. Verified: two new tests, 117/117 `api/tests` pass. |
| v52 | Aug 2026 | `climate-dashboard-react/` gained a new `/ask` nav item (`AgentPage`) — the UI surface for `services/agent`, Stage 2 of the conversational-agent project `services/mcp-server` (Stage 1) began. Full design, node catalog, and release history live in [`services/agent/SPEC.md`](services/agent/SPEC.md) (a separate sub-project's docs, cross-referenced rather than duplicated here, same convention as v51's `services/mcp-server` reference). `vite.config.ts` gained a second dev/preview proxy entry (`services/agent`'s port 8766) alongside the existing `api/` one. |
| v53 | Sep 2026 | Added §5.25 (**docs-first stage**): a design-derived landing page at `/`, a new emissions-globe component, and a restyled Overview moved to `/overview`, alongside a move to a dedicated sub-domain `climate-analytics.syena.io` served from the host root. Overview sections stay anchor-based (§5.19 unchanged). |
| v54 | Sep 2026 | §5.25 post-ship follow-ups: the Landing globe's autoplay steps by decade (1990, 2000, 2010, 2020, then the latest year) via a new optional `stepYears` on `useYearAnimation` (default stays 5, so the Overview map is unchanged); the disputed zones `XJK`/`XAC`/`XAP` (no OWID data) are dissolved into India's geometry in the shared `syena-design-system` world topology, fixing both the Landing globe and the Overview choropleth; the default theme for first-time visitors is Dark. |
| v55 | Oct 2026 | Added §5.26 (**docs-first stage**): Area 2 climate-context layer — NOAA GML + ice-core concentration, EDGAR and Berkeley Earth ingestion via a new `pipeline/` (monthly cadence), a new domain-bounded `/api/correlation/*` API (seven endpoints, no BFF), a TCRE-style headline regression (OWID cumulative CO₂, HAC CI) kept distinct from the EDGAR 1970+ all-gas view, landing carousel, expanded Overview, correlation module, and agent/MCP support. Reverses §5.25's decade-stepped landing globe to a continuous 1970–2024 rotation. |
| v56 | Oct 2026 | §5.26 amended after Phase 1.1a's live-source run: concentration splice year is 1959 (not 1958); EDGAR coverage is read from data (2026 release reaches 2025, not 2023); EDGAR gas split built from per-gas files with a reconciliation step; the Berkeley Earth source-vintage discrepancy is carried as an open caveat on the headline regression. |
| v57 | Oct 2026 | §5.26 amended: EDGAR shelved for publication — the IEA fuel-combustion CO₂ inside it is CC BY-NC-ND 4.0 and ND bars sharing the transformed series; code kept dormant for internal validation, IEA permission to be pursued later. PRIMAP-hist v2.8 (CC BY-NC-SA 4.0, country-reported scenario, national-only) becomes the total-GHG/composition/country-share source; trailing years that are incomplete (PRIMAP 2025) are excluded by a coverage and year-on-year completeness test. |
| v58 | Oct 2026 | §5.26 completeness-rule correction: the thresholds proposed in v57 (area-count coverage ≥ 98%, ±10% year-on-year) were wrong — area-count would reject valid 2023–2024 as F-gas reporting drifts from 169 to 151 areas holding ~0.04% of emissions, and ±10% sat on the edge of PRIMAP-hist's history (+9.85% in 1920). Replaced by emission-weighted coverage ≥ 98% and ±15% year-on-year, calibrated over 1751–2024 and implemented. |
| v59 | Oct 2026 | §5.26: Phase 1.2 design (harmonized analytical layer, indicator catalog, derived-metric and baseline policy, `align_pair`), written docs-first. |
| v60 | Oct 2026 | §5.26: Phase 1.3 design (correlation analytics — headline OLS + HAC, window grid, residual block-bootstrap stability, recent all-gas view, composition, country cumulative share, scenario translation), written docs-first from measurements on the real data. |
| v61 | Oct 2026 | §5.26 amended: the headline regression is redefined from fossil + cement CO₂ (slope 0.797) to total anthropogenic CO₂ including land-use change (slope 0.520, inside the IPCC AR6 range 0.27–0.63), a definitional correction found by testing against real numbers; the fossil-only figure is kept as a labelled secondary; a CO₂ + non-CO₂ two-predictor regression was rejected on measured collinearity. Decisions 31–34 and 38 re-derived on the new definition. |
| v62 | Oct 2026 | Added §6.2, a **curriculum correction** found while building the Area 2 scenario translation: Week 5's BAU was Week 4's ETS forecast fitted through 2018, so the scenarios started +3.7% above the observed 2024 total; Week 5 now fits the same ETS(A,Ad,N) on every observed year (a second fit; Week 4 untouched), with a continuity check, a rewritten §5.4 interpretation, and its scope limits stated. §5.1's BAU line updated. Not a scope change. |
| v63 | Oct 2026 | §5.26: Phase 1.4 design (the seven `/api/correlation/*` endpoints: read-only over `pipeline/` outputs, 503 for missing/unavailable data, one response envelope, strict validation, the restated source/baseline matrix), written docs-first. |
| v64 | Oct 2026 | §5.26: Section 2 (Frontend) implementation plan: the final design adopted over its option tables, product renamed Climate Analytics Platform, landing carousel autoplays with Pause/Play (amends "no default auto-rotate"), additive `/country-share` extension, `Chart` secondary axis. Docs only; no code. |
| v65 | Oct 2026 | §5.26: Berkeley Earth source migrates to the high-resolution annual file after the provider's reply (resolves the decision-17 vintage discrepancy; file is preliminary/uncitable) |
| v66 | Oct 2026 | §2.1 / §5.26: the Home Banner-1 KPI row (temperature, CO₂) is read for the same year its chart ends (the last year with emissions data, 2024 today) so figures and chart agree; the Correlation module's headline chart carries a note when the latest temperature is newer than the pair; Overview KPIs and the chain band keep the latest readings, each labelled with its year |
| v67 | Oct 2026 | §5.26 licensing row: PRIMAP-hist maintainer's reply recorded (2026-10-08) — CC BY-NC-SA 4.0 authoritative, upstream licences compatible, no extra restrictions |
| v68 | Oct 2026 | §5.26: Section 3 (MCP & agent) design written docs-first (`services/mcp-server/SPEC.md` §5.1, `services/agent/SPEC.md` §15). |
| v69 | Oct 2026 | §5.29: About becomes **Methods & data** (same route): seven anchored sections, one platform-wide sources table from `/correlation/meta` with landing pages and citations from a front-end lookup, the baselines table, derivation and series notes moved from Climate Correlation; a two-line "Method →" note on every page; one name ("Climate Correlation") and the nav order Overview, Climate Correlation, Historical, Country Profile, Data Explorer, Forecasts, Scenario Comparison, Methods & data |
| v70 | Oct 2026 | §5.30: each visual has one owning page: Home's chain is one compact row; Overview loses the "Why emissions matter" card, the scatter toggle and the pathways cards; implied temperature by scenario moves to Scenario Comparison; Correlation's Country view and scenarios are removed; the two gas-composition views label their sources and link each other; the agent's links follow |
| v71 | Oct 2026 | §5.31: the annual map is "Where emissions come from" (anchor "All Countries", no Pathways link); the Overview header Year select and Play are removed; Top Movers and % Change move to Historical Trends with their own Year control (`?year=`); the country picker's label shares a line with the control on Overview and Historical |
| v72 | Oct 2026 | §5.32: Home's Top 10 ranking race is ranked on cumulative CO₂ since the API's `cumulative_from` (no new endpoint); hero banner 2 says its annual share is of the year's emissions |
| v73 | Oct 2026 | §5.33: the Home globe names the ten largest emitters (five on a phone); overlapping labels keep the larger value (syena-design-system PR #69, pin `0e99730`); the source strip's control is a Methods & data link (design-system PR #68) |
| v74 | Oct 2026 | §5.29: the sources table's landing pages, short citations and short licences move from a front-end lookup into the pipeline's provenance (`pipeline/presentation.py`, served by `/correlation/meta`); Scenario Comparison's country picker label goes on one line with the control, as on Overview and Historical Trends |
| v75 | Oct 2026 | Rename: the product is **Degrees of Carbon** (tagline "How emissions add up to warming."), at `degreesofcarbon.syena.io`; `climate-analytics.syena.io` is retired with redirects and a kill-switch service worker (ARCHITECTURE §6). Name and copy in `navigation.ts`, the manifest, `index.html` and the agent prompts; Methods & data §1 opens with what the product shows; the canonical link is set per route on the production origin. Internal identifiers (repo, MCP server name, launchd labels, theme storage key) keep their names |
| v76 | Nov 2026 | §5.34 (**Docs-first**): one colour per scenario pathway and per greenhouse gas within each chart. Every chart series is pinned to a design-system categorical slot (Observed 1, BAU 2, Moderate 3, Aggressive 4, the 5-year mean 5; CO₂/CH₄/N₂O/F-gas 1–4 by gas id), and the swatches, Ask KPI accents and share bar read the colour of that slot from the design system instead of their own hex lists. The 5-year mean's slot 5 is validated as a plain solid line by a new design-system generator check (fallback: markers and a direct label). §5.30 needed no correction: Overview's "Where today's patterns lead" is the one line §5.30 describes, with no pathway colours |
| v77 | Nov 2026 | §5.34 marked Shipped. §5.35 (**Docs-first**): the Paris temperature goals and the IPCC AR6 TCRE range move into one registry of external references (`pipeline/references.json`) with edition, `review_by` date and successor; the scenario stage compares each pathway's implied level with 1.5 °C and 2 °C (`vs_paris`), served through the API and the MCP summary for the agent to quote; the front end reads the AR6 range from the API instead of its own copy; a separate monthly cloud routine searches for new IPCC/UNFCCC material, opens a GitHub issue (never editing a value) and leaves a heartbeat comment each run; the monthly refresh flags a missed heartbeat (over 45 days) or a reference past its long backstop review date |
| v78 | Nov 2026 | §5.36 (**Docs-first**): the share bars keep `SHARE_PALETTE` (label contrast 5.1:1 or better; reopened only for a theme-aware or colour-matched share view), no cross-chart colour matching, the flow bar keeps the stock bar's order; a read-out under each `ShareBar` names the hovered or tapped segment (full name, share, what it is of), with ‹ › stepping for slivers on touch, tracking the live value during a replay |
| v79 | Nov 2026 | §5.37 (**Shipped** 2026-11-24; docs-first, then the pipeline, API and page): the Data Explorer browses seven data sets one at a time (OWID country and World, PRIMAP-hist country and global, CO₂ annual and monthly, Berkeley Earth temperature) through a "Data set" switcher; `/api/explorer/datasets` and a `dataset` parameter on the explorer endpoints; per-column summary; downloads are a zip with an attribution file; OWID column units from OWID's codebook, downloaded by the refresh job |
| v80 | Nov 2026 | §5.37.1 (**Docs-first**): the Data Explorer's Data set select moves into the pinned analysis bar (the shell counts `PageFilters` registrations instead of toggling a boolean); the data set card becomes two lines and opens the Dataset Preview section; the share-alike notice and the source caveats move inside it; the phone top bar names the data set |
| v81 | Nov 2026 | §5.37.1 follow-up (**Docs-first**), from the owner's review of the preview: a focus bug in the phone's filters sheet (fixed in the design system's `useFocusTrap`, then the pin), and the data set card's height (the small `Tag`, tighter spacing); two further points left open for a decision |
| v82 | Nov 2026 | §5.25.1: on the Home page the next section shows under the hero on laptop screens (hero floor 498 px from a 360 px globe, 120 px peek, 24 px above the chain section, its year line below the steps, headlines in the `display` role at 1101–1440 px; limit recorded for 1101–1249 px) |
| v83 | Nov 2026 | §5.25.1 follow-up: both banners' text sits together at the top with the button row at the column's foot; Banner 1's second button is "Climate correlation"; the chain section's two notes are one caption footnote block under the steps at every width |
| v84 | Nov 2026 | §5.25.1: at 1101–1300 px the hero leaves out "Forecasts to 2043 →" on both banners, so button rows are one line and level |
| v85 | Nov 2026 | §5.25.2: the stock cards' large figure takes the design system's `figure-md` role whole; the phone globe year's line goes from 1.1 to 1.15; the figure-strip check states what it compares below 1101 px |
| v86 | Dec 2026 | Security review 2026-12-14 (**Shipped** 2026-12-16, on the owner's go; the Cloudflare rule is recorded in `services/agent/SPEC.md` §5 item 5): Ask gains per-client limits (2 running, 300 a day; IPv6 grouped by /64), a 20-question limit per conversation with saved state pruned to the latest checkpoint, and a 64 KB request body limit; the MCP resolver de-duplicates and caps country lists at 250; the API no longer puts its own read errors or the pipeline's stage-failure messages into public responses, and the pipeline no longer writes exception text into the files the API serves (unavailable reasons and metadata caveats name only the kind of failure; the detail goes to the run's deviations and log). History sent to the model is not trimmed (`services/agent/SPEC.md` correction #21 stands). An Explorer download with no country or column filter is built once and kept in memory for reuse (§5.37). Checked on the live agent with a real model: 20 questions answered on one conversation and the 21st refused with 409; agent memory grew 189 MB to 203 MB over the run. The per-client limits and the front end's "Start a new conversation" action are covered by tests, not yet seen live |
| v87 | Dec 2026 | **Docs-first.** Tool error reasons, country matching and the answer step's missing figures (Tier 2 evaluation triage, 2026-12-22). MCP server (`services/mcp-server/SPEC.md` §3.1): errors meant for the model are `ToolError`s, because the SDK withholds the message of any other exception; a name that isn't in the dataset is said to be so instead of being answered with its nearest name (Kosovo → "did you mean: Laos?"); a name merely contained in a longer one no longer resolves silently ("Africa" gave Central African Republic, "Korea" North Korea); the share ranking's summary carries each country's share of that year. Agent (`services/agent/SPEC.md` §15.17): the reasons reach the answer step, the failure notes fire only for real failures, and the historical summary gains peak, change-from-peak, per-capita and year-on-year figures, more start-year wordings and a stated choice of series |
| v88 | Dec 2026 | Follow-up to v87, from the live checks and review. A name that could mean several countries ("Korea", "Congo") gets a question or a stated assumption, and an answer no longer states how many countries the data covers unless a tool said so (`services/agent/SPEC.md` §15.18). A not-in-dataset or ambiguous-name reason is dropped only when a later call names a suggested country; year-on-year questions choose series by the latest year's change, and "changed the most" by size either way (§15.17). MCP server (`services/mcp-server/SPEC.md` §3.1): "Congo" is ambiguous, "Micronesia" resolves. From the live tests of v89: an answer about a region names only its own countries, a place not in the dataset gets fixed text and no answer describes a place's political status, "last year" is read from the data and stated, a local model's reply is capped and a cut-off one ends cleanly, and Qwen 4's broken "Taiwan" is worked around (`services/agent/SPEC.md` §15.18–15.20) |
| v89 | Dec 2026 | **Docs-first.** §5.39: the emissions change summary takes a start year (default 1990) and can rank by percentage, with a stated minimum size of 5 Mt in the start year (Tier 2 case E3). |

---

## 5. Addendum: FastAPI + React Reference Architecture

> **This section is separate from §§1–4.** Everything in §§1–4 above is the notebook
> specification — the notebooks (Weeks 1–5) and the Streamlit app (§2, Week 6 §6.2). This section documents
> a separate body of work built on top of the notebooks' output (the same `data/*.csv`
> files produced by Weeks 1–5), turning this project into a reference example of a
> production-shaped data engineering + front-end dashboard stack. It is specified here, in its
> own section, so it is not conflated with §§1–2.

### 5.1 Rationale

The Streamlit app (§6.2) is the fastest path from a finished notebook to an interactive
dashboard — one file, no separate server. The FastAPI + React stack instead demonstrates a
real client/server split: an API layer with its own typed contract, and a UI built from a
proper shared component library rather than a fixed widget set. Both read the exact same
`data/*.csv` outputs of Weeks 1–5 and implement the same page-by-page computations; neither
depends on the other.

### 5.2 Python API Backend (`api/`)

| Aspect | Detail |
|---|---|
| Framework | FastAPI + Pydantic (response models = the API's actual contract), served via `uvicorn` |
| Structure | One router per dashboard page concept (`overview`, `historical`, `country_profile`, `forecasts`, `scenarios`), plus `main.py` (app instance, CORS, deploy-path middleware), `data_loaders.py` (`@lru_cache` CSV loaders), `schemas.py` (Pydantic models), `constants.py` (hand-mirrors `notebook/constants.py`) |
| Data source | Reads the same `data/*.csv` files Weeks 1–5 produce — no new data pipeline of its own |
| Missing-data behavior | A required CSV not yet generated → `HTTPException(503)` with a message naming which week produces it (mirrors `app.py`'s in-page warning) |
| Endpoints | `GET /api/health`; `/api/coverage` (the first years the agent's tools answer from: `emissions_start`, the constant `load_raw`/`load_raw_sovereign` filter on, and `temperature_start`, from the climate provenance; read by the Ask page subtitle); `/api/overview`; `/api/historical/timeseries`, `/decade-composition`; `/api/countries/{country}/profile`; `/api/forecasts/summary`, `/model-comparison`, `/ets-parameters`, `/feature-importance`, `/{country}`; `/api/scenarios/timeseries`, `/cumulative`; `/api/explorer/datasets`, `/meta`, `/data`, `/summary`, `/download` (see §5.5, §5.37) |
| Deployment | Served behind a Cloudflare Tunnel at `labs.syena.io/app-prefix/api/...`; `main.py`'s `StripDeployPrefixMiddleware` strips that deploy prefix so the same app also works unprefixed for local/Tailscale access |

### 5.3 React Front-End (`climate-dashboard-react/`)

| Aspect | Detail |
|---|---|
| Framework | Vite + React 19 + `react-router-dom` |
| UI components | The sibling `syena-design-system` project (a separate checkout at `../syena-design-system`, shared across other products, not built for this project) — `Header`, `SidebarNav`, `Footer`, `KpiStat`, `ChartCard`, `Chart` (Plotly), `DataTable` (AG Grid), `MultiSelect` (type-to-search built in), `RangeSlider` (dual-thumb, added for §5.5), themed via its Analytics theme |
| Structure | One page per nav item (`OverviewPage`, `HistoricalTrendsPage`, `CountryProfilePage`, `ForecastsPage`, `ScenarioComparisonPage`, `DataExplorerPage` — see §5.5, `AboutPage`), each following the same `useAsync(() => api.xxx())` → loading/error/data pattern |
| Data source | `src/api/client.ts` — a typed `fetch` wrapper calling `api/` exclusively; never reads a CSV directly, never talks to `app.py` |
| Deployment | Same Cloudflare Tunnel deployment as `api/` (`labs.syena.io/app-prefix`); `vite.config.ts` handles the same deploy-prefix concern on the client side (build-time `base`, dev/preview proxy to `api/`), plus PWA/service-worker configuration |

### 5.4 Test Requirements (this addendum)

Unlike the notebooks (verified by "Restart & Run All" + written markdown
observations, not automated tests) and unlike `app.py` (which currently has **no** automated
test suite at all — verified manually via `streamlit run app.py`), this addendum's two
components each carry their own automated suite:

| Component | Suite | Run with |
|---|---|---|
| `api/` | pytest — every endpoint's happy path, 4xx/503 error paths, pandas edge cases, against fixture CSVs (never the real gitignored data) | `pytest api/tests` |
| `climate-dashboard-react/` | Vitest + React Testing Library — API client contract tests, one loading/data/error smoke test per page (`api.client` always mocked, never a live backend) | `npm test` (from `climate-dashboard-react/`) |

### 5.5 Data Explorer Page

A further addition (`app.py`, `api/`, and `climate-dashboard-react/` alike) beyond
§6.2's required Streamlit sections and beyond every other page in this addendum: it browses
the **full Week 1 output** (`data/ghg_filtered.csv` — all ~220 sovereign countries, year
≥ 1990, `NON_SOVEREIGN` aggregates already excluded), not the 10-focus-country dataset every
other page uses. §5.37 extends the page from this one table to seven data sets, one at a time.

| Aspect | Detail |
|---|---|
| Filters | Country (multiselect, empty = all), year range (continuous slider/range, or a single year with both ends equal), columns (multiselect, defaults to a representative 7-column subset of the ~79 available) |
| `app.py` | Sidebar page after "Scenario Comparison": preview table, `.describe(include="all")` summary stats, CSV download — both the preview and summary respect the column selection |
| `api/` | `GET /api/explorer/meta` (available countries/columns/year range); `/data` (paginated, `page`/`page_size`; the page now asks for the whole selection, §5.38); `/summary` (full-filtered-set `describe()`, reuses `ModelComparisonResponse`'s `{columns, rows}` shape); `/download` (CSV file, `StreamingResponse`) — all four `503` the same way as every other endpoint if `ghg_filtered.csv` is missing |
| `climate-dashboard-react/` | `DataExplorerPage`, `DataTable` (paginated until §5.38), CSV download link; the year-range filter uses `syena-design-system`'s new `RangeSlider` (dual-thumb, APG multi-thumb slider pattern) — built for this page specifically, since no range-selecting control previously existed in `syena-design-system` |
| Country/column pickers | Both use `syena-design-system`'s `MultiSelect`, which now opens with a type-to-search box filtering the option list by label — added directly because of this page's ~220-entry country list, but on by default for every `MultiSelect` consumer |

### 5.6 Expanded Country Set

Another addition — not a curriculum change. §1's
"Countries of Focus" (the original 10) remains the required baseline; this
section documents the reference implementation additionally analyzing a
data-driven ~40-country set alongside it, across the notebooks, `app.py`, `api/`, and
`climate-dashboard-react/` alike.

| Aspect | Detail |
|---|---|
| Selection method | Week 1 §1.2: countries with a data-quality coverage score (min, not mean, across key columns) above a natural gap in the distribution, further floored to ≥100 Mt latest-year CO₂ (materiality) — ~40 countries, persisted to `data/selected_countries.json` |
| Two-tier naming | `FEATURED_COUNTRIES` (the original 10, hardcoded) stays the default/narrative selection everywhere (Overview KPIs, the fixed-size 5×2 subplot grids in §3.8/§4.3, seeded dropdown defaults). A `get_expanded_countries()` function — in `notebook/constants.py`, `app.py`, and as `load_expanded_countries()` in `api/data_loaders.py` — loads the ~40-country set for per-country training/evaluation loops, aggregate sums, tables, and every interactive picker's searchable pool |
| Missing-file behavior | The notebook version raises `FileNotFoundError` uncaught (Weeks 2–5 genuinely can't proceed without it); the `app.py`/`api/` versions degrade gracefully, falling back to `FEATURED_COUNTRIES` with a warning rather than crashing a live app |
| Multi-country pickers | React `MultiSelect` and Streamlit's `st.multiselect` both cap simultaneous selections at 10 (`maxSelected` / `max_selections`) even though their searchable pool is the full ~40 — past 10 countries on one chart stops being readable. Single-country pickers (`Select` / `st.selectbox`) have no such cap and search the full ~40 |
| `syena-design-system` | `Select` gained the same type-to-search pattern §5.5 added to `MultiSelect`; `MultiSelect` gained the new `maxSelected` prop described above |

### 5.7 Three-Tier Overview

> **Update (Oct 2026):** the Overview's header Year select and Play, Top Movers and % Change, and the pathways cards are gone from this page (see §5.30 and §5.31). The map, the tier cards, the ranking and By Country remain here; the page year is moved by the map's Play, stops and slider.

**Status: shipped** —not a curriculum change. Restructures the
Overview page (`app.py`, `api/`, `climate-dashboard-react/`) from a single 10-country KPI row
into three simultaneous tiers of increasing specificity, replacing the
`scope=featured|expanded` query param §5.6 introduced (no UI ever exposed it as a toggle).

| Aspect | Detail |
|---|---|
| Three tiers | **All Countries** — every sovereign country (`NON_SOVEREIGN` excluded), unfiltered by coverage/Mt, the true global total. **Expanded** — §5.6's coverage+materiality set (~40). **Selected** — a user-chosen subset capped at 10, defaulted to `FEATURED_COUNTRIES`; drives the bar chart, % change chart, and Top Movers section exclusively |
| `NON_SOVEREIGN` mirror | Existed only in `notebook/constants.py` before this release; mirrored to `api/constants.py` (and `app.py`) since a genuine unfiltered "all countries" view is new — no prior API code needed it |
| Data sources | Expanded/Selected tiers keep reading `ghg_features.csv` (`load_features()`, unchanged since §5.6); only the new All Countries tier reads raw OWID data directly via a new `load_raw_sovereign()` |
| `/overview` breaking change | `scope=featured\|expanded` removed; replaced by a repeated `countries` query param capped server-side at 10 (422 over cap, 404 on an unknown country) — the frontend's `maxSelected` is UX convenience, not the enforcement boundary |
| Empty selection | The Selected tier + charts + Top Movers are shown only with at least one selected country (mirroring §5.6's Historical Trends picker), with a "Reset to default" action restoring `FEATURED_COUNTRIES` in one click; the All Countries/Expanded tiers render regardless, since they don't depend on the selection |
| Display | All three tiers render together in a single bordered table (Tier / Countries / CO₂ / % Change since 1990), not three separate KPI-card rows — condensed post-launch after the original nine-card layout proved too tall; `% Change` keeps color-coded up/down styling via a custom column renderer |

### 5.8 UX Review Fixes, World Map, Scenario Redesign, Visual Polish

**Status: shipped** —React-only for this release (Streamlit/`app.py`
untouched), not a curriculum change. Consolidates a full UX review (code-level + live-screenshot
pass) into bug fixes, two new visualizations, and a polish pass. Note: the world map's CO₂ colors
require the production CSP's `connect-src` to allow `https://cdn.plot.ly` (Plotly's own topojson
host) — a deployment-config item outside either repo, not a code defect;.

| Aspect | Detail |
|---|---|
| Bug fixes | Forecast Summary now always shows all 40 countries (was silently stuck at 10 — the frontend never passed the `scope` param the backend already supported); GHG Composition chart now follows Historical Trends' own country selection instead of always aggregating all 40; Data Explorer's Summary Statistics table no longer shows "Invalid Number" for numeric rows (AG Grid column-type inference fix); Overview's redundant duplicate country-list caption removed; the forecast chart's 95% CI band's fill opacity reduced so it no longer visually dominates by 2043 |
| Color semantics | Green = decrease/good, crimson = increase/bad, standardized everywhere — required a `syena-design-system` fix (`KpiStat` gained a `good`/`bad` `deltaDirection`, since the existing `up`/`down` colored by numeric sign rather than outcome, which had Overview's Fastest Growth/Largest Reduction cards wired backwards) |
| Scenario Comparison redesign | The old ungated 40-country grouped bar chart replaced with a treemap (tile size = cumulative BAU 2025–2040, color = % reduction under Aggressive) plus a `MultiSelect`-driven three-panel comparison (one panel per scenario, all selected countries per panel, jointly-computed shared y-axis range) |
| World map | New choropleth at the top of Overview — the All Countries tier's first chart of its own — log-scaled sequential color axis, CO₂-only |
| `syena-design-system` prerequisites | `KpiStat` (`good`/`bad`), `MultiSelect` (clear-all button visual separation from the last tag), `SidebarNav` (labeled group support), `Chart` (choropleth + treemap trace kinds, explicit axis-range props, multi-point annotations) — each its own PR in that repo, merged before the app-side phase consuming it; no publish/version-bump step, since `climate-dashboard-react` aliases straight to `syena-design-system/src` |
| Navigation | Sidebar regrouped into labeled "Exploration" (Overview, Historical Trends, Country Profile, Data Explorer) and "Projection" (Forecasts, Scenario Comparison) sections; About stays in the existing pinned-footer slot |
| Deferred | Total GHG (CO₂e) alongside CO₂ — `total_ghg` doesn't exist in `ghg_features.csv` (Week 2's output), only in raw OWID data and Week 1's filtered output; picking this up later needs either a Week 2 notebook change or an API-side re-derivation from raw data, not the naive same-dataframe approach the original draft assumed |

### 5.9 Post-Release-3 Layout, Map, and Contrast Fixes

**Status: shipped** —React-only, not a curriculum change. A
follow-up review (code-level + a live pass against `labs.syena.io/app-prefix` at
desktop and mobile) found three problems left over from §5.8; verified fixed live in
production post-deploy. §3.1.8 documents a further round of post-ship follow-up (two more real
`Chart` bugs plus continued KPI/typography polish) found from user feedback after this table's
own scope shipped.

| Aspect | Detail |
|---|---|
| Overview layout | The map and tier table, today two stacked full-width blocks, become one grid row — map ~66% width, a new `TierSummaryPanel` (three stacked mini cards, one per tier) ~33% width — so the selector/bar chart sit closer to the fold; collapses to one column on mobile |
| World map hover | Fixed a real bug, not just a units gap: the choropleth's hover showed the log10-transformed color value (from `zLog`), not the real MtCO₂ figure, since no `hovertemplate`/`customdata` was ever set — required a `syena-design-system` fix |
| World map colorbar | Fixed the colorbar being visibly taller than the map itself (worse on mobile) — the aspect-fit `natural earth` projection can be letterboxed within its domain box while the colorbar, unconstrained, still spans it fully; moved the colorbar to a horizontal orientation below the map — same `syena-design-system` PR as the hover fix |
| Scenario Comparison treemap | Redesigned from a fixed BAU-vs-Aggressive-only comparison rendered on a green-only scale (structurally unable to show red) to a BAU/Moderate/Aggressive-selectable radio coloring each tile green/red by whether the selected scenario's 2040 level is above or below the country's current level — required extending `GET /scenarios/cumulative` with a per-scenario 2040 value and a current-level baseline |
| Chart palette contrast | The "projection" category's chart palette (§5.8's 3.12.3) widened for better perceptual separation at up to 10 selected countries — CSS-only |
| Dropped | The original 40-country grouped bar chart on Scenario Comparison — superseded by the treemap/3-panel views, its only remaining unique value being the `DataTable` underneath, which stays standalone |
| `syena-design-system` prerequisite | `Chart`'s choropleth branch (hover + colorbar fix) — one PR, merged before the app-side phases |
| §3.1.8 follow-up: mobile legend bug | A chart legend that can't fit its entries in one row on a narrow viewport silently became an internally-scrollable, unstyled gray bar over the plot — Plotly reserves a fixed height share for the legend regardless of wrapped row count. Fixed by growing chart `height` to fit the estimated rows, reusing the choropleth's own resize pattern |
| §3.1.8 follow-up: treemap colors backwards | The real root cause behind the treemap's colors: Plotly auto-scales a diverging colorscale to the data's actual min/max, not to a fixed zero-centered range, so one outlier country skewed the whole scale and inverted the visible red/green split. Fixed by pinning the colorscale's midpoint to true zero (`marker.cmid: 0`) |
| §3.1.8 follow-up: treemap hover | Now shows both the tile-size metric (cumulative BAU) and the tile-color metric (the scenario delta) on hover, not just size |

### 5.10 Tablet/Mobile Interaction, PWA, and Accessibility Fixes

**Status: Shipped** —React-only, not a curriculum
change. Sources: four interaction issues reported from real iPad/iPhone use, plus a full
accessibility/PWA/mobile audit performed against shipped source and then verified live against
`labs.syena.io/app-prefix` via DOM/Plotly-state inspection (an `axe-core` scan wasn't
possible — the production CSP blocks external scripts — so checks were written directly against
the DOM: target size, accessible names, heading order, landmarks, SPA-navigation behavior; not a
substitute for a full automated ruleset). Every finding was independently re-verified against
current source before this table was written — that pass confirmed the great majority exactly,
and corrected four things: `SidebarNav`'s missing real `href`s need no `syena-design-system` change (the
component already supports `href` per item — the bug is the app's own item-mapping code); only one
treemap caller exists, not two; the suggested ~1200px breakpoint wouldn't actually fix iPad
landscape (1366px wide) — 1400px is what closes the gap for both reported orientations; and the
`height={420}` dead-code claim is confirmed real in production (`OverviewPage.tsx`), not just a
Storybook artifact.

Nine PRs shipped across four phases: a design system change (treemap-drill + map-zoom-reset), another
(MultiSelect touch target + KpiStat non-color cue), another (SidebarNav click-handler fix, two rounds
of Copilot-caught regressions resolved before merge), and another (Icon expand/collapse glyphs); app-side
onTileClick wiring; PWA meta tags + safe-area insets; the Overview breakpoint;
App.tsx href/title/focus/skip-link + useCountUp reduced-motion + CountUpText ARIA + explicit
`headingLevel` on every `ChartCard` site; the scenario expand/restore control. Each merge
deployed to the Mac Mini (`vitepreview` rebuild + restart only — no §5.10 change touches
`api`/`app.py`) and verified live against `labs.syena.io/app-prefix`: treemap tap shows
tapped-tile detail with no drill-zoom, world map "Reset view" returns to the default projection,
the Overview hero grid is single-column through 1366px, the scenario treemap's expand/restore
toggle renders correctly inside the safe-area-aware fixed overlay with the tapped-tile detail
still functional at both sizes.

| Aspect | Detail |
|---|---|
| Treemap drill with no way back | Tapping a tile triggers Plotly's default click-to-zoom; since `pathbar` isn't configured and every tile's `parents` is `''` (a flat, non-hierarchical treemap), there is no breadcrumb and no way back to the root view short of a re-render — confirmed live by dispatching a click and reading Plotly's own state. Fixed by cancelling the drill via a new `plotly_treemapclick` handler and exposing an `onTileClick` prop so the app can show tapped-tile detail instead |
| Map zoom with no reset | Pinch/scroll zoom on the choropleth is Plotly's enabled-by-default behavior (`scrollZoom` is never set), while `displayModeBar: false` removes the only built-in "Reset axes" affordance, for every chart kind. Fixed by adding a self-contained "Reset view" control to the choropleth branch only |
| iPad: tiny map, dead space below it | Three compounding causes, confirmed live: `OverviewPage`'s hero grid uses `alignItems: 'stretch'` (map card forced to match the taller tier panel — both measured at exactly 540px); the choropleth's resize logic sizes purely from container width, never height (measured: 231px of dead space inside the 540px card); and the only breakpoint (900px) doesn't trip at either reported iPad width (portrait 1024, landscape 1366). Fixed by raising the breakpoint to 1400px (not the originally-suggested 1200px, which would leave landscape iPad unfixed) and removing the now-fully-dead `height={420}` prop |
| iOS "Add to Home Screen" won't launch standalone | `index.html` has no `apple-mobile-web-app-capable`/`-status-bar-style`/`-title` meta tags — iOS Safari ignores the manifest's `display: standalone` and keys off these tags instead, so installing on the exact devices this release targets still opens a normal browser tab |
| No safe-area handling | No `viewport-fit=cover`, no `env(safe-area-inset-*)` padding anywhere — sequenced after the iOS standalone fix, since it only matters once the app actually launches standalone (a browser tab's own chrome already absorbs the notch/home-indicator area) |
| Stale "10 major countries" copy | Both `index.html`'s meta description and `vite.config.ts`'s PWA manifest description still cite the pre-Release-2.1 count; the real expanded set is ~40. Reworded to not hardcode a count at all — this is the second review to catch the same drift |
| Reduced-motion ignored | `useCountUp` always animates over 1500ms regardless of `prefers-reduced-motion`; the codebase already uses this exact media query elsewhere (`SidebarNav`, for a different purpose) |
| Animated numbers exposed to screen readers mid-flight | `CountUpText` renders the in-progress value as plain text with no ARIA handling |
| Silent, untitled route changes | Navigating between pages leaves `document.title` unchanged, moves no focus, and announces nothing — the only `aria-live` region on any page belongs to AG Grid's own internal container, not the app |
| Undersized touch targets | `MultiSelect`'s per-country tag remove button renders at 20×20 CSS px, under WCAG 2.2's 24×24 minimum — a `syena-design-system` fix |
| good/bad delta is color-only | `KpiStat` renders no chevron for `'good'`/`'bad'` (a deliberate §5.8 tradeoff) — partially mitigated by the existing +/− sign, but borderline against WCAG 1.4.1 |
| Card border contrast | The divider colour against the page background computes to 1.40:1 (confirmed independently), under WCAG 1.4.11's 3:1 — low priority, since tier cards also carry a background fill |
| Sidebar nav items lack real hrefs | All seven items render `href="#"` with JS-driven navigation — breaks open-in-new-tab, middle-click, and link-preview affordances. `SidebarNav` itself already supports a real `href` per item; the app's own item-mapping code just never passes one through — an app-only fix |
| No skip link | Confirmed absent (an earlier automated check's "skip link" was a false positive, matching the seven `href="#"` nav items instead) |
| Heading order skips and back-jumps | Confirmed live on Overview: `H1 → H5 → H5 → H2 → H5` — every `ChartCard` defaults to `h5` with no caller passing an explicit `headingLevel`, systemic across all 5 pages that use it |
| No expand/restore control on scenario charts | `ChartCard`'s existing `actions` slot needs no change; `syena-design-system`'s `Icon` set has no expand/collapse glyph to build the control with |

**Sequencing:** four phases by severity — the two interaction "traps" (treemap drill, map zoom)
first, since both leave a user stuck with no way out; then the iOS/iPad fixes, since both
directly affect the reported devices; then the accessibility findings; then polish (the Icon
glyphs + expand/restore control, and the low-priority divider contrast). `syena-design-system` PRs
land before the app-side PRs that consume them within each phase.

### 5.11 Generalized Chart Expand/Restore Control

**Status: Shipped** —React-only, no `api`/`app.py`
change. Prompted directly by user feedback after using §5.10's scenario-treemap
expand/restore control live: the same need exists on every other chart that doesn't already fill
the page's full width, and §5.10 built that control by hand, once, inline in
`ScenarioComparisonPage.tsx` — not reusable as written.

| Aspect | Detail |
|---|---|
| Problem | §5.10 added an expand/restore toggle to exactly one chart (the scenario treemap), implemented as page-local `useState` plus a hand-written `position: fixed` safe-area-aware overlay. Extending the same affordance to another chart meant copy-pasting that ~40-line block again — the wrong direction once a second, real need for it exists |
| Fix: `expandable` on `ChartCard` | `syena-design-system`'s `ChartCard` (`Chart/ChartCard.tsx`) gains an `expandable?: boolean` prop. When set, `ChartCard` owns the toggle state itself, renders the expand/collapse button (reusing §5.10's `Icon` glyphs) in its existing header `actions` slot, and wraps its content in the same safe-area-aware fixed overlay §5.10 already validated live — all internal, no per-page duplication |
| `children` as a function of `isExpanded` | An expandable chart usually wants a taller `Chart` while expanded, not just a bigger empty card. `ChartCard`'s `children` prop is widened to accept `React.ReactNode \| ((isExpanded: boolean) => React.ReactNode)`; callers that want a size-reactive chart pass a function, e.g. `{(isExpanded) => <Chart height={isExpanded ? 640 : 300} .../>}`. Callers that don't pass `expandable` are unaffected — existing plain-node usage keeps working unchanged |
| Scenario Comparison: treemap refactor | `ScenarioComparisonPage.tsx`'s treemap `ChartCard` drops its own `treemapExpanded` state and inline overlay markup, switching to `expandable` + the children-function form — behavior is identical to what §5.10 shipped and already verified live, just no longer duplicated in app code |
| Scenario Comparison: 3 comparison panels | The BAU/Moderate/Aggressive line-chart panels (`ScenarioComparisonPage.tsx`, 3-column grid) gain `expandable`, sized 300px collapsed / 600px expanded — the actual feature the user asked for |
| Country Profile: 2 grid charts | The CO₂ Emissions and CO₂ per Capita charts (`CountryProfilePage.tsx`, 2-column grid) gain `expandable`, sized 280px collapsed / 560px expanded. The Year-on-Year chart below them is already full-width and is left unchanged |
| Overview: world map | The choropleth `ChartCard` (`OverviewPage.tsx`, 2fr/1fr hero grid) gains `expandable`. No explicit height prop is needed — the choropleth's existing `ResizeObserver` already recomputes height from container width alone (§5.10's `height={420}` dead-code fix), so widening the container on expand is sufficient. Coexists with the map's own internal "Reset view" control (§5.1/5.2) — different button, different location, no conflict |
| Not touched | Historical Trends' two charts and the Forecasts page's ETS/feature-importance charts are already full-width (no multi-column grid wraps them) — nothing to change there |

**Sequencing:** one `syena-design-system` PR (the `ChartCard` change) lands first; one app-side PR
bundles the treemap refactor and the five new `expandable` sites, since they're all the same
mechanical change applied at different call sites, not independent features.

**Shipped:** two PRs merged — a design system change (the `ChartCard` change) and
an app change (the treemap refactor + five new `expandable` sites).
Verifying the change live surfaced a real bug not caught in code review: the expanded overlay's
prior ad-hoc `z-index: 50` sat below the sidebar nav's own vendor-CSS z-index
(the sidebar's own z-index, 310), so an expanded chart's left edge rendered *behind* the
always-visible desktop sidebar instead of over it — reproduced by clicking Expand and confirmed
via `document.elementFromPoint`, which returned a sidebar link at that pixel instead of the chart.
Fixed in the same PR with `var(--syn-layer-modal)`, the design system's own layer for
a full-content-covering overlay. Copilot's review (a clean pass, no comments) also
pushed a direct commit adding proper modal semantics (`role="dialog"`, `aria-modal`,
`aria-labelledby`, focus trap via the existing shared `useFocusTrap` hook, Escape-to-close) —
reviewed and verified (typecheck, full test suite, and live Escape-key behavior) before being
treated as part of the shipped change. Copilot's review caught two real issues (a
brittle DOM-traversal test selector reaching into `syena-design-system`'s internal class names;
missing test coverage for `CountryProfilePage`'s new expand/restore control) — both fixed,
verified, and re-reviewed clean before merge. Deployed to the Mac Mini and verified live against
`labs.syena.io/app-prefix`: the treemap, the 3 Country Comparison panels, both
Country Profile grid charts, and the Overview world map all expand/restore correctly, the sidebar
no longer bleeds through the expanded overlay, Escape closes it, and the map's own "Reset view"
control coexists with the new expand button without conflict.

**Follow-up fix (a design system change):** found on a real iPhone shortly after shipping — in
landscape, an expanded chart didn't reliably cover the full visual viewport and couldn't be
scrolled to reveal the rest, and the treemap's own tapped-tile detail box (§5.1's intentional
touch-equivalent-of-hover feature) bled through the top edge of a different chart's expanded
overlay. Root cause: the overlay's `top/right/bottom/left: calc(16px + env(safe-area-inset-*))`
sizing depends on iOS Safari correctly recomputing four viewport-relative distances as its
toolbar shows/hides, and background scroll was never locked. Fixed with `inset: 0` (immune to
that recalculation) plus a `position: fixed`-based body scroll lock (bare `overflow: hidden` is a
known no-op against touch scrolling on iOS Safari). Confirmed fixed on the reporting user's own
iPhone in landscape after deploy.

### 5.12 Chart Legibility & Visual Impact

**Status: Shipped.** Mostly a `syena-design-system` change (palette tokens + `Chart` stroke/marker/grid
defaults); the app inherited it with one follow-up code change (§5.12.4). Prompted by the
dashboard's charts reading as dull next to an external reference line chart.
Rather than treat that as a matter of taste, the reference was measured pixel-by-pixel (legend
swatch colors sampled at peak luminance, stroke width sampled across the plot area) and compared
against this project's actual token values — independently re-verified against current source
(not taken on faith) before this section was written.

Two PRs merged: a design system change (palette + `Chart`/`ChartCard` rendering defaults) and
an app change (retiring the now-redundant projection-palette
override, §5.12.4). Copilot's review caught one real bug: `xaxis.showgrid: false` was
hardcoded regardless of chart orientation, which — confirmed against the actual call site,
`ForecastsPage.tsx`'s `orientation="h"` feature-importance chart — would have silently removed
the *value*-axis gridlines there while leaving the useless category-axis ones on. Fixed so
gridlines always follow the value axis regardless of orientation; re-reviewed clean before merge.
Copilot's review was a clean pass with no comments.

Deploying #23 surfaced a real deploy-process bug, unrelated to the code change itself: the Mac
Mini rebuild step needs `DEPLOY_BASE_PATH=/app-prefix/` set at *build* time (baked
into the bundle), not just at serve time (already set in the `vitepreview` LaunchAgent's own
environment) — a plain `npm run build` without it produced an index.html referencing assets at
the wrong path, 404ing every JS/CSS request and leaving a blank page. Caught via network-request
inspection, fixed by rebuilding with the env var set.

Verified live against `labs.syena.io/app-prefix` across all seven pages, reading
actual Plotly/DOM state rather than eyeballing: Historical Trends' multi-country chart confirmed
the reshaped orchid/magenta tokens, 2.75px strokes, no per-point markers on the 35-point series,
no vertical gridlines; Forecasts' feature-importance chart confirmed the gridline-orientation fix
(`yaxis.showgrid: false`, `xaxis.showgrid` unset so Plotly's default applies); `ChartCard`
confirmed rendering at the page background color via computed style. The projection-palette
override's redundancy (§5.12.4) was confirmed by a live A/B — disabling it in the running app and
comparing the Scenario Comparison panels side by side — rather than assumed from the token math
alone.

#### 5.12.1 Root cause: the palette is saturated but not *light*

| | mean relative luminance | luminance range | mean contrast vs. its background |
|---|---|---|---|
| FT reference | 0.491 | 0.167 → 0.848 | **7.40:1** |
| This dashboard | 0.253 | 0.193 → **0.291** | 3.83:1 |

The nine categorical chart colours of the palette then in use are *highly* saturated (mean ~0.74,
higher than the reference's) but occupy a luminance band only **0.098 wide**; the reference spans
0.681. On a dark ground, perceived prominence tracks **luminance contrast**, not saturation — so a
saturated mid-tone palette authored for light backgrounds collapses to a uniform perceptual
mid-grey when reused on dark navy.

Two consequences, one already a filed complaint: charts look muted, **and** series are hard to
tell apart. That is the same root cause as §5.9's "projection palette lacks contrast between
countries" item, fixed there by widening *hues* in an app-level override
(`[data-chart-category='projection']`, `climate-dashboard-react/src/styles.css`). Widening
*luminance* in the base theme addresses both symptoms at once and likely supersedes that override
— confirmed as a follow-up after this ships, not assumed (see §5.12.4).

#### 5.12.2 Revised palette

Validated against the card background (`#1e2f52`), ordered brightest-first so the first-assigned
series are automatically most prominent. Two tokens were reshaped from the original proposal after
review caught a real problem: the first draft's `-03` ("mint," `#4ee0a8`) and `-09` ("rose,"
`#ff5c8a`) sat in the same hue family as this dashboard's own sentiment-positive (`#3ecf95`, ~1°
apart) and sentiment-negative (`#f36b84`, ~6° apart) tokens — exactly the "reads as good/bad news"
risk the draft's own constraint was meant to rule out, but never actually checked against the real
token values. Reshaped to an orchid/magenta pair (~308° hue, ~41° from both sentiment tokens and
every other categorical hue) at matching luminance targets, so the hierarchy is unaffected:

| token | hex | luminance | vs. card | vs. page |
|---|---|---|---|---|
| `-01` cream | `#ecf0f6` | 0.868 | 11.59:1 | 14.54:1 |
| `-02` lime | `#c3e86b` | 0.704 | 9.52:1 | 11.94:1 |
| `-03` orchid | `#eab8e4` | 0.574 | 7.87:1 | 9.87:1 |
| `-04` amber | `#ffb454` | 0.545 | 7.52:1 | 9.43:1 |
| `-05` cyan | `#5ecbf5` | 0.517 | 7.16:1 | 8.98:1 |
| `-06` violet | `#c89cff` | 0.433 | 6.10:1 | 7.65:1 |
| `-07` coral | `#ff8f6b` | 0.420 | 5.93:1 | 7.44:1 |
| `-08` sky | `#7aa5ff` | 0.383 | 5.46:1 | 6.85:1 |
| `-09` magenta | `#ff4ae7` | 0.319 | 4.66:1 | 5.85:1 |

Mean luminance 0.529, mean contrast **7.31:1** (FT reference: 7.40:1) — independently recomputed
from the raw hex values, not just carried forward from the proposal.

**Constraint:** §5.8 standardized green = decrease / crimson = increase for change metrics.
The categorical ramp must stay clearly non-semantic so a bright series color never reads as a
sentiment cue; the `-03`/`-09` reshape above exists specifically to satisfy this, having caught the
original proposal not actually satisfying its own stated version of this rule.

#### 5.12.3 `Chart` rendering defaults

| Aspect | Detail |
|---|---|
| Stroke width | `line: { width: 1.5 }` → **2.75px**. Reference measures ~3.3 CSS px; highest-impact single-line change after the palette |
| Markers on line charts | `mode: 'lines+markers'` with `marker: { size: 5 }` on every point competes with the strokes at 35 annual points × up to 10 countries. New `showMarkers?: boolean` per-series prop, defaulting to on only below a 10-point series (dense multi-country charts switch to pure strokes; sparse charts keep their markers unchanged) |
| Vertical gridlines | Neither axis set `showgrid`, so Plotly's `true` default applied to both. Gridlines now follow the **value** axis, not just `xaxis` unconditionally — Copilot caught that a hardcoded `xaxis.showgrid: false` breaks `orientation="h"` charts (categories on y, values on x, e.g. Forecasts' feature-importance chart), where it would have dropped the useful value gridlines and kept the useless category ones. Fixed with `showgrid: orientation === 'h' ? undefined : false` on `xaxis` (mirrored on `yaxis`) |
| Chart-card background | `paper_bgcolor`/`plot_bgcolor` are transparent, so the fix belongs to the card, not `Chart`. `ChartCard` overrides its own `<Card>`'s background component-token to the page background (`#121e35`) rather than the general card surface (`#1e2f52`), gaining ~1.8:1 extra contrast for every series at no cost to non-chart cards |
| Legend placement, title hierarchy | Both deferred — larger/independent changes than the rest of this release (see §5.12.4) |

#### 5.12.4 Sequencing

One `syena-design-system` PR carried the palette (5.12.2) and the `Chart`/`ChartCard` rendering
defaults (5.12.3) together. The app inherited the change with no code edits, but a full
visual pass across **all seven pages** confirmed no regressions, since every chart in the app
picked up new colors/strokes/markers/gridlines at once. One follow-up app-side decision after that
pass: `styles.css`'s `[data-chart-category='projection']` override (§5.9's fix for the same
contrast problem, scoped to Forecasts/Scenario Comparison) was retired in
an app change — confirmed redundant by a live A/B (disabling the
override in the running app and comparing the Scenario Comparison panels side by side), not
assumed from the token math alone. Legend-inside-plot and title-hierarchy items remain deferred,
optional, and out of scope for this release.

### 5.13 Climate Theme Variant

**Status: Parked — feature branch only, not merged.** A follow-on to Repositioning the
GHG dashboard's dark-theme identity from generic corporate navy to a climate-specific one, derived
from a third-party brand system (earth-green surfaces, seafoam/cooled-cyan accent, muted
categorical ramp).React-only, no `api`/`app.py` change.

Implemented as a genuinely separate theme (not a redefinition of the existing dark theme, which keeps its navy
surfaces and neon ramp for other consumers) on the branch `feature/8.1-climate-analytics-theme` of the design
system and of this repo — both pushed,
neither opened as a PR nor merged. Per explicit instruction, the whole thing was built and
previewed locally (feature branches only, `npm run dev` against a local API instance, no deploy)
so the result could be seen running before any decision to merge — the opposite of the
merge-then-verify-live sequencing every other release in this document used.

Three surface-lightness variants were tried live, in order: the original dark forest-green
derivation (surfaces luminance-matched to navy's own tokens, categorical ramp reshaped to avoid
the sentiment-green/red hue zones); a full light pastel/sage theme (read as too light once actually
seen running); a medium-toned sage between the two (surfaced a reproducible AG Grid rendering issue
— large paginated tables painted blank white despite correct computed styles, root cause not
isolated before the direction was abandoned). After comparing all three live, the decision was to
keep none of them and stay on the existing navy dark theme — both feature branches were left
at the original dark-green variant's file contents (not the medium-sage state) as the parked
record, rather than deleted.


### 5.14 Scenario Panel Legend Consistency

**Status: Shipped.** React-only.

`ScenarioComparisonPage.tsx`'s three Country Comparison panels (BAU/Moderate/Aggressive) set
`showLegend={i === 0}` on their `Chart` calls — only the first (BAU) panel got a static legend,
pushing its y-axis down relative to the other two and breaking horizontal alignment across the
row, worse on mobile. All three panels already show the same series info via `hovermode: 'x
unified'` on hover, so the static legend was redundant as well as inconsistent. Set to `false`
uniformly. Merged, deployed, and verified live: all three panels' axes now align.

### 5.15 Fixed-Position, Translucent Hover Tooltip

**Status: Shipped.**
React-only, affects every cartesian (line/bar/band) `Chart` instance app-wide.

Plotly's own `hovermode: 'x unified'` label box is positioned near the topmost active trace's own
y-pixel at the hovered x — it moves as that value moves across the series and flips sides near
the plot's edges, confirmed live on Scenario Comparison's 10-series charts to make some rows hard
to reach without re-hovering. Fixed by keeping Plotly's own hover hit-testing and spike
guideline intact, but suppressing only its label box's rendering (a CSS rule scoped to
`.hoverlayer > .legend`, confirmed against the live DOM as the correct, distinct class) and
substituting a React-rendered tooltip pinned to the chart's vertical middle — never moves,
follows the cursor horizontally with edge clamping, and scrolls internally if a series list is
taller than the chart. Copilot's review caught three real issues, all fixed before merge:
tooltip content was built via `innerHTML` string interpolation (a real HTML-injection risk for a
general-purpose component that doesn't control what callers pass as series names) — rewritten via
`createElement`/`textContent`; `pointerEvents: 'none'` made the intended scroll affordance
unreachable — fixed with pointer events enabled plus a grace-period delay before hiding on
`plotly_unhover` (an immediate hide loses the race the moment the cursor reaches the tooltip,
confirmed live); and a stale comment referencing the wrong file path.

Follow-up, found on manual verification of the live deploy: the tooltip's flat
`--static-layer-standard` background fully hid chart lines underneath it. Made translucent via the
existing `withAlpha` helper (first 0.85 opacity — still read as effectively opaque once actually
seen live; then dropped to 0.65, confirmed against the live site to clearly show chart lines
through the tooltip while text stays legible).

### 5.16 Static assets bypass the SPA fallback

**Status: Shipped.** `climate-analytics-platform` only, no `syena-design-system` change. The About page once linked a
presentation file served from `public/`; that link and the file have since been removed. The service-worker fix it
exposed is general and stays.

**The bug.** Clicking a plain `<a href>` to a static file in a new tab redirected to the Overview page instead of opening
the file. Root cause: `vite-plugin-pwa`'s generated `sw.js` registers Workbox's default `NavigationRoute` with no
`navigateFallbackDenylist`, so it intercepts *every* top-level navigation (`mode: 'navigate'`) — including a
`target="_blank"` click on a link to a real file — and serves the SPA shell instead, since the route cannot tell an app
route (`/historical`, `/about`, etc.) from a static asset.

**The fix.** In `vite.config.ts`, `workbox.navigateFallbackDenylist` excludes any path ending in a file extension from the
fallback (safe because every app route is extensionless): `/\.[a-zA-Z0-9]{2,5}(\?.*)?$/`. Workbox tests the denylist against
`pathname + search`, so the pattern tolerates an optional trailing query string; a bare `\.ext$` stopped matching, and the SPA
fallback fired again, the moment a cache-busting parameter was appended. The denylist (also covering the backend prefixes and
`/admin`) is built in `src/lib/basePath.ts` and unit-tested.

**Content types.** Neither `vite dev` nor `vite preview` sets a `Content-Type` for a `public/` file with an unrecognised
extension, so a browser with nothing registered for it may sniff the response and render it as text. `vite preview` is the
process the tunnel forwards to, so any header a file type needs must be set in `vite.config.ts`; none is needed today.

### 5.17 Animated Choropleth Time-Series

**Status: Shipped.**Turns the Overview world map from a
static latest-year snapshot into an autoplaying, scrubbable 1990–2024 sequence, synchronized with
the KPI/tier numbers so they read the actual totals for whichever year the map is currently
showing rather than a decorative 0→final count-up. Three PRs: a design system change (`colorRange`/
`animationFrame`/no-data trace on `Chart`, `Slider` keyboard nav, new `useReducedMotion` hook),
an app change (`GET /overview/world-map-series`, `co2_by_year`)
(the Overview page wiring itself).

**Architecture.** The color axis is pinned across every frame (`colorRange` → `zmin`/`zmax` +
`zauto: false`) — without this, an animated chart re-normalizes its color scale to each frame's
own min/max, hiding real magnitude growth behind constant-looking colors. Per-frame updates go
through a new `animationFrame` prop, applied via a direct `Plotly.restyle` in an effect isolated
from `Chart`'s main render effect — confirmed live (Storybook and, after deploy, production
itself) that this preserves a user's map zoom/pan exactly across a full ~23s animation run, while
the ordinary `Plotly.react` path a `series` prop change takes does not. The choropleth `series`
passed to `Chart` is memoized to the initial year only and must never change reference for the
component's lifetime, or the animation would both lose the user's zoom and pay for a full
re-render (hover handlers rebound, the resize `ResizeObserver` torn down/recreated) every tick.
`useYearAnimation` (new hook, `climate-dashboard-react`) owns `currentYear`/`isPlaying`,
autoplays on mount, and — gated on the design system's live-subscribed `useReducedMotion` hook —
pins at the final year with Play disabled (manual scrubbing still works) when
`prefers-reduced-motion` is set. All Countries/Expanded's per-year KPI totals come from the API's
new `co2_by_year` field; Selected is summed client-side from the same `world-map-series` payload
restricted to the current selection, since re-fetching it per selection change would defeat the
point of a selection-invariant, fetch-once endpoint. **The World-total change removed `co2_by_year`:** it was
identical (to 1e-16 on the real data) to the sum of that same payload, and once the Landing page moved
to the World total nothing needed it, so every tier is now summed client-side from `world-map-series`.

**Two corrections found by verifying against the real data before implementing, not assumed from
the original draft spec:**
- **9 no-data countries, not 6.** The original draft claimed only 6 countries (`CXR, ERI, FSM,
  MHL, NAM, TLS`) have any missing year, all resolved by 1995. Verified against the actual OWID
  data: three more — Monaco, San Marino, Vatican City — report **zero** CO₂ data across the
  *entire* 1990–2024 range, not just an early-1990s gap. No code change was needed (the no-data
  trace design handles any number of always/sometimes-null countries generically), but the
  world-map-series loader's docstring documents the real figure.
- **A literal-zero value breaks a log-scaled floor.** Antarctica reports genuine `0.0` CO₂ for
  2008–2024 (real, not missing — it has a real ISO-3 code and passes the `iso_code.notna()`
  filter same as every other entity). `log10(0)` is undefined, so `WorldMapTimeSeries.value_range`
  excludes exact zero from its floor, using the smallest genuinely positive value instead
  (confirmed: `0.004` Mt, not `0.0`) — otherwise a zLog-scaled `colorRange` would compute a null
  `zmin`.

**Copilot's review of the design system change caught two real issues, both fixed before merge:** (1) the
same zLog-guarded log10 transform applied to `colorRange`'s bounds could itself produce a `null`
`zmin` if a caller passed a non-positive lower bound (e.g. a naive `colorRange: [0, max]`) —
Plotly's behavior with `zmin: null` alongside `zauto: false` is undefined and could silently
re-enable auto-scaling, defeating the point of pinning the range at all; fixed with a defensive
floor (`Number.MIN_VALUE`) distinct from the per-data-point transform (where `null` legitimately
means "no color for this point"). (2) The no-data trace's existence was decided once, at the
initial `Plotly.react` call, based on whether *that* render's `colorValues` happened to contain a
null — an animated choropleth whose first frame was fully populated would permanently lose
no-data highlighting for every later frame that did introduce a gap, since `animationFrame`'s own
effect never re-runs the trace-construction code. Fixed by always constructing the trace (with
empty `locations` when there's nothing to highlight yet — costs nothing, renders nothing). Both
re-verified live (Storybook `ChoroplethAnimated` story + `Plotly` state inspection) before the
re-review came back clean.

**Verified live after deploy** against `labs.syena.io/app-prefix` (service worker and
Cache Storage cleared first, per the standing deploy-verification practice): the map animates
1990→2024, zoom held exactly across the full run, `world-map-series` fetched exactly once per
page load regardless of country-selection changes (confirmed via network inspection, both
pre-deploy against the real API and post-deploy against production), Namibia (a real early-1990s
no-data country) renders in the muted no-data gray at 1990 and resolves to real data by the
mid-90s, and the KPI/tier numbers settle to the exact figures the API returns (218 countries /
37,398 MtCO₂ / +68.6% for All Countries at 2024, matching the API response byte-for-byte). Console
clean throughout.

**Follow-up: decade-stepped autoplay, not year-by-year (an app change).** Shipped the same day, prompted by direct feedback after using the year-by-year version
live: annual change is gradual enough to be hard to notice while autoplay steps through it one
year at a time, whereas jumping decade to decade (1990, 2000, 2010, 2020, then 2024) makes the
trend obvious at a glance. `useYearAnimation` now autoplays through a fixed stop list — `minYear`,
every decade boundary after it, then `maxYear` — instead of incrementing by 1 each tick; manual
scrubbing (the `Slider`/`seek()`) is completely unaffected, since it was already independent of
whatever stepping scheme autoplay uses and still allows any year in range. Resuming Play after a
manual seek advances to the next stop *after* wherever the user left off (e.g. seek to 2015, hit
Play → next stop is 2020), not the next index in the stop list. Dwell time per stop raised to
1800ms (from 600ms/year) — 5 stops instead of 35 means total autoplay time actually *drops* to
~9s (from ~21s) despite each stop lasting 3× longer, while giving both the map's color jump and
the KPI count-up time to register before the next stop. (Further tuned in a same-day follow-up,
see below.)

Implementing this surfaced a genuine one-tick lag in the original (year-by-year) design, invisible
at 35 roughly-one-second ticks but obvious at 5 stops of 1.8s each: `isPlaying` only flipped to
`false` the tick *after* reaching the final stop, not on arrival, so the Play/Pause control read as
stale for a full extra dwell period after the animation had visibly finished. Fixed by stopping the
instant the final stop is reached (a separate effect keyed on `currentYear` reaching the last
stop), verified live: the button now flips back to "Play" immediately when the map lands on 2024,
both on `localhost` against the real API and post-deploy on `labs.syena.io`. Copilot's review
was a clean pass, no comments.

**Second follow-up: separate the KPI count-up duration from the autoplay interval (same day).** Reported live immediately after that shipped: the KPI numbers didn't have time to sit
still before the slider advanced, since the count-up's own duration and the autoplay tick interval
were the same constant (both 1800ms) — the numbers were still easing right up until the next jump
fired. Split into two constants: `KPI_COUNT_UP_MS` (1200ms, how long the count-up itself takes) and
`ANIMATION_STOP_MS` (4200ms, total dwell per stop, passed to `useYearAnimation`'s `intervalMs`). The
~3s gap between them is genuine settled, fully-readable time before the next stop. No Copilot
review requested for this small a change, per explicit instruction. Verified live pre- and
post-deploy across multiple real decade stops (1990/2000/2010/2024), each showing correct settled
figures matching the API exactly.

**Third follow-up: shorten the dwell time (same day).** The ~3s settled hold the second follow-up
introduced turned out to read as too long a pause once seen live. `ANIMATION_STOP_MS` tuned down
from 4200ms to 2400ms (`KPI_COUNT_UP_MS` unchanged at 1200ms), leaving a ~1.2s settled window per
stop. Committed and pushed directly to `main` per explicit instruction — no feature branch, PR, or
review for this one. Verified live post-deploy: multiple real decade stops still settle to the
correct figures, Play/Pause still flips back immediately on reaching 2024, console clean.

**Fourth follow-up: 5-year steps, no KPI count-up (same day).** Two changes requested directly
together: step every 5 years instead of every 10 (`STEP_YEARS = 5` in `useYearAnimation`,
`computeDecadeStops` renamed `computeAutoplayStops` since "decade" no longer describes it — for
the real range this produces `[1990, 1995, 2000, ..., 2020, 2024]`, 8 stops instead of 5), and
drop the KPI count-up animation entirely — the tier numbers (Countries/CO₂/% Change) now snap
directly to their new value in step with the map rather than easing toward it, since at a 1200ms
tick interval the count-up was either lagging visibly behind the map or still mid-ease when the
next tick fired. `KPI_COUNT_UP_MS` removed; `ANIMATION_STOP_MS` set to 1200ms. `CountUpText`
itself and its accessibility handling (aria-hidden animated span + visually-hidden true-value
span) are untouched and still used for the two KpiStat cards elsewhere on the page (Fastest
Growth/Largest Reduction), which count up once from the initial page load and were never tied to
`currentYear`. `useYearAnimation.test.ts` rewritten for 5-year steps; `OverviewPage.test.tsx`'s
tier-number assertions changed from asserting 2 occurrences (the old aria-hidden/visually-hidden
pair) to 1, since these three metrics no longer render through `CountUpText` at all. Committed and
pushed directly to `main` per explicit instruction. Verified live pre- and post-deploy: confirmed a
genuine 5-year stop mid-run (e.g. landing on 2005/2000), correct settled figures with no animation
lag, clean finish at 2024, console clean.

**Fifth follow-up: richer color palette.** Reported live: the visual difference between 1990 and
2024 wasn't clear enough. `colorRange` itself is deliberately pinned to the true global min/max
across the whole animation (§5.17.2) and had to stay that way — widening or narrowing it would
reintroduce the per-frame color re-normalization problem that prop exists to prevent, and most
countries, most years, sit in the same middle band of that fixed range regardless. The actual
issue was that `MAGNITUDE_SCALE`'s old 3-stop interpolation (pale cream → orange → deep red) gave
that middle band almost no color resolution, so a country's value doubling over the animation
often produced only a subtle shift within a near-uniform orange. Replaced with ColorBrewer's
YlOrRd 9-stop sequential palette (pale yellow through orange to deep maroon) — same `colorRange`,
same `zLog` transform, far more graduated color across the values that actually vary year to year.
Verified live pre- and post-deploy comparing 1991 directly against 2020/2024: countries that were
pale yellow/light orange early in the range now read as visibly, distinctly deeper red/maroon
later on.

**Sixth follow-up: slider range labels and a moving current-value label.** Requested directly:
indicate the year slider's start/end years, and show a label that moves with the thumb as it plays
or is scrubbed. `syena-design-system`'s `Slider` gained two new opt-in props: `showRangeLabels`
(renders `min`/`max` below the track's two ends) and `showThumbValue` (a small floating label
above the thumb, positioned via the same `pct` calculation the thumb itself already uses, so it
tracks live regardless of whether the value changes via drag, keyboard, or — as here — autoplay).
Both additive to the existing `showValue` (a static line above the track), not a replacement.
an app change wired both into the Overview page's year `Slider`. A
same-turn follow-up then removed the old static "Year ... 2024" value next to the label
(`showValue={false}`), reported as redundant once the moving label shows the same number in
context. Both PRs reviewed via the `copilot-review-loop` skill — both came back clean, no findings
(the design system's review noted one harmless redundancy, an unneeded explicit `position: relative`
already set by the vendor CSS, no action needed). Verified live pre- and post-deploy: the moving
label tracks the thumb correctly through a full autoplay run with no clipping at either range
extreme (1990/2024), no layout clash with the Play button or `ChartCard` title, and the static
value label confirmed removed.

### 5.18 Overview Headline Sentence, Compressed Tier Panel, Slider Touch Target & No-Data Hover

> **Update (Oct 2026):** Top Movers and % Change moved to Historical Trends (§5.31).

**Status: Shipped.** Bundles two unrelated efforts from the same review pass under one release,
following the precedent set by §5.9 — no dependency between them and no shared code,
but no reason that requires separate release numbers either.

**5.18.1–5.18.2 (an app change, React-only).** Added a one-sentence,
data-derived headline to the Overview page's hero row, placed above a compressed tier table inside
the existing right-hand column rather than as a new full-width section — keeping page height flat
after prior releases (the 2/3-map/1/3-KPI restructure) fought it down. Deterministic string
templating from `top_movers`, explicitly not an LLM call: this project verifies every number before
stating it, and free-form generation can't be unit-tested for factual correctness the way a
template can. New `src/lib/overviewHeadline.ts` derives `absGrower`/`pctGrower`/`mostStable`/
`decliners` itself via hand-rolled `maxBy`/`minBy` (no `lodash` in this project) rather than
trusting `top_movers`' given sort order, which is a server-side contract not encoded in the TS
type. Handles the edge cases the draft flagged — `absGrower === pctGrower` collapses to one clause,
zero decliners drops the final clause, fewer than 4 usable rows suppresses only the "most stable"
clause, ties resolve deterministically — plus one the draft didn't call out: exactly one decliner
needs its own singular-wording branch, not the plural template with an empty second slot. Labeled
with a "Since 1990" eyebrow so it doesn't appear to describe whatever year the adjacent, user-
scrubbable animated map happens to be paused on.

Gated on `selected.length > 0`, a correctness fix over the original draft: `top_movers` reflects
the server's default selection even when the local `selected` array is empty, which would
otherwise narrate a phantom selection right next to the "Select at least one country" warning —
the same guard the Selected tier row already used.

`TierSummaryPanel` recompressed from three per-tier cards (with a per-tier icon column) to a single
`Table`, freeing the vertical space the headline needs — direct precedent for exactly this shape
already existed in this file's own history (`47c6e3d`, later reverted to cards in `a4d3967` for
unrelated reasons). `TierRow` needed its `[key: string]: unknown` index signature back (`Table`'s
own generic constraint), the same fix made once before (`bf84e76`) and dropped when cards replaced
the table (`940ccb9`).

Copilot's review came back clean — one cosmetic observation (a positive-but-near-zero
`mostStable` value reads as "stayed comparatively flat," which is mildly odd wording for a country
that still grew) was confirmed to be exactly this section's own specified algorithm and template
wording, not a deviation, so left as-is. 9 new `overviewHeadline.test.ts` cases plus 3 new/updated
`OverviewPage.test.tsx` assertions. Verified live pre- and post-deploy: the headline matches this
section's own hand-verified example (China +9,806 MtCO₂/+452.5%, United States −4.4%, United
Kingdom/Germany steepest declines at −48.0%/−45.7%), disappears at 0 selected countries and
reappears on reset, and the compressed table doesn't stretch the hero row past the map's own height
(`alignItems: 'stretch'` would otherwise reintroduce the dead-space problem §5.10 fixed).

**5.18.3–5.18.4 (a design system change).** Two independent, small fixes, bundled in one PR since
neither shares code or has an ordering dependency:

- **Slider touch target.** The slider thumb was 16×16 at rest, 20×20 on `:hover` — both
  below WCAG 2.2 §2.5.8's 24×24 CSS px minimum, and `:hover` doesn't help keyboard or touch users
  reach even that still-failing size. Fixed in `overrides.css` (not the vendored CSS directly, per
  this repo's own convention) by raising the resting size to 24×24 and matching `:hover` to the
  same value so hover is a no-op rather than a shrink — following the exact template of this same
  file's existing tag remove-button WCAG fix, but landing at 24×24 rather than that
  fix's own reasoning for staying small: the slider thumb sits alone on open track space, not
  crowded against sibling controls the way a tag's remove button is. New Storybook `play` assertion
  (`getBoundingClientRect() >= 24×24`) — no existing story asserted thumb pixel size before this.
- **No-data hover text.** `Chart`'s no-data choropleth trace used `hoverinfo: 'skip'`, giving
  no-data countries a silent, uninformative hover. Replaced with an explicit `hovertemplate`
  ("No data reported" by default), extracted to a new `noDataHovertemplate()` helper in
  `chartMath.ts` (this file's own established home for `Chart`'s Plotly-free pure logic, so it's
  unit-testable without pulling in `plotly.js-dist-min`) and a new optional `ChartSeries` field,
  `noDataHoverText`, for callers that want a more specific label than the generic default.

Copilot's first review attempt failed at the infrastructure level ("the job was not acquired
by Runner of type hosted even after multiple attempts") rather than completing — re-requested;
the second attempt reviewed all 6 changed files cleanly, no comments. Consuming apps need no code
change for either fix: `climate-dashboard-react`'s `vite.config.ts` aliases `syena-design-system` straight
to its source (no `main`/`exports`/version to bump), so both land the moment `syena-design-system`'s
`main` is merged.

Verified live pre- and post-deploy (`labs.syena.io/app-prefix`, service worker/Cache
Storage cleared first): the Overview year slider's thumb measures exactly 24×24 via
`getBoundingClientRect()`, and the no-data (gray) countries' Plotly trace carries the new
`"%{location}<br>No data reported<extra></extra>"` hovertemplate in place of the old silent
`hoverinfo: 'skip'`.

**Follow-up (an app change):** two issues found in live review of
the just-shipped panel. First, the "Since 1990" eyebrow and the headline sentence itself both
stated the timeframe — fixed by dropping the inline "since 1990" from the sentence now that the
eyebrow carries it alone. Second, the compressed table's Tier column gave "Expanded (Coverage +
≥100 Mt)" 133px against a measured 204px needed, clipping to "Expanded (Cover..." and losing the
coverage/materiality qualifier that tier's whole definition rests on — fixed by replacing the
single 4-column table with a full-width tier-name heading per row above a compact 3-column metric
strip, giving the name the panel's entire width to wrap into. Copilot's review came back
clean. Verified live pre- and post-deploy via direct DOM measurement (`scrollWidth`/`clientWidth`
equality, not just visual inspection): zero truncated elements, zero redundant "since 1990"
occurrences in the rendered sentence.

#### 5.18.5 Decouple the headline sentence from the country picker (Shipped)

The headline read `top_movers`, computed from whichever countries are `selected` in the picker —
so it silently changed (and could read as inconsistent) the moment a user changed the selection,
since it sits above the fold, easy to miss re-reading. Prompted by a direct question about what
the headline was actually describing: "whatever's currently selected," correct today only because
the picker's default happens to coincide with a sensible story.

New API field, independent of `selected`: `headline_movers`, a fixed top 10 sovereign countries by
absolute latest-year CO₂, computed from `df_all`/`df_map` (the same selection-invariant universe
`world_map` already uses), never `df_selected`. `top_movers` is completely untouched — still
computed from `selected`, still backing the separate Top Movers cards/chart below the fold, which
correctly keep reacting to the picker.

`buildHeadlineSentence` gained a required `scope` parameter — the caller supplies the framing
clause ("the top 10 emitters by 2024 output"), fused via a comma splice onto the sentence's first
clause ("Among {scope}, {country} has grown the most..."). Kept out of the pure function for the
same reason the "Since 1990" eyebrow already is: a wording concern, not a derived fact, so the
function's output stays independently testable. The `selected.length > 0` guard on the headline —
previously needed because `top_movers` reflected the server's default selection even when
`selected` was empty — is removed entirely, since `headline_movers` no longer depends on the
picker at all; the headline now stays visible even at 0 selected countries.

Verified against real 2024 OWID data before implementing: the true top 10 emitters (China, United
States, India, Russia, Japan, Indonesia, Iran, Saudi Arabia, South Korea, Germany) is not
`FEATURED_COUNTRIES` — the United Kingdom drops out of the headline entirely (its 48% decline was
only ever there because it's in the curated `FEATURED_COUNTRIES` list, not its raw tonnage);
Germany becomes the steepest decliner; Russia (−29.8%) enters in the UK's place.

Copilot's review came back clean, no findings. Two new backend tests:
`test_overview_headline_movers_unaffected_by_countries_param` (the load-bearing regression proof —
mirrors the existing `world_map` invariance test) and
`test_overview_headline_movers_ordering_and_top_n_cap` (a dedicated 12-country fixture proving the
`TOP_N_HEADLINE` cap actually excludes the 11th/12th-largest emitters). Verified live pre- and
post-deploy (`labs.syena.io/app-prefix`, service worker/Cache Storage cleared first):
headline text confirmed **byte-identical** before and after deselecting every country in the
picker (the core fix); stays visible at 0 selected; the below-the-fold Top Movers section confirmed
still reacting to the picker (United Kingdom still shown there, unaffected); console clean.

#### 5.18.6 Highlight country names and color values in the headline (Shipped)

Requested directly: highlight the countries named in the headline sentence, and color the numeric
values using this app's existing color-coding convention. That convention already exists —
`TierSummaryPanel`'s % Change column colors an increase `NEGATIVE_COLOR` (more emissions is bad)
and a decrease `POSITIVE_COLOR` (less is good) — so the fix is to apply the same rule to the
headline rather than invent a new one.

`buildHeadlineSentence` changed from returning a plain string to a `HeadlineSegment[]` — tagged
`text`/`country`/`value` pieces, with a derived `sentiment: 'positive' | 'negative'` on each value
segment (whether the underlying number is an increase or decrease). The actual color choice stays
a rendering concern, applied by `OverviewHeadline` from `sentiment` — the same wording/derivation
split this file already used for the "Since 1990" eyebrow and the `scope` parameter (SPEC.md
§5.18.5): the pure function states facts, the component decides how to present them. A new
`headlineSegmentsToText` helper flattens segments back to plain text for tests; confirmed
byte-for-byte identical to the prior string output for every existing test case, so this was a
pure structural refactor, not a wording change.

`OverviewHeadline` renders `country` segments as `<strong>` and `value` segments with an inline
`color` based on `sentiment`. Existing exact-string test assertions on the rendered sentence broke
(the text is now split across multiple DOM nodes, not one text node) — replaced with a custom
matcher checking the `<p>`'s full `textContent`, plus new assertions confirming specific country
names render as `<strong>` and specific values carry the correct color via `toHaveStyle`.

Copilot's review posted no comment at all — confirmed this was a genuine clean pass, not
silence masking an infrastructure failure (the exact failure mode seen on §5.18.3–5.18.4's PR),
by checking the `copilot` check-run's `conclusion` field directly: `success`, not `cancelled`.

Verified live pre- and post-deploy (`labs.syena.io/app-prefix`, service worker/Cache
Storage cleared first): country names render bold, increase values (China's absolute change,
India's growth rate) render red, decrease values (United States, Germany, Russia) render green,
visually consistent with the tier table's own coloring; console clean.

### 5.19 Per-Page "Jump To" Navigation (Shipped)

**Status: Shipped.** A design system change plus an app change. A
small in-page anchor-link row under each of the six main pages' `<h1>`, letting a user jump
straight to a below-the-fold section instead of scrolling — Overview and Forecasts each have 3–5
sections; the rest have 2–4.

**Reuse over new-build.** The draft spec called for a new `Chip`-based `JumpNav` component. Before
implementing, research found `syena-design-system` already shipped an unused `JumpLinks` component
(`src/components/JumpLinks/JumpLinks.tsx`, exported from `src/index.ts`, real vendored CSS,
confirmed zero usages in either repo) built for exactly this purpose, styled as underline tabs
rather than pill chips. Presented as an explicit choice; reusing `JumpLinks` was selected —
eliminating the need for the `Chip` `href` variant the draft also called for.

**`syena-design-system` changes.** `ChartCard` gained a passthrough `id?: string` (the
underlying `Card` already forwarded `id` via `{...rest}`, so this was a one-line addition).
`JumpLinks`' `JumpLinkItem` gained an optional `onBeforeJump?: () => void | Promise<void>`, awaited
before scrolling — used by Forecasts to force-open a collapsed `Accordion` panel before jumping
into it. The click handler mirrors `SidebarNav`'s existing interception guard (a modified click —
ctrl/cmd/shift/alt — or a non-primary mouse button is never intercepted, so "open in new
tab"/"copy link address" keep working natively). A new exported `scrollToJumpTarget(id, opts)`
helper factors the scroll/focus logic out for reuse by the consuming apps' own hash-on-load effect.
`Accordion` gained an optional controlled `openIds`/`onOpenChange` pair (additive; the sole
existing consumer, `ForecastsPage`, was fully uncontrolled and unaffected).

Copilot's review found one real bug: the click handler's `e.preventDefault()` (needed to run
the scroll/focus sequence instead of a native jump) meant the URL hash never actually updated,
breaking "copy link address" and back-button behavior. Fixed by adding a `window.history.pushState`
call after the scroll. A Storybook `play`-function test asserting a modified click is *not*
intercepted reproducibly crashed the Storybook/vitest browser-mode test runner (root-caused via
bisection to a real native hash-navigation completing inside that specific test harness, not a bug
in the interception-guard code itself, which is a direct port of `SidebarNav`'s already-shipped
logic) — dropped that one story, documented why in a code comment, and covered that behavior via
live browser verification instead.

**`climate-analytics-platform` changes.** All six pages (Overview, Historical
Trends, Country Profile, Forecasts, Scenario Comparison, Data Explorer) render a `<JumpLinks>` row
under their `<h1>`, plus a new shared `useJumpToHashOnLoad` hook so a bookmarked/shared `#anchor`
URL lands on the right section once data resolves, not just at the page top. For three pages
(Historical Trends, Scenario Comparison, Data Explorer) the target `<h2>` headings were already
unconditionally rendered, so no refactor was needed. Overview was the exception: its "By Country"
and "% Change" sections previously had their entire heading-and-content block inside the
`selected.length === 0` ternary — refactored to match the pattern the other pages already used
(heading outside the guard, only the chart/content beneath it conditional), the same pattern
Historical Trends already established. A side effect: the "Select at least one country." warning
now renders once per gated section (2×) instead of once — a deliberate, accepted behavior change.

Forecasts is the special case: 3 of its 5 jump targets live inside a collapsed-by-default
`Accordion`. Each of those `JumpLinkItem`s' `onBeforeJump` opens its panel via `Accordion`'s new
controlled `openIds`; `JumpLinks` awaits that, then a double-`requestAnimationFrame` settle (to let
the panel's DOM mutation actually lay out) before measuring scroll position.

Copilot's review found one real bug: `useJumpToHashOnLoad(true, ...)` on Forecasts fired
immediately on first render — before the 3 accordion-backed targets' data (and therefore the panel
elements themselves) existed in the DOM — so a bookmarked `#model-comparison-accordion-panel` URL
silently no-opped. Fixed by resolving the hash against a `PANEL_TO_ACCORDION_ID` map at mount,
opening the matching panel once its data loads, and only then letting the hash-jump hook fire;
`#forecast-chart`/`#forecast-summary` (always in the DOM from first render) keep firing
immediately. Added a regression test and verified the fix live pre-deploy.

A genuine test-infrastructure bug was found and fixed along the way, unrelated to the feature
itself: `vi.unstubAllGlobals()`, copied into five page test files' `afterEach` from
`useCountUp.test.ts`'s established pattern, also wiped the global `ResizeObserver` stub
`src/test/setup.ts` establishes once per file for `syena-design-system`'s `DataTable` — breaking every
`DataTable`-rendering test after the first in each file. Confirmed via `git stash` bisection that
this was a real regression, not pre-existing flakiness; fixed by dropping the blanket unstub (each
file's `beforeEach` already re-stubs `matchMedia` fresh, so nothing else needed cleaning up).

Verified live pre- and post-deploy (`labs.syena.io/app-prefix`, service worker/Cache
Storage cleared first, both `syena-design-system` and `climate-dashboard-react` checkouts fast-forwarded
on the Mac Mini, `vitepreview` rebuilt/restarted — no `api/` change, `uvicorn` untouched): all six
pages' jump rows render the correct labels/hrefs; clicking scrolls to and focuses the right target;
keyboard Tab+Enter activation works; a fresh page load with a `#anchor` already in the URL lands on
the right section once data resolves; Forecasts' 3 accordion items visibly open their panel before
the scroll lands, confirmed directly on the exact bookmarked-URL case the review caught
(`/forecasts#model-comparison-accordion-panel`); jump-link `href`s resolve to real, copyable anchor
URLs.

### 5.20 Floating "Back to Top" Button (Shipped)

**Status: Shipped.** A design system change plus an app change.
Requested directly, as a companion to §5.19's jump nav: a floating button that appears once the
user has scrolled below the fold and, on click, returns to the top of the page. Unlike §5.19, this
is page-agnostic — the same behavior on every page — so it needed exactly one new `syena-design-system`
component plus one wiring point in `climate-dashboard-react`'s shared `App.tsx` shell, not six
per-page integrations. Confirmed no existing vendored CSS or unused component covers this (unlike
§5.19's `JumpLinks` find) — this one was a genuine new build.

**`syena-design-system`: new `BackToTop` component.** Composed from the existing `Button` (`iconOnly`,
`fullRadius`, `iconLeft="chevron-up"`, `variant="primary"`) rather than custom-styled from scratch
— `iconOnly` + `fullRadius` together already render a circular icon button. Wrapped in a `position:
fixed` container, bottom-right, respecting the same `env(safe-area-inset-*)` handling `App.tsx`
already applies at the shell level; `z-index: var(--syn-layer-modal)` to clear the sidebar
nav's own z-index, the same fix `ChartCard`'s expand overlay already needed for the same reason.
Visibility toggles on a plain `window` `scroll` listener once `window.scrollY` exceeds a `threshold`
prop (default 400px) — no `requestAnimationFrame` throttling, unlike an earlier draft of this
component: live Storybook testing showed rAF callbacks can go unfired in a backgrounded/non-visible
test-runner tab, so the simpler direct `setState` call is both correct and more testable.

**A real cross-browser scroll bug, found and fixed before merge.** The original implementation
called `window.scrollTo({ top: 0, behavior })` directly, mirroring the plan's draft. Live testing
turned up that `window.scrollTo({ behavior: 'smooth' })` does not reliably animate in some browser
contexts this app runs in — confirmed via direct `scrollY` polling, the call was a complete no-op
under `'smooth'` while `behavior: 'auto'` worked instantly and correctly every time. `Element.
scrollIntoView({ behavior: 'smooth' })` — the mechanism `scrollToJumpTarget` (§5.19) already
uses — did not share this problem. Fixed by having `BackToTop` require callers to pass a real
element id via `targetId` and call `scrollToJumpTarget(targetId, { reduceMotion })` directly rather
than scrolling the window itself; `targetId` is optional in the type but effectively required in
practice (the one real caller always has a landmark to point at), with an instant, non-animated
`window.scrollTo(0, 0)` retained only as a fallback if it's omitted.

**Two more issues found by Copilot's review, both real.** First: activating the button via
keyboard (Enter/Space while focused) and landing back below the visibility threshold would unmount
the button — `if (!visible) return null` — while it still held keyboard focus, silently dropping a
keyboard user's focus into the void. Fixed with a `focusWithin` state (`onFocusCapture`/
`onBlurCapture`) that keeps the button mounted as long as it still contains focus, independent of
`visible`. Second, smaller: a Storybook story's `window.matchMedia` override (forcing reduced
motion for deterministic testing) was applied at render time with no teardown, leaking into
subsequent stories in the same test run — fixed with proper `beforeEach`/`afterEach` story hooks.
Both fixes were pushed by Copilot directly to the PR branch; verified correct and merged in
alongside this session's own `scrollToJumpTarget` change (the two touched adjacent but
non-overlapping code, reconciled by hand where the same story file needed both).

**`climate-analytics-platform`: one line in `App.tsx`.** `<BackToTop targetId="main-content" />`
added once to the shared app shell (outside `<Routes>`), reusing the same `<main id="main-content"
tabIndex={-1}>` element `App.tsx`'s existing route-change focus-management effect already targets
— a "back to top" click lands focus in the same place an in-app navigation already does. No
`App.test.tsx` was added: `BackToTop`'s own behavior is already covered by its Storybook stories in
isolation, and the one-line wiring itself was verified via live browser testing rather than a new
test file that would need to mock the app's full page/routing/API surface just to check one
declarative line.

Sequencing followed the plan: the design system change landed first, the app change second. Live verification (dev server first, then production with service worker/Cache
Storage cleared) confirmed: the button is absent at the top of the page and appears once scrolled
past the threshold; clicking it moves focus to `#main-content`, confirmed via direct
`document.activeElement` inspection since real smooth-scroll-animation completion isn't reliably
observable through this session's own browser-automation tooling (a limitation of that tool in this
session, not of the shipped code — the underlying instant/`'auto'` scroll path, which the automation
tool *can* observe reliably, was separately confirmed correct). Deploy pulled `syena-design-system` before
`climate-dashboard-react` on the Mac Mini, since the app's build failed against a stale
`syena-design-system` checkout missing the new export — the same dependency-ordering lesson §5.19's deploy
already established.

**Post-ship bug report and fix (`syena-design-system` PR, `fix/5.20.1-back-to-top-scroll-event`).**
Reported directly: on Country Profile, clicking a `JumpLinks` link ("Emissions"/"Per Capita")
scrolled the page but the button never appeared; same on Data Explorer's "Summary Statistics".
Reproduced live and root-caused precisely: `Element.scrollIntoView()` — the mechanism
`scrollToJumpTarget` uses — moved `window.scrollY` genuinely past the button's threshold, but fired
**zero** native `scroll` events on `window`, confirmed via a counting listener attached before the
call. `BackToTop`'s visibility toggle is a passive `scroll` listener with no other trigger, so it
never re-checked `scrollY` and never became visible — a bug in `scrollToJumpTarget` itself (shared
by every `JumpLinks` click across all six pages, not something specific to Country Profile or Data
Explorer), not in `BackToTop`'s own logic, which is why it hadn't surfaced during this release's own
verification: that testing exercised `BackToTop`'s click handler and visibility threshold in
isolation, never a *different* component's navigation making it visible.

Fixed in `scrollToJumpTarget` itself: dispatches a synthetic `scroll` event on `window` immediately
after calling `scrollIntoView` (covers the reduced-motion/instant case, where the position is
already final), and once more on the native `scrollend` event (covers the default smooth case, once
the animation has genuinely settled) — `scroll` listeners re-read `window.scrollY` fresh each time
they fire, so a synthetic event carrying no real position data is sufficient to make them re-check.
Fixed at the shared utility rather than inside `BackToTop`, since any other future passive
scroll-position observer would have hit the identical bug.

Verified the root cause and the fix directly in a real browser (not the Storybook test harness,
which — confirmed separately — does not reproduce the missing-event behavior at all, so a
Storybook-only regression test could not discriminate fixed from unfixed): a counting `scroll`
listener recorded 0 events across a genuine `scrollY` change from a raw `scrollIntoView` call;
manually dispatching a synthetic `scroll` event immediately after made a real `BackToTop` instance
become visible. A Storybook regression test was still added (`BecomesVisibleAfterAJumpLinksNavigationElsewhere`,
simulating a `JumpLinks`-style external `scrollToJumpTarget` call and asserting `BackToTop` reacts)
for documentation and as a partial guard, with this environment-specific limitation noted directly
in the test file rather than presented as a self-sufficient regression proof.

Deployed and verified live post-deploy (`labs.syena.io/app-prefix`, service
worker/Cache Storage cleared first): confirmed the deployed JS bundle actually contains the fix
(fetched and grepped for the `scrollend` token); attached a fresh counting `scroll` listener and
clicked a real Country Profile `JumpLinks` link, confirming the fix's synthetic dispatch genuinely
fires on a real click against production, not just in isolated testing. Full end-to-end
confirmation that the button visually appears after a real smooth-scroll animation completes
wasn't independently re-observable through this session's own browser-automation tooling — the
same pre-existing environment limitation already noted above for this release's initial
verification — but every other link in the causal chain (event fires → listener re-checks →
`BackToTop` becomes visible once `scrollY` crosses the threshold) was directly confirmed correct.

**Second post-ship bug report, with a screen recording: jump targets near the bottom of a page
undershoot the top.** Reported directly: clicking a `JumpLinks` link on Country Profile still left
part of the previous section visible above the target. Root-caused with exact scroll-geometry
math against production, independent of any animation-timing ambiguity: Country Profile's
`#key-stats` needs `958px` of scroll to reach the top, but the page's total scrollable range is
only `732px` — a `226px` undershoot the browser silently clamps to, no matter how the scroll is
triggered. The same shortfall (also `~226px`) reproduced identically on Data Explorer's
`#summary-stats` and (`116px`) on Overview's `#pct-change` — every page's *last* jump target,
confirming this isn't page-specific but a structural consequence of "not enough page left below
the target to scroll it flush to the top."

Fixed in `scrollToJumpTarget`: before scrolling, compute the shortfall (target's document-relative
position minus the page's current max scroll position) and, if positive, temporarily append an
`aria-hidden` spacer giving just enough extra scrollable room, removed once the scroll settles (on
the smooth path, `scrollend` with a 1s fallback timeout; on the reduced-motion/instant path, a
double `requestAnimationFrame`, not immediate synchronous removal — confirmed live that removing
the spacer in the same tick races the browser's own layout update and reintroduces the exact
undershoot the fix exists to prevent). Never adds visible empty space during a normal scroll-down;
only for the brief duration of an anchor jump that actually needs it.

Copilot's review caught one real correctness gap — the shortfall was measured via `el.offsetTop`,
relative to the element's `offsetParent` rather than the document origin, wrong for any target
inside a positioned ancestor (not currently true of any target in this app, but a latent bug
waiting for one) — fixed by switching to `getBoundingClientRect().top + window.scrollY`. Its
second suggestion (remove the spacer synchronously for the reduced-motion path rather than waiting)
was tried and found to be a real regression, caught by the same regression test the fix itself
added: reverting to synchronous removal made the test fail at the *original* unfixed shortfall
value. Landed the double-rAF approach instead.

Added a regression test (`ClickScrollsFullyToTopEvenNearPageBottom`) confirmed to genuinely
discriminate, unlike the earlier scroll-event fix's test — reverting the fix and re-running was the
same check used both times, but this time it actually failed without the fix (at the exact
shortfall amount) and passed with it, in Storybook's own browser-mode harness, not just live.

Deployed and verified: both repos fast-forwarded on the Mac Mini and `climate-dashboard-react`
rebuilt; confirmed via the deployed script's Vite content-hash filename that the exact just-tested
build (not a stale bundle) is what's live. Real-browser click-through verification of the visual
scroll landing was, once again, not reliably observable through this session's own
browser-automation tooling for the same pre-existing reason noted earlier in this section — by this
point in the session that tool's smooth-scroll and even basic click-registration reliability had
degraded further, unrelated to the shipped code.

**Third post-ship bug report: clicking a near-top target still scrolled, hiding the nav itself for
no benefit.** The user clarified precisely what they meant by the first bug report — not that the
scroll undershot (that was the second report, above), but that on Country Profile, clicking
"Emissions" or "Per Capita" scrolled the page a little even though both charts were already fully
visible without scrolling, just enough to push the `JumpLinks` nav row itself (and the page's own
`<h1>`) out of view, with nothing new brought on screen to show for it. Since the distance was
under `BackToTop`'s threshold, the button never appeared either — leaving no easy way back up
except a manual scroll.

**The fix.** `scrollToJumpTarget` now checks whether the target is already fully within the
viewport (`getBoundingClientRect().top >= 0 && bottom <= window.innerHeight`) before doing
anything else, and skips scrolling entirely when it is — focus still moves to the target either
way, for accessibility consistency. All of the shortfall-spacer and scroll-event-dispatch logic
from the two earlier fixes above now lives inside the "actually needs to scroll" branch, otherwise
unchanged.

**A regression test that took three iterations to get right, and a genuinely useful discovery about
this test harness along the way.** The first attempt asserted position immediately after a raw
`scrollIntoView` precondition-setup call — passed regardless of whether the fix was present,
because setting the precondition via `block: 'start'` positioned the target at *exactly* the
position a buggy click handler would also produce, so there was nothing left to distinguish. The
second attempt discovered, via a diagnostic dump, that this Storybook browser-mode test harness
does not unmount previous stories' rendered DOM between `play`-function runs within the same file —
every preceding story's own content (and scroll position) accumulates in `document.body`, so
nothing genuinely starts "at the top of the page" by default, which had been silently corrupting
several `rect.top`/`offsetTop` measurements across this whole release's testing without being
caught until now. Landed on establishing the precondition explicitly via `block: 'center'` (leaving
real room both above and below the target) combined with forcing reduced motion for deterministic
timing — confirmed by reverting the fix and re-running: fails at exactly the undesired scroll
position (`866` → `1298`) without it, passes with it.

Deployed and verified live against the exact reported scenario: on production, clicking "Per
Capita" on Country Profile now leaves `window.scrollY` at `0` (unchanged) while correctly moving
focus to the target — directly confirmed via `document.activeElement`, not just inferred. The
`Key Statistics` case (needs a real scroll) still correctly updates the hash and moves focus on
production; the visual scroll animation itself remained unobservable through this session's own
degraded browser-automation tooling, the same pre-existing limitation as the prior two fixes, not a
gap in the shipped logic itself.

**Fourth post-ship bug report: the third fix's "skip scroll when visible" was too broad, also
suppressing genuinely later sections.** The user confirmed the third fix was correct as far as it
went, but wanted an allowance for sections that *aren't* the page's top section: on Country
Profile, clicking "YoY Change" (the 3rd of 4 jump items) should always bring that section to the
top, since it visibly demonstrates the link actually did something; same for Historical Trends'
"GHG Share by Decade" (its 2nd and last item). Both had inherited the third fix's "already visible
→ skip" logic even though neither is the page's actual top section — they just happened to already
be on screen, which isn't the same thing.

**First attempt (a design system change) was itself wrong, caught immediately by this session's own
live verification before the user ever saw it.** It redefined "top section" geometrically — a
target counts as top-section if its document-relative position is less than `window.innerHeight`
(i.e., "would this be visible with zero scrolling"). This looked reasonable and passed every
Storybook test, but live-testing it immediately after deploying turned up a direct counterexample:
on a common 1920x963 desktop viewport, Country Profile's "YoY Change" sits only 604px down the
page, comfortably under the 963px viewport height, so it still got wrongly classified as
top-section and its link still did nothing — reproducing the exact bug the user had just described,
on the very fix meant to resolve it.

**Corrected fix (a design system change): "top section" is a structural fact, not a geometric one.**
Only `items[0]` — literally the first entry in a page's `JumpLinks` list, the one rendered right
after the `<h1>` — is ever eligible to skip its scroll when already visible; every other item
always scrolls flush to the top when clicked, regardless of whether it happens to already be
visible in whatever viewport is open. `scrollToJumpTarget` now takes an explicit `isTopSection`
option instead of inferring it, set by `JumpLinks`' own click handler as `item.id ===
items[0]?.id`. Callers that don't pass it — `BackToTop`'s own click, and a page's hash-on-load
handling — always scroll, correct in both cases. Both regression stories were rewritten around
this structural definition (clicking `items[0]` while visible must not scroll; clicking a later
item while visible must still scroll to top) and confirmed genuinely discriminating against PR
the earlier change's geometric code, not just against the original unfixed behavior.

Deployed and verified live against both of the user's named examples: Country Profile's "YoY
Change" now reaches `scrollY = 556` with `BackToTop` appearing; Historical Trends' "GHG Share by
Decade" now scrolls (previously a no-op).

**Anchor-placement bug report, found alongside the above: "By Country" and "Country Comparison"
should land on the country picker, not just near it.** Reported directly: the Overview page's
"By Country" jump target sat on the section's `<h2>`, but the country picker it needs (shared with
the "% Change" section below) sits *above* that heading — confirmed live, heading at document
y=728 vs. picker at y=656, 72px above and scrolled out of view after the jump, leaving the exact
control a user needs to change their selection unreachable without an extra manual scroll up.
Scenario Comparison's "Country Comparison" target got the identical treatment for consistency, even
though its own picker already sat close to (just below) its heading rather than above it.

Fixed in `climate-dashboard-react` (`OverviewPage.tsx`/`ScenarioComparisonPage.tsx`): the
`id` moved from each page's `<h2>` onto the `country-picker-row` div itself, so the picker — not
just a heading near it — is what lands flush at the top of the viewport. Both ids remain
unconditionally rendered (the picker rows were never gated on a selection, same as the headings
they replaced), so existing tests asserting target existence needed no changes. Deployed and
verified live: Overview's "By Country" now lands with "Select countries" flush at the top of the
viewport, heading and chart visible right below it.

**Fifth post-ship bug, found incidentally while live-verifying the fourth: the shortfall spacer's
own cleanup silently undid the fix it was cleaning up after.** While confirming "GHG Share by
Decade" now scrolls, direct `scrollY` polling caught it reaching the intended flush-to-top position
(`671`, with the second fix's shortfall spacer in place) and then snapping back down to `255` the
instant that spacer was removed on `scrollend` — reproducing, on the very page that motivated the
second fix, the exact "previous section stays visible" bug that fix exists to prevent.

Root-caused as **structural, not a timing race**: removing a spacer that is the *only* thing making
a target's position reachable will always make the browser re-clamp `scrollY` back down, because
`scrollTop` is continuously clamped to `[0, scrollHeight - clientHeight]` as the document resizes —
true however long the code waits first. The original regression test only looked correct because
its assertion happened to run before the scheduled removal fired.

Fixed (a design system change): the spacer is never auto-removed on a timer or `scrollend` at all.
It's reclaimed lazily instead, at the very start of the *next* jump (tracked via a module-level
`activeSpacer`), once the user has already moved on from wherever it put them — a scroll adjustment
as a side effect of a new click isn't surprising the way one out of nowhere would be. A new
regression test (`ClickStaysFlushToTopAfterScrollSettles`) dispatches a real `scrollend` and waits
past the old 1s fallback window before asserting the position holds — confirmed genuinely
discriminating by reverting to the old removal logic and re-running (fails at `827.9`, reclamped).

**Two follow-up commits from Copilot's review, one reverted, one kept.** Its first suggestion
proactively reclaimed the spacer via a persistent `scroll` listener once the user scrolled back to
a position valid without it, rather than waiting for the next jump — a reasonable idea, but
verified (by pulling the commit and running `BackToTop.stories.tsx` alone) to introduce a real
regression: a listener armed by one story's spacer stays registered past that story's lifetime,
and firing on a later, unrelated test's own `scroll` event resized the document and re-clamped
`scrollY` synchronously, before `BackToTop`'s own visibility listener read it — the button never
appeared. Reverted with a comment explaining why, re-requesting review on the reverted state rather
than accepting the added complexity. Its second suggestion — switching one story's `userEvent.click`
to a raw DOM `.click()`, since Playwright's `userEvent.click` can auto-scroll a target into
interactable position before clicking, contaminating a scroll-position assertion for reasons
unrelated to the app's own logic — didn't touch the reverted source code, was verified independently
(typecheck, full story suite, full `npm run test`), and was merged.

Deployed and verified: the spacer/instant-scroll mechanics were confirmed directly on production
(shortfall computed, spacer appended, target lands exactly flush at `scrollY = 672`, and holds
after 1.2s) — the `smooth` animation itself remained unobservable through this session's own
degraded browser-automation tooling (confirmed separately that `behavior: 'auto'` scrolls
correctly in the same tab, isolating the gap to that tool's known inability to progress `smooth`
scroll animation frames, not a defect in the shipped code), the same pre-existing limitation noted
throughout this section.

**Sixth post-ship refinement: `items[0]`-only was too strict for a genuine second top-section
neighbor.** Reported directly: Country Profile's "Per Capita" chart sits stacked directly under
"Emissions" — close enough a neighbor that scrolling it away while both are already visible just
hides the nav for no benefit, the exact reasoning the fourth fix's `items[0]`-only rule was already
built on. A purely geometric definition couldn't distinguish this case from "YoY Change" (a
genuinely later section that must always scroll) — both are just a document position compared
against a viewport height, and the fourth fix had already demonstrated live that geometry alone
gets this wrong. The user flagged the follow-on concern directly: on a mobile viewport, "Per
Capita" is genuinely below the fold (with "Emissions" alone filling the screen), so any fix here
still has to scroll normally in that case.

Fixed (a design system change) with an explicit per-item opt-in rather than another inference
attempt: `JumpLinkItem.topSection`, set by the page author on whichever later items they know are
close neighbors of the actual top section. It only widens *eligibility* for the existing
`alreadyFullyVisible` check — doesn't bypass it — so the mobile case the user raised is already
handled by the same check that handles every other viewport size, no separate mobile-specific
logic needed. Country Profile's `JUMP_ITEMS[1]` ("Per Capita") is the one place this flag is set
(an app change); every other page's jump items are unaffected,
still defaulting to `items[0]`-only.

Two new regression stories prove both halves of the behavior: one confirms a marked item skips
its scroll when already visible (confirmed genuinely discriminating against the pre-flag code —
fails at `470` vs. expected `38`, passes with the fix), the other confirms the same marked item
still scrolls normally when it genuinely isn't visible. Deployed and verified live: "Per Capita",
fully visible on a 1920x963 viewport, no longer scrolls when clicked (`scrollY` stays `0`); with
the page pre-scrolled so "Per Capita" is off-screen, clicking it correctly targets the right
position (confirmed via the same instant-scroll mechanics check used earlier in this section,
isolating the same pre-existing `smooth`-animation observability gap rather than a code defect).

**Seventh post-ship bug report, with screenshots: the fifth fix's permanent shortfall spacer
strands `BackToTop` deep inside a large empty gap below the footer.** Reported directly: jumping
to Overview's last section ("% Change") opened a large blank area beneath the page's real content,
with the floating "Back to top" button rendering well below the footer, visibly detached from it.
Root-caused directly against the fifth fix's own design: the shortfall spacer `scrollToJumpTarget`
uses to bring a short page's last target flush to the top is deliberately never auto-removed (that
fix's whole point — removing it re-clamps scroll back down) — confirmed live, Overview's
`#pct-change` spacer measured `348px`, leaving the footer's `bottom` edge at `-1082px` (deep
off-screen above) once scrolled fully into the gap it leaves. `BackToTop`'s `position: fixed`
naturally kept rendering at its normal viewport-anchored spot inside that gap regardless — the
gap itself was an accepted, known tradeoff of the fifth fix, but this consequence for the button
specifically wasn't previously addressed.

Fixed (a design system change) with a new optional `BackToTop.avoidSelector` prop: once the
matched element's (the app's real `<footer>`) top edge rises above the viewport's bottom edge, the
button's `bottom` offset grows to keep it docked just above that edge instead of the viewport's —
and keeps growing as the user scrolls further into the gap, so the button scrolls out of view
entirely (rather than staying pinned in empty space) once even the footer itself has scrolled
past. Wired in `climate-dashboard-react` as `<BackToTop targetId="main-content"
avoidSelector="footer" />`, matching `Footer`'s own real `<footer>` element.

**Copilot's review caught a real math error before merge.** The initial implementation's
`dockOffset` calculation double-counted the button's own base 24px bottom margin, docking it 24px
higher above the footer than intended — still functionally correct (never overlapping the footer),
but with a 40px gap instead of the intended 16px. Pulled the fix (`ad1291c`) and verified
independently (typecheck, full `BackToTop`/`JumpLinks` story suite — 17/17, full `npm run test` —
197/197) before merging, per this session's established practice of not trusting a bot-authored fix
on its own say-so.

Deployed and verified live against the exact reported scenario: on production, jumping to
Overview's `#pct-change` and forcing the scroll to its settled position (the same instant-scroll
technique used to isolate this session's known `smooth`-animation observability gap) shows the
button's bottom edge at `y=542` and the footer's top edge at `y=558` — a clean `16px` gap, matching
`DOCK_GAP_PX` exactly, with the button visibly docked just above the footer rather than stranded
in empty space below it.

**Eighth post-ship fix, addressing the seventh fix's own root cause directly: never scroll a jump
target past the document's natural end.** The seventh fix (`avoidSelector`) treated the symptom —
`BackToTop` rendering inside the blank gap a short page's shortfall spacer leaves below the
footer — without touching the gap itself. Reported directly, with screenshots, once that symptom
was fixed: the gap was still there, and still looked wrong — jumping to a short page's last
section (e.g. Historical Trends' "GHG Share by Decade") pulled it flush to the very top, leaving a
large blank area below the real content with the footer scrolled far out of view above it. The
user asked directly whether the footer could instead always stay at the bottom of the page.

Fixed (a design system change) by removing the shortfall-spacer mechanism entirely, rather than
adjusting its size. The spacer (introduced by the second post-ship fix, above) existed specifically
to defeat the browser's own scroll clamp — `scrollTop` is naturally bounded to
`[0, scrollHeight - clientHeight]` — so a target could always reach exactly flush-to-top even on a
page too short to naturally support that. Once nothing artificially extends `scrollHeight`, that
native clamp already produces the requested behavior on its own: the page scrolls exactly as far
as its real content allows, landing the footer at the bottom with no blank space past it. Accepted
tradeoff, stated directly: a short page's last section may no longer land perfectly flush at the
very top (part of the previous section can remain visible above it) — preferred over ever showing
blank space past the page's real content. This also deleted a meaningful amount of complexity that
existed only to manage the spacer's own lifecycle (the module-level `activeSpacer` tracking and its
lazy-reclaim-on-next-jump logic from the fifth fix).

The two spacer-specific regression tests (`ClickScrollsFullyToTopEvenNearPageBottom`,
`ClickStaysFlushToTopAfterScrollSettles`) were replaced with one verifying the new behavior
(`ClickNeverScrollsPastTheDocumentsNaturalEnd`) — confirmed genuinely discriminating against the
removed spacer mechanism by reverting and re-running (a spacer is created when none is expected).
Copilot's review was clean, independently re-verified (typecheck, full `JumpLinks`/`BackToTop`
story suite, full `npm run test` — 196/196) before merging. `BackToTop.avoidSelector` (seventh fix)
remains independently useful — general "dock above the footer" behavior for any deep scroll, not
specific to the now-removed spacer — so it was kept rather than reverted alongside the mechanism
that originally motivated it.

Deployed and verified live against the exact reported scenario: on Historical Trends, forcing the
scroll to "GHG Share by Decade"'s settled position shows `scrollY` (`294`) exactly equal to the
document's natural max scroll, the footer's `bottom` edge (`905px`) landing right at the viewport's
own bottom edge (`913px`, an 8px difference consistent with layout rounding) — no spacer in the
DOM, no blank space past the footer — confirmed visually via screenshot.

**Ninth post-ship bug report, a direct consequence of the eighth fix: `BackToTop` never appears on
a page short enough that its whole natural scroll range sits under the visibility threshold.**
Reported directly: on Historical Trends, clicking "GHG Share by Decade" now correctly scrolled
down (the eighth fix), but the button still never appeared. Root-caused directly: Historical
Trends' entire natural scroll range is only `~294px`, under `BackToTop`'s `400px` default
`threshold` — confirmed live, `scrollY` reached exactly `294` at the page's genuine bottom, still
short of `400`. The eighth fix's removal of the shortfall spacer was the direct cause of this
becoming visible: that spacer used to inflate `scrollY` well past the threshold as a side effect
on every short page, masking that the raw-pixel-only visibility check could never fire on a page
this short at all, regardless of scroll position.

Fixed (a design system change) by adding a second, independent trigger alongside the existing
threshold check: once `scrollY` reaches the document's own natural maximum
(`scrollHeight - clientHeight`), the button becomes visible regardless of how few pixels that
represents — a user who has genuinely reached the end of a page's real content should have a way
back to the top, however short that page happens to be. A new regression story
(`VisibleAtNaturalBottomEvenUnderThreshold`) sets `threshold` to a deliberately unreachable value
(`100000`) to isolate the new trigger from the existing pixel check, confirmed genuinely
discriminating by reverting and re-running (the button never appears against the old code, even
scrolled to the real bottom, with real overflow confirmed present via a diagnostic dump rather
than assumed — the test's first draft used too little content and silently produced zero natural
overflow in this exact test environment, which would have made it pass vacuously either way).
Copilot's review was clean; independently re-verified (typecheck, full `JumpLinks`/`BackToTop`
story suite — 17/17, full `npm run test` — 197/197) before merging.

Deployed and verified live against the exact reported scenario: on production, forcing the scroll
to "GHG Share by Decade"'s settled position on Historical Trends now shows the button present at
`scrollY: 184` — well under the `400px` threshold, confirming the new "at natural bottom" trigger
is what's firing, not the old pixel check — confirmed visually via screenshot alongside the eighth
fix's own footer-flush-at-bottom result in the same view.

### 5.21 Dependency Maintenance from the 2026-08-11 Infra Audit (Shipped)

A `/security-infra-audit` run against the Mac Mini deployment (published as an
[Artifact](https://claude.ai/code/artifact/da0a1846-4422-4c32-910f-05613ba5137d), later updated
in place as findings were resolved) flagged two Medium-severity dependency findings — real CVEs,
both confirmed to have no exploitable path in this app as actually built and used:

- **Backend** (`pip-audit`): ~60 advisories, all landing in `jupyterlab`, `jupyter-server`,
  `mistune`, `pillow`, `GitPython`, `pytest`, and `setuptools` — none imported by `api/` or
  `app.py`, and no Jupyter server running on the host. `fastapi`/`uvicorn`, the actual production
  dependencies, were clean.
- **Frontend** (`npm audit`, `climate-dashboard-react/`): `react-router-dom` 7.18.1
  (GHSA-qwww-vcr4-c8h2, an RSC-Mode CSRF bypass — this app uses plain `<BrowserRouter>`, not
  React Router's framework/RSC mode, so the vulnerable path was unreachable), plus 5 transitive
  build-tool packages not in `package.json` at all.

Both were marked routine maintenance rather than urgent, and fixed the same day. Five of the
flagged backend packages are transitive (not in `requirements.txt`); each of their real requirers
(`nbconvert`, `matplotlib`, `streamlit`, `jupyterlab`/`notebook`, `jupyterlab` respectively)
already permits the fixed version via an open-ended constraint, so each just needed a new explicit
pin. `jupyterlab` itself needed care: `notebook==7.5.6` caps `jupyterlab<4.6`, so the fix bumps the
floor to `jupyterlab>=4.5.10` (the 4.5.x fix) rather than `4.6.2`, which would have forced bumping
`notebook` too. `pytest==8.3.4 -> 9.0.3` is a major-version bump — checked against pytest's own
changelog and this repo's actual usage first (no removed APIs touched, no `pytest.ini`/
`pyproject.toml` config to migrate), then verified directly: full `api/tests` suite (104/104) and
a Week 1 notebook end-to-end execution both pass clean against the upgraded toolchain.

On the frontend, `npm audit fix` (no `--force`) resolved all 6 flagged packages via lockfile-only
changes — `react-router-dom`'s fix (7.18.2) lands inside the existing `^7.18.1` range, so
`package.json` itself didn't need touching. `npm test` (90/90), `npm run build`, and `npm run
lint` all verified clean afterward.

`pip-audit` and `npm audit` both re-ran clean after the fixes. The audit Artifact itself (linked
above) was updated in place to mark both findings Resolved, with before/after evidence — the same
treatment already used earlier the same day for an unrelated host-level finding (AirPlay Receiver)
from the same audit run. That host-level finding and the rest of the audit's non-dependency areas
are intentionally not narrated here — this project's docs track the app/curriculum itself, not
host-specific infrastructure checks.

### 5.22 Sovereign-Scope Gas Coverage & Historical `scope` Parameter (Shipped)

**Status: Shipped.** Another addition outside the notebook curriculum, in the
same category as §5.6/§5.7/§5.21 — not a curriculum scope change. Triggered by design work on a
separate conversational-agent sub-project (an MCP server wrapping this API; design doc kept
outside this repo, not yet started), which surfaced two gaps in the API's historical-data coverage
while defining its tool set. Recorded here because both changes touch `api/`, independent of
whether the agent project ships.

| Aspect | Detail |
|---|---|
| Gap found | `load_raw_sovereign()` (backing `/overview` and, indirectly, the "All Countries" tier) carried only `co2` — `methane` and `nitrous_oxide` were unavailable at sovereign scope (~218 countries), unlike `load_raw()` (~40 expanded countries), which already carried all three. Neither `/historical/timeseries` nor `/historical/decade-composition` had a scope concept at all — both silently resolved against the expanded ~40 only, via `load_raw()`, regardless of what a caller might want. |
| Fix 1: three-gas sovereign loader | `load_raw_sovereign()`'s `usecols` extended to `["country", "year", "co2", "methane", "nitrous_oxide", "iso_code"]`. Same `iso_code.notna()` filter, same year range — additive columns only. Traced every consumer before shipping: `/overview` is the sole caller, and every touchpoint there explicitly selects `co2` only — the two new columns are inert for it. `/overview/world-map-series` uses a fully separate loader (`load_world_map_series()`, reads `owid-co2-data.csv` directly), unaffected regardless. |
| Fix 2: `scope` param on **both** historical endpoints | New `scope: Literal["featured", "expanded", "sovereign"] = "expanded"` parameter on `/historical/timeseries` **and** `/historical/decade-composition`, via a shared `_scoped_pool()` helper in `historical.py`. `featured`/`expanded` continue to use `load_raw()` as before (filtered further to `FEATURED_COUNTRIES` for `featured`); `sovereign` uses the now-three-gas `load_raw_sovereign()`. |
| Widened from the original proposal | The original design only covered `/historical/timeseries`. Verified directly against the code before implementing: `/historical/decade-composition` shared the identical expanded-only limitation and already aggregated all three gases, so it would have been a near-identical follow-up gap left for later — extended to both endpoints in the same change instead. |
| Default diverges from `forecasts.py`/`scenarios.py` on purpose | Those routers default their own (separately-defined, not shared) `Scope` to `"featured"`. Both historical endpoints default to `"expanded"` instead, because that's the pool they already implicitly served before this change via `load_raw()` — matching it is what keeps this change backward-compatible. | 
| Backward compatibility | The dashboard client (`climate-dashboard-react/src/api/client.ts`) sends only `countries`/`gas` to these endpoints, never `scope` — confirmed by direct inspection before shipping. With `scope` defaulting to `"expanded"`, every existing dashboard call resolves identically to before. `get_timeseries`'s no-`countries` fallback (originally `FEATURED_COUNTRIES[:5]`, widened to the full `FEATURED_COUNTRIES` by the follow-up below) stays scope-independent regardless of list size; `get_decade_composition`'s no-`countries` fallback (the whole pool) now generalizes to "the whole *selected-scope* pool," a direct extension of its prior "whole expanded pool" behavior. |
| Follow-up (Shipped) | `get_timeseries`'s no-`countries` default widened from `FEATURED_COUNTRIES[:5]` (5 countries, a straggler from before the featured list grew to 10) to the full `FEATURED_COUNTRIES` (10), matching the React frontend's own picker default. Also adds a pinning test for the pre-existing (not new) fact above — `scope` has no observable effect on this endpoint's no-`countries` default at any list size, unlike `get_decade_composition`'s. Confirmed via `mcp-server-spec.md` §3.2 that no real MCP-layer caller hits this combination, so no code change to `scope`'s behavior was needed, only the default list size and a test locking in the existing scope-blind fact. |
| `/countries` gains a `sovereign` field | Alongside the existing `featured`/`expanded` lists, `/countries` now returns the full ~218-country sovereign name list — the canonical list a future MCP-layer country-resolution guard needs to validate a sovereign-scope query at all (previously only ~40 names were exposed anywhere). Also gives an accurate denominator for an eventual "10 of 218"-style annotation, an open item both this change and the separate MCP design doc had flagged. Behavior change: `/countries` can now 503 on a missing raw CSV, which it never could before this field existed. |
| Response schema | `HistoricalTimeseriesResponse`/`HistoricalDecadeCompositionResponse` unchanged — no new fields. Any scope/trimming annotation for agent consumption is an MCP-layer concern, not part of this API's response shape. |
| Testing | New: `load_raw_sovereign()` unit test (methane/N₂O spot-checked against the fixture); `scope` tests for all three values on both historical endpoints, each with an explicit "no `scope` sent → byte-identical to before" case; `/countries` test confirming the new `sovereign` field and its 503 path. 112/112 total pass, including 8 new/changed — each independently confirmed to fail against the pre-change code (`git stash` + re-run) before being trusted. |
| Verification | Smoke-tested live against real local data post-implementation: `scope=sovereign` reaches Bhutan (outside the ~40 expanded countries, present in the real dataset) with real methane figures; no-`scope` calls confirmed byte-identical to pre-change responses. |
| Scope | The notebooks (Weeks 1–5) and §§1–4 are unaffected; this is `api/`-only, same category as the rest of §5. |

---

### 5.23 Per-Capita / YoY Growth / Per-GDP Fields on `GET /historical/timeseries` (Shipped)

**Status: Shipped.** Another addition outside the notebook curriculum, same category as
§5.21/§5.22 — not a curriculum scope change. Triggered by MCP server testing
(`services/mcp-server/`, a separate sub-project): multi-country historical comparisons need
per-capita/growth/intensity data, but `/historical/timeseries` only returns raw gas values, so the
agent fell back to N calls to the single-country `/country_profile` endpoint instead of one call
to the multi-country endpoint. This is a real gap in `/historical/timeseries` itself, not an
MCP-layer tool-calling bug — worth fixing regardless of whether the agent project ships.

| Aspect | Detail |
|---|---|
| Fields added | `per_capita`, `yoy_pct_change`, `per_gdp` on each `TimeseriesSeries`. All sourced verbatim from columns already present in `data/owid-co2-data.csv` — `{gas}_per_capita`, `co2_growth_prct`, `co2_per_gdp` — no new derivation. |
| Gas coverage | `per_capita` is populated for all three gases (`co2_per_capita`/`methane_per_capita`/`nitrous_oxide_per_capita` all exist in OWID). `yoy_pct_change`/`per_gdp` have no methane/nitrous_oxide equivalent in OWID — `None`-filled (same length as `years`) whenever `gas != "co2"`. |
| Distinct from `ghg_intensity`/`co2_yoy_pct_change` | `co2_per_gdp` (this change, CO2-only, straight OWID passthrough) is numerically different from `ghg_features.csv`'s `ghg_intensity` (`total_ghg/gdp` across all three gases, `country_profile.py`) — confirmed distinct (China/2020: 0.451 vs 0.5186). Field stays named `per_gdp`, never `ghg_intensity`. Likewise `yoy_pct_change` (straight `co2_growth_prct` passthrough) differs from `country_profile.py`'s independently-computed `co2_yoy_pct_change` (`pct_change()` on `ghg_features.csv`'s `co2`). Two real, differently-sourced numbers with similar names — not consolidated into one. |
| Scope | `/historical/timeseries` only. `/historical/decade-composition` returns a cross-country aggregate with no per-country series — nothing here applies to it. |
| Loader changes | `load_raw()`/`load_raw_sovereign()` `usecols` extended with the 5 new columns. Traced before implementing: `load_raw()` is used only by `historical.py`; `load_raw_sovereign()`'s other callers (`countries.py`, `overview.py`) read unrelated columns only — inert everywhere except `historical.py`. |
| Response schema | `TimeseriesSeries` gains three required fields (`per_capita`, `yoy_pct_change`, `per_gdp`) — required rather than defaulted, since the schema has exactly one construction site. `HistoricalDecadeCompositionResponse` unchanged. |
| Testing | New: a CO2-gas test asserting all three fields populated with real fixture values, including a deliberate first-year `co2_growth_prct` null converting to `None` (proves the `pd.isna()` → `None` path, not just field presence); a non-CO2-gas (methane) test asserting `yoy_pct_change`/`per_gdp` are `None`-filled while `per_capita` still varies with real per-gas values. Both confirmed to genuinely discriminate — reverting the router change (`git stash`) reproduces a `pydantic.ValidationError` (missing required fields), not just a clean assertion failure. 115/115 tests pass overall (2 new). |
| Verification | Live-verified against real local data, both pre- and post-deploy: `co2` values for China spot-checked directly against a pandas read of `data/owid-co2-data.csv` (1990: `per_capita=2.153`, `yoy_pct_change=0.869`, `per_gdp=0.734` — exact match); `methane` case confirmed `yoy_pct_change`/`per_gdp` all-`None` while `per_capita` carried real varying values. Deployed to the Mac Mini and re-verified through the public tunnel, byte-identical to the local check. |
| Scope | The notebooks (Weeks 1–5) and §§1–4 are unaffected; this is `api/`-only, same category as the rest of §5. |

---

### 5.24 Dashboard/API CORS Origin — AuthZ Prerequisite (Shipped)

**Status: Shipped.** The one `api/`-side change required by the AuthZ architecture designed for
`services/mcp-server/` (a separate sub-project, confirmed 2026-08-13) — cross-referenced here
rather than duplicated, since the full design (the four-trust-boundary analysis, the decision
to leave `/api/*` itself unauthenticated, the Cloudflare Access design gating the MCP server's
own external clients) lives in `services/mcp-server/SPEC.md` §8, not here. This subsection
exists only so the one `api/`-side line item that design calls for is tracked in the document
that actually owns `api/main.py`.

| Aspect | Detail |
|---|---|
| Change | `api/main.py`'s `CORSMiddleware.allow_origins` gained `https://labs.syena.io` alongside the existing local dev origin (`http://localhost:5173`). Production traffic worked today without it only because the dashboard and API are served same-origin behind the Cloudflare Tunnel (`labs.syena.io`) — a same-origin browser request never triggers a CORS check at all. The change makes the intended origin allow-list explicit in code rather than an accident of same-origin deployment, so a future subdomain or staging environment on a different origin has to be added deliberately rather than the decision going unrecorded either way. |
| Testing | Two new `api/tests/test_main.py` cases: the production origin gets `access-control-allow-origin` echoed back; an unlisted origin (`https://evil.example.com`) gets no such header. 117/117 `api/tests` pass. |
| Explicitly not part of this change | `/api/*` stays otherwise fully unauthenticated — see `services/mcp-server/SPEC.md` §8.1/§8.2 for why (a browser can't hold a secret, so application-layer auth isn't the right tool for the browser-facing leg; the existing Cloudflare rate-limit and response-header rules already cover the realistic abuse surface). The actual new auth surface in that design is the MCP server's external clients, gated by Cloudflare Access (§8.3–§8.4 of that document, itself still pending the Cloudflare dashboard + Mac Mini `launchd` steps as of this writing — operational, not code). Restricting `/api/*` reads more substantially — should that ever be wanted — is tracked as that same document's §8.5 ("Phase 2"), confirmed in scope but not designed yet. |
| Scope | The notebooks (Weeks 1–5) and §§1–4 are unaffected; this is `api/`-only, same category as the rest of §5. |

---

### 5.25 Landing Page, Emissions Globe, Overview Restyle, and Dedicated Sub-Domain (Docs-first)

> **Update (Oct 2026):** the Home Top 10 ranking race is ranked on cumulative CO₂ (§5.32), the chain band is one compact row (§5.30), and the globe names ten countries (§5.33).

**Status: docs-first stage — design accepted, implementation not started.** Not a curriculum change, same category as the rest of §5.

| Aspect | Detail |
|---|---|
| Hosting | New sub-domain `climate-analytics.syena.io`, dashboard served from the host root (`DEPLOY_BASE_PATH=/`) rather than `labs.syena.io/app-prefix/`. Touches the Cloudflare Tunnel, Access applications, CORS (§5.24), edge CSP/rate-limit/header rules, PWA scope and MCP client configs — operational items; the old `labs.syena.io/app-prefix/*` URLs are deliberately not preserved (no external users), and `DEPLOY_BASE_PATH=/` only affects this project's own processes, not the other apps on the shared tunnel; the tunnel rules become `^/api`, `^/mcp`, `^/agent` and a catch-all on the new host |
| Routes | `/` becomes the landing page (own layout, no sidebar); the Overview moves to `/overview`; `*` still redirects to `/`. Sidebar gains a **Home** item (→ `/`) |
| Landing page | Hero + globe + KPIs (All Countries total, % since 1990, Expanded count); three `headline_movers`-derived story cards with real per-year sparklines; a ranking race of the real top 10 per year 1990–2024; feature cards using the app's exact nav labels; forecasts stated to 2043 and scenarios to 2040. Tablet (768) and phone (390) layouts specified in the design |
| Globe | New `syena-design-system` component: orthographic globe on the live map's log YlOrRd scale and `value_range`, countries keyed by ISO code, self-hosted shapes, keyboard rotate/zoom, Table view, reduced-motion support, autoplay stops chosen by the host via `useYearAnimation`'s `stepYears` (the Landing globe uses decade stops — see the follow-ups below), canvas-rendered, pauses offscreen |
| Overview restyle | Keeps the §5.7 three-tier summary, the ≤10-country picker and every chart; visual restyle only. **Sections stay anchor-based** — `JumpLinks`/`useJumpToHashOnLoad` (§5.19) are unchanged; the design's tab strip was rejected because tabs hide two of three sections and break bookmarked `#anchor` URLs |
| Data | No new endpoint planned: the landing page and race derive from `/overview` and `worldMapSeries`. The headline sentence stays `buildHeadlineSentence`'s output, not the mock's copy |
| Post-ship follow-ups | (1) **Decade steps:** the Landing globe autoplays 1990, 2000, 2010, 2020, then the latest year (`stepYears: 10`); the Overview map keeps 5-year steps; the slider still allows any year. (2) **Disputed zones:** Natural Earth's `XJK`, `XAC`, `XAP` have no OWID rows, so they drew as no-data gaps inside India; they are merged into `IND` in `syena-design-system`'s `world-countries-110m.topo.json` (one shape, no internal borders; 196 features, the design system), which both the globe and `Chart`'s choropleth load. (3) **Default theme:** first-time visitors (or blocked storage) get Dark (`night`); a stored Light/Dark choice still wins |
| Scope | The notebooks (Weeks 1–5) and §§1–4 are unaffected; React/deploy only, same category as the rest of §5 |

#### 5.25.1 Home: the next section shows under the hero

On a laptop with about 700 px of page height the hero sat at its 504 px floor and the chain section's top padding (about 86 px) filled the strip under the chapter bar, so nothing of the next section showed. Layouts 1101 px wide and up, apart from the chain section's footnote block (every width).

| Aspect | Detail |
|---|---|
| Hero height | At least the viewport less the header (68 px), the chapter bar (59 px) and a 120 px peek, between 498 px and 560 px (`--hero-h`, and the same figures size the globe). A banner whose text is taller sets the height; both banners always share it |
| Globe | At least 360 px; 498 px is that plus the rest of its panel and the banner's padding |
| Chain section | 24 px top padding when it follows the hero (1101 px and wider). At every width "All four steps for {year}…" sits below the four steps (in the markup too, so reading order matches) in one footnote block with "Global totals built up over time…": both captions, 12 px under the steps, 6 px apart. The space to the next section is unchanged |
| Text column | 1101 px and wider, both banners: eyebrow, headline, paragraph and figures sit together at the top at the column's own spacing; the button row is pinned to the foot of the column, on the picture's bottom edge, so spare height is between the figures and the buttons. Banner 1's second button reads "Climate correlation" (was "Explore climate correlation"), at every width, same link. At 1101–1300 px neither banner shows "Forecasts to 2043 →" (Forecasts is in the navigation), so each button row is one line and the buttons are level; from 1301 px, where the three items fit one line with scrollbars taking room, both show it. At 1100 px and below the link is as before: shown on upright tablets, left out on phones |
| Headline | 1101–1440 px wide, both banners' headlines take the design system's `display` type role whole (40 px on a 52 px line, weight 600; no size of the app's own), so they hold two lines. "Forecasts to 2043 →" stays, apart from 1101–1300 px (see Text column). The edge is measured: on an 800 px tall page the wider, fluid headline (weight 700) holds two lines from 1432 px (scrollbars taking room), plus 8 px. Its size also follows page height, so the edge does: 1414 px at 789 px tall, 1555 px from about 880 px tall. Wider than 1440 px and taller than 800 px it can still take a third line, which the 560 px hero has room for |
| Result | Wider than 1400 px: the section's heading shows in full from 700 px of page height, the top of its steps from 745 px. 1301–1400 px wide: the heading from about 720 px, the steps' top edge from 745 px and their first label from about 760 px. 1250–1300 px wide (no Forecasts link, so a shorter hero): the heading from about 695 px, the steps' edge from 715 px and the label from 745 px |
| Limits | **1101–1249 px wide:** the hero is taller than the cap (a globe legend that wraps so its panel needs 40 px more than the sizing allows, and the climate banner's text), so at 745 px of page height the steps start below the fold: 772 px at 1101 (where the chapter bar also wraps), 747 px at 1180, 749 px at 1240. They show from about 810 px tall at 1180–1240 px wide and about 835 px at 1101; the heading shows in full from about 735 px at 1180–1240 and 820 px at 1101. A window under about 700 px tall cannot show the heading with a 360 px globe. |
| Check | `climate-dashboard-react/scripts/check-landing-fold.mjs <base url>`: both banners, both themes, a resize, two-line headlines, one-line button rows at one height, the Forecasts link left out at 1101–1300 px only (and shown on an 820×1180 tablet), and both edges (1400 and 1440 px, each ±1 px, at 800 px tall) |

#### 5.25.2 Home: figure line heights

| Aspect | Detail |
|---|---|
| Stock cards | The large figure (share or growth) takes the design system's `figure-md` role whole: 28 px on a 38 px line, weight 500, the figure face with tabular lining figures (was 30 px, weight 600, on the caption's 20 px line). Card height changes by −32 to +11 px with the width; the hero is unchanged |
| Phone globe year | 20 px at line height 1.15 (640 px and narrower; was 1.1): the total and "all countries" under it move down 1 px, nothing else moves |
| Checks | `check:landing-line-heights` has no exceptions. `check:landing-kpis` compares the pictures' top edges only from 1101 px (stacked below that), and at 640 px and narrower checks each banner's two figures instead of the shared strip |

---

### 5.26 Area 2: Climate Context Layer (Docs-first)

> **Update (Oct 2026):** the Climate Correlation page no longer carries the methodology block, the sources table, the derivation, the scenarios or the Country view: the first three are on Methods & data (§5.29), the scenarios on Scenario Comparison and the shares on Overview and Country Profile (§5.30). Its page title and every link now say "Climate Correlation".

> Full plan, phase table,
> effort assessment and open items. Source requirements:
> `climate_analytics_area2_requirements.docx`; where this section differs, **this section wins**.

| Area | Specification |
|---|---|
| Narrative | Emissions → atmospheric concentration → radiative forcing → temperature anomaly, shown consistently on Landing, Overview, the correlation module, docs and agent responses. Descriptive analysis only — never presented as a climate model; correlation is context, not causal proof |
| Sources | OWID CO₂ (existing, primary for country CO₂); **PRIMAP-hist v2.8** (total GHG, gas composition and country shares — national emissions excluding LULUCF and international transport, country-reported scenario, 1750 to the latest *complete* year; **CC BY-NC-SA 4.0**; years read from the data, never hardcoded) — **EDGAR is shelved for publication** (its IEA-sourced fuel-combustion CO₂ is CC BY-NC-ND 4.0 and no permission has been obtained) and kept for internal validation only; Berkeley Earth (temperature anomaly, 1850+); **NOAA GML Mauna Loa (annual means from 1959; monthly from Mar 1958) spliced to the Law Dome ice-core/firn spline before 1959** — the 1959 splice point, the measured overlap gap and a methodology note are mandatory; Climate Watch optional and deferred. Provenance (source, retrieval date, release id, coverage, units, gas scope, methodology) stored per series |
| Radiative forcing | Copy-only. No dataset, calculation or endpoint; §2.4 states this explicitly |
| Reconciliation | OWID vs EDGAR fossil CO₂ are **not** forced to agree; ~5–8% directional differences (scope, bunkers, cement/process, methodology, vintage) disclosed as a footnote |
| Ingestion | New top-level `pipeline/`: one versioned script per source writing to the store `api/` reads; ISO3 crosswalk built once; international bunkers are not countries: OWID country shares are of the World total, so they sit in a published remainder, and PRIMAP-hist (no bunkers) is of its own country sum; runs **monthly** (existing + new sources), with logs and alerting |
| API | `GET /api/correlation/{meta,concentration,temperature,emissions-temperature,ghg-composition,country-share,scenario-temperature}`, models `Correlation{Resource}Response`. Domain-bounded only — **no** landing-summary, overview-combined or BFF endpoint; pages compose client-side. No new auth (same public read-only class as existing `/api/*`) |
| Headline model | OLS of Berkeley Earth anomaly on OWID cumulative total anthropogenic CO₂ (fossil + cement + land-use), 1850+ (TCRE-style; redefined from fossil-only): slope in °C per 1,000 GtCO₂, R², **Newey-West HAC** CI, range/source/baseline, plain-language "not a climate model" note. EDGAR 1970+ total-GHG pairing is the separate "recent all-gas relationship" and is never called TCRE. Stability check: **block bootstrap** (§1.3.6) |
| Harmonized layer | `pipeline/derive.py` + `pipeline/harmonize.py` run as a derived stage after the sources and write `data/climate/indicator_catalog.json`, `harmonized_global_annual.csv`, `harmonized_country_annual.csv`: stable indicator ids with unit, scope (global/country), kind (level/cumulative/anomaly/uncertainty), source-series provenance link and own coverage; integer calendar-year keys, explicit nulls, no interpolation; level series get year-on-year %, a trailing 5-year mean and indices to 1990 / 1970 / pre-industrial (only where the baseline value exists and is > 0); anomalies are never indexed (−0.13 °C in 1850) and carry both native references and the trailing mean; every derived entry inherits its base's description and caveats and every provenance link carries the source's checksums; the API reads these precomputed tables, never recomputes them. `align_pair` produces correlation-ready aligned frames with every omitted year and reason, refusing cross-scope pairs and overlaps under 20 years |
| Correlation analytics (Phase 1.3) | Precomputed in `pipeline/correlation.py` (derived stage after `harmonize`), read by the API. Headline: OLS of the 1850–1900 anomaly on OWID World cumulative **total anthropogenic CO₂ (fossil + cement + land-use)**, slope 0.520 [0.480, 0.559], with fossil + cement only (0.797) as the labelled secondary and the AR6 range 0.27–0.63 shown with both; **Newey–West HAC** (maxlags ⌊1.5·n^(1/3)⌋) CI, with plain SE, window grid (start 1850/1900/1950/1970), residual **block-bootstrap** stability (seeded) and a decade holdout; the 1970+ PRIMAP all-gas view is separate and never called TCRE; composition and country cumulative share from PRIMAP-hist/OWID; scenario translation is incremental (slope × Δcumulative from the last observed year, rest-of-world share held flat), anchored on the trailing 5-year mean anomaly, stale-scenario guarded, labelled illustrative. |
| Source vintage | Every series records its source's last-modified/release stamps. A stale source (e.g. the Berkeley Earth download, last modified 2025-01-10, ending 2024) raises a pipeline deviation. **Superseded 2026-10-06:** Berkeley Earth moved to a high-resolution annual file (preliminary; reconciles with the Jan-2026 report) and the S3 download is retired; the paragraph below describes the retired file. That vintage implied 2024 ≈ 1.62 °C above 1850–1900 while Berkeley's Jan-2026 report text implies ≈ 1.52 — a baseline mix-up was ruled out; until reconciled the headline regression output carries a caveat naming the file vintage and the unreconciled ~0.1 °C discrepancy |
| Licensing | OWID CC BY 4.0 for its compilation (its README says third-party data it republishes stays under the original authors' terms — not yet verified individually); NOAA GML public domain (cite); Law Dome cite; Berkeley Earth **CC BY-NC 4.0** (non-commercial only; attribution to Berkeley Earth with a reference to www.berkeleyearth.org; commercial use needs a licence from them — corrected 2026-10-02, it was recorded as CC BY 4.0 in error); **PRIMAP-hist CC BY-NC-SA 4.0** — the platform is non-commercial, and published derived datasets carry the NC-SA notice with attribution (authors notified 2026-10-02; the maintainer confirmed by email on 2026-10-08 that NC-SA is authoritative — the dataset YAML omitting ShareAlike is a mistake — and that all upstream licences are compatible, so no further restrictions are passed on; an informal confirmation); EDGAR shelved (see above) |
| Total-GHG source and completeness | `ghg-composition`, total GHG and country shares come from PRIMAP-hist v2.8 (country-reported scenario, `no_extrap` file, AR5 GWP-100 baskets, category `M.0.EL`); the extrapolated variant is never ingested. A trailing year is published only if complete: for each gas series, emission-weighted coverage (share of the previous year's emissions still reported) ≥ 98% and the national total within ±15% of the prior year; failing trailing years are trimmed and noted (PRIMAP's 2025 fails: CH₄ 2.0%, N₂O 0.06%, F-gases 0.0% coverage, total −28.3%). International aviation/shipping are not in PRIMAP-hist, so the all-gas view is national-only |
| EDGAR (shelved) | Not published: the IEA fuel-combustion CO₂ in EDGAR (88.5% of its CO₂, 65.5% of its total GHG in 2023) is CC BY-NC-ND 4.0 and ND bars sharing the transformed series; no permission yet. `pipeline/edgar.py` stays dormant for internal validation (`--source edgar` only, output in `data/internal/edgar/`). IEA permission will be pursued later if the sector detail proves worth it |
| Validation | the source/baseline validity matrix is restated for the PRIMAP-hist source in Phase 1.4's docs (EDGAR-based combinations no longer apply); unsupported combinations are rejected, never silently substituted; source gaps return explicit nulls + notes, no silent interpolation |
| Baseline offset | Berkeley 1951–1980 → 1850–1900 offset computed from Berkeley's own data; value and derivation published in `/meta` |
| Scenarios | Illustrative, partial-coverage translation: OWID World cumulative CO₂ to the last observed year + the expanded set's scenario pathways (39 countries on the Dec 2026 data) + rest-of-world **share of global held at its last-observed value** (`global_t = covered_t / (1 − RoW_share)`; bunkers fall inside RoW), OWID CO₂ slope. The RoW assumption is stated in the endpoint's response metadata. Labelled implied outcomes, not projections |
| Country view | Cumulative share of global (territorial) emissions beside the global temperature line; no per-country regression or attribution |
| Global totals | Regression X-variable and the OWID country-share denominator are the same OWID World row (bunkers included; this amended the earlier shares rule), so OWID shares sum to less than 100 and the remainder is published beside them. PRIMAP-hist has no world aggregate and excludes bunkers, so its shares are of the sum of its own reporting areas and sum to 100. `/api/correlation/meta` (`two_global_totals`) and endpoint docs say so |
| IPCC comparability | The slope will not match the IPCC TCRE (~0.45 °C/1,000 GtCO₂): OWID fossil CO₂ + cement excludes land-use emissions and the slope absorbs co-varying non-CO₂ forcing. Methodology copy names these differences explicitly  |
| Frontend | Landing: four-step band + ≥2-banner carousel (keyboard accessible; auto-rotates every 10 s, controlled only by a Pause/Play button, slides sideways, paused under reduced motion; compact one-row controls on phones); Overview: climate KPI strip, correlation chart, map/ranking, share section, pathways teaser, "Why emissions matter" card; new Temperature & GHG Correlation module; per-module baselines (§2.5 of the requirements). **Status (2026-10-05): built and merged, not yet deployed — deploy plan recorded.** Phone (≤ 640 px): Overview and module anchor rows are one scrolling line; the Overview page year is a chip opening a bottom sheet. Every figure shown comes from the API; fixed copy is limited to baseline/source labels, the IPCC AR6 range, the methodology baseline table and the Overview tier label |
| Globes | Landing globe: continuous rotation 1970–2024, legend, controls, year slider and total always visible, only the per-country MtCO₂ labels hidden while it spins (**reverses §5.25's decade steps**; owner amendment 2026-10-04). Overview choropleth: decade stops 1970…2020, 2024 at ~1.5–2 s with synchronized cards, plus year-by-year scrubbing |
| Agent / MCP | Tool wrappers over the same governed endpoints, intent routing (emissions / climate / combined), correlation-vs-causation and no-country-attribution guardrails; tracked in `services/mcp-server` and `services/agent` docs. **Section 3 design written 2026-10-08**: seven new MCP tools over `/api/correlation/*` (`services/mcp-server/SPEC.md` §5.1), agent capability in `services/agent/SPEC.md` §15 — deterministic caveat channel, model-facing payload cap, `follow_up_links`, 2×3 starter grid; validated on Sonnet. Not yet implemented |
| Scope | The notebooks (Weeks 1–5) and §§1–4 unaffected; existing OWID/ML 1990 baseline and all existing API contracts unchanged |


---

### 5.27 Fixes from the 2026-10-11 Accessibility / PWA / Mobile Audit

> Findings, the
> decisions behind each fix, what was deliberately left alone, and the verification:
> Earlier accessibility/PWA/mobile work is §5.10.

| Area | Specification |
|---|---|
| Service worker | API responses are cached `NetworkFirst` (5 s timeout) in `api-cache`. The route pattern is built by `apiRuntimeCachePattern(base)` (`lib/basePath.ts`) and matches the request's **full URL**, anchored after the origin. Only HTTP 200 responses are stored; at most 80 entries, 7 days. The Data Explorer's rows are the exception, in their own cache of 3 (§5.38) |
| Contrast | Text on a primary button meets 4.5:1 in every theme and state. In the dark themes that is a dark-ink label on the brand fill (`syena-design-system`) |
| Reflow | No page scrolls horizontally at 320 CSS px. In the compact header the wordmark shrinks and truncates; the Menu button never does |
| Phone charts | The Scenario treemap drops its side colourbar below the phone breakpoint |
| Titles and announcements | Every routed page has its own `document.title`, including pages that are not navigation items. A polite live region, present from first paint, announces "<Page> page" on each in-app navigation |
| Naming | No `aria-label` on role-less elements; use visually hidden text |
| Target size | Interactive controls are at least 24 x 24 CSS px |

### 5.28 Cumulative CO₂ on Historical Trends and Country Profile

> Design, decisions
> and test plan.

| Area | Specification |
|---|---|
| Source | `data/owid-co2-data.csv`: `cumulative_co2` (Mt), `share_global_cumulative_co2`, `share_global_co2`. Fossil and cement CO₂, excluding land use. The cumulative figure counts from each country's first record; the charts show 1970 onward |
| `GET /historical/cumulative` | Query `countries` (max 10), `scope` (as `/historical/timeseries`), `from_year` (optional, 1970 to the latest year; The series is rebased to the emissions of that period, each country's cumulative total minus its total the year before, and the response echoes `from_year` and `latest_year`; the loader keeps 1969 as the base year; 422 outside the range). One shared `years` axis; per country `cumulative_co2`, `share_of_world_cumulative`, `share_of_world_annual` aligned to it (`null` where OWID has no value); plus `world_cumulative_co2`. 404 country outside `scope`, 422 over the cap, 503 missing file or columns |
| `GET /countries/{country}/cumulative` | Optional `from_year` (as above; the `latest` figures and `rank` / `rank_of` are then those of the period, e.g. China from 1990 = 244,176 Mt, 22.93%, rank 1 of 215). `years` and the three series for one country, plus `latest` (`year`, `cumulative_co2`, `share_of_world_cumulative`, `rank`, `rank_of` among sovereign, iso-coded countries; `null` when the country has no value) |
| Existing endpoints | `/historical/timeseries`, `/countries/{country}/profile` and `load_raw()` (1990 start) are unchanged |
| Historical Trends | Chart-card switch Annual / Cumulative / Share of world. `?view=` selects it; the metric selector is disabled outside Annual. Cumulative: stacked area, largest first, grey Rest of world (World minus the countries shown), each country keeping its picker-order colour. Share: one line per country. The chart's own unified hover reads a year |
| Country Profile | Last section `#cumulative`: three figures and a chart of share of the cumulative total (solid) vs share of that year's emissions (dotted) |
| Scope line | States the basis (fossil and cement, counted from first record, shown from 1970; shares are of the World total including international aviation and shipping) and links to Climate Correlation, whose country shares use the same denominator |
| Counting from | Both pages get a toggle, "Since records began" (default) / "From a year" with a year select (1970 to the latest year), in the URL as `?from=YYYY`. From a year, Historical Trends' Cumulative view is titled "CO₂ Emitted Since YYYY, by Country" (the chart is rebased to zero just before YYYY; the first point is YYYY's own emissions) and Country Profile's figures read "Emitted since YYYY", the share of that period's World emissions, and the rank by the period. Non-CO₂ gases hide the Cumulative and Share of world tabs |
| Agent links | A since-year answer's links carry `from=`; they keep the fixed links for a year before 1970, a period ending before the latest data year, a ranking, and PRIMAP-hist |

### 5.29 Methods & data, and a method note on every page (Shipped: item 2 of the page consolidation)

> Guiding rule: each visual has one owning page; elsewhere it gets at most one line and a link. Methods & data owns how every number is made.

| Area | Specification |
|---|---|
| Page | About is retitled **Methods & data** (route `/about` unchanged) in the rail, footer, page title and route announcement. Seven anchored sections: `#project`, `#sources`, `#baselines`, `#forecasting`, `#correlation`, `#scenarios`, `#limits`, with a sticky jump row like the other pages |
| Sources table | One platform-wide table built from `GET /correlation/meta` (the "Derived" crosswalk row excluded). Columns: source, used for, coverage, vintage, licence, links. Landing pages, a short citation and a short licence come from each source's provenance entry (`landing_links`, `short_citation`, `short_license`, written by `pipeline/presentation.py` and passed through by `/correlation/meta`); the raw `source_urls` stay as a secondary "Data file" link. Climate Watch is gone (not ingested) |
| Moved here | The baselines-by-view table and the temperature-offset note, the 7-step derivation accordion, "Why emissions series differ", the two-totals note and the splice note, previously in Climate Correlation's methodology block |
| Two cumulative totals | A note in Data sources: fossil and industry CO₂ counted from the start of the OWID record (country shares, Home, Overview) against total anthropogenic CO₂ including land use from the regression's start year (the Climate Correlation slope). Both years are read from the API, not typed |
| Guardrails | Stated once, in `#limits`; the derivation's last step points there |
| Method notes | `MethodNote` (two lines plus "Method →") at the foot of Overview, Historical Trends, Country Profile, Forecasts, Scenario Comparison, Data Explorer and Climate Correlation, each linking to its section. Climate Correlation's methodology block, sources table and derivation are removed; its "Methodology" jump link goes with them |
| Stale facts | "Filtered to sovereign nations from 1990 onwards" no longer describes the platform (climate series 1850+, globe 1970+, PRIMAP-hist 1970+, ML window 1990–2018); the forecasting table now says the ML window only |
| Reading width | Body text on Methods & data, and the derivation's step text, stops at 100 characters (`lib/readingMeasure.ts`, about 800 px); tables and cards keep the full content width |

### 5.30 One owner for each visual (Shipped: item 3 of the page consolidation)

> Guiding rule (§5.29): each visual has one owning page; elsewhere it gets at most one line and a link.

| Area | Specification |
|---|---|
| Causal chain | Climate Correlation keeps the full chain. Home's "The chain reaction" is one compact row of the four values (no sparklines, splice or vintage notes) with "How this works → Climate Correlation". Overview drops the "Why emissions matter" prose card and keeps its four KPI cards |
| Scatter | Temperature against cumulative CO₂ stays on Home (Banner 1) and Climate Correlation. Overview's "Why the trend matters" drops the scatter toggle and keeps the emissions + temperature over-time chart, with a link to Climate Correlation |
| Implied temperature by scenario | Moves from Climate Correlation to **Scenario Comparison**, first section (`#implied-temperature`, was `#scenarios` on Correlation), beside the emissions pathways; fed by `useScenarioTemperature`. Overview's "Where today's patterns lead" is one line (the implied range at the horizon year, "Illustrative") with links to Scenario Comparison and Forecasts |
| Cumulative share by country | Overview owns the all-country view (`#share`), Country Profile the single-country one. Climate Correlation's "Country view" (which also re-drew the temperature chart) is removed, with `CountryView` and `lib/countryView` |
| Gas composition | Both stay, each labelled with its source and a line on why they differ, linking the other: Climate Correlation (PRIMAP-hist, global, 1970 on) and Historical Trends (OWID, per decade, selected countries) |
| Climate Correlation jump links | Causal chain, Global relationship, All-gas 1970 on, Gas composition, Method (the closing note) |
| Agent links | `get_scenario_temperature` links to `/scenarios#implied-temperature` and `/climate-correlation#global-relationship`; the cumulative-share tool's fixed links are `/overview#share` and `/overview#top-emitters` (services/agent SPEC.md §15) |

### 5.31 Overview middle: distinct titles, one year control, and Top Movers / % Change on Historical Trends (Shipped: item 4 of the page consolidation)

| Area | Specification |
|---|---|
| Titles | Two charts shared "CO₂ Emissions by Country (year)". The annual map is now **"Where emissions come from, {year}"**; the By Country bar chart keeps "CO₂ Emissions by Country ({year})". The cumulative map's title is unchanged |
| Top Movers, % Change | Both overlapped Historical Trends and Home's "Three stories". They move to Historical Trends (`MoversSection`, `#top-movers` and `#percent-change`, between Emissions Over Time and GHG Share by Decade): the three largest increases and decreases in CO₂, and a signed % change bar for every selected country, from 1990 to the latest year, read from the page's own annual series (`lib/movers.ts`, always CO₂, whatever the chart's gas or view) |
| Overview | By Country stays (it follows the page year) and now spans the width; under it, one line "Top movers and % change since 1990 → Historical Trends" carrying the selection (`?countries=`). The jump link "% Change" is gone; the old `#percent-change` / `#pct-change` ids stay beside the line so bookmarks land |
| Year | Historical's Top Movers and % Change have a **Year** control (`?year=`, default the latest; a year the data lacks reads as the latest) that sets both sections, so the Overview's year-by-year view is kept. The Overview's link on carries `?year=` when the page year is not the latest |
| Overview header | The header Year select and Play are removed (`PageYearControl` deleted). The year is still one value: the map's Play, decade stops and slider move it, and the Share section's Replay animates 1970 → that year. The picker's label now sits on one line with the dropdown and Reset to default |
| Overview anchor row | "Top emitters" reads **All Countries** (the id stays `#top-emitters`, which the agent and bookmarks use); the "Pathways" link is gone, as that section is one line now (its `#pathways` id stays) |

### 5.32 Home: the ranking race is cumulative (Shipped: item 5 of the page consolidation)

| Area | Specification |
|---|---|
| Basis | The Top 10 ranking on Home ranks and sizes its bars by **cumulative CO₂**, everything emitted since the record began (`cumulative_from` from the API, 1750 today; never typed) up to each year, instead of each year's output. Year range unchanged (1990 → latest) |
| Data | No new endpoint. The same construction as the Overview's Cumulative map (`lib/cumulative.ts`): the one all-countries `/correlation/country-share` snapshot at 1989 (also the source of `cumulative_from`) plus the running sum of the annual values the page already holds (`cumulativeSeriesMt`). Shares divide by the World's cumulative total per year from the same remainder series the annual shares use. If the snapshot is unavailable the race is left out, not ranked on another basis |
| Heading and copy | "10 countries, N% of all CO₂ emitted since 1750" (N follows the frame while it plays); a sentence read from the ranking itself (who leads and whether throughout, who climbs or is up from where, who enters the top 10, who slips back or drops out: `raceStory`); "Fossil fuels and industry, GtCO₂ emitted since 1750 to {year}. World total: N GtCO₂." |
| Rows | Rank, name, bar on a fixed 0–max scale, cumulative GtCO₂ and share of the world's cumulative total. The link on is "Cumulative share on the Overview →" (`/overview#share`) |
| Hero banner 2 | The annual figure stays and is explicit, so the two top-10 numbers cannot be confused: "…the 10 largest emitters produced N% of {year}'s emissions" (and the card "Top 10's share of {year} emissions") against the race's "N% of all CO₂ emitted since 1750" |

### 5.33 Home globe: top-10 labels (Shipped: item 6 of the page consolidation)

| Area | Specification |
|---|---|
| Count | The globe names the **ten** largest emitters of the year in view on a desktop or tablet (was five) and **five** on a phone (its globe is about 210 px across): `GLOBE_LABEL_COUNT` and `GLOBE_LABEL_COUNT_PHONE` |
| Basis | Labels rank on the globe's own annual values for the current year (the same series the colours use), so a label and a colour agree |
| Collisions | The design system's `Globe` keeps the earlier of two labels that would touch and hides the later one until turning or zooming moves them apart (syena-design-system PR #69, pin `0e99730`; measured after drawing, re-checked on resize and when a label changes size), so the dashboard lists labels largest first. Checked on the preview at 1990 (Europe shows Germany alone) and 2024 (China intact, South Korea hidden) |


### 5.34 One colour per scenario pathway and per gas (Shipped)

**Status: Shipped 2026-11-10.** syena-design-system #87 (`useSeriesColour`, the slot-5 solid-line check), pin bump #100, app #101; deployed to production as release `455a116` and checked live in both themes (the before/after table is on #101). The Ask `get_scenario_projection` chart was pinned too, found in that check. Follow-ups in `STATUS.md`: `SHARE_PALETTE` and the Ask country × scenario comparison chart.

**Problem (audited live on 2026-11-10 in the light theme, `tidewater`, reading the colours Plotly and the DOM actually drew).**

1. **Chart lines collide.** The design system's `Chart` colours a series `seriesColour(t, s.slot ?? i + 1)`: a series with no
   `slot` takes its list position, even when a pinned series already holds that slot. `ScenarioSection.tsx` pins the pathways
   (`PATHWAY_SLOT = { BAU: 1, Moderate: 2, Aggressive: 3 }`) and leaves Observed, the 5-year mean and the anchor unpinned, so on
   Scenario Comparison BAU is drawn in Observed's colour (`#0096bd`) and Moderate in the 5-year mean's (`#ffb53b`).
2. **Several colour sets for one category.**

| Category | Chart (tidewater) | Other places | Where the other colour comes from |
|---|---|---|---|
| BAU / Moderate / Aggressive | slots 1/2/3: `#0096bd` / `#ffb53b` / `#f7a0ff` | "at a glance" table and BAU panel border: `#FFB54D` / `#5FD8F7` / `#8BD17C` | `ON_DARK` in `ScenarioSection.tsx` |
| | | Ask KPI accents: `#B07A10` / `#0A6E8C` / `#1D726B` | `META.color` in `lib/pathways.ts`, via `pathwayColor()` (whose comment says it matches the line; it does not) |
| CO₂ / CH₄ / N₂O / F-gas | API order, no slot: `#0096bd` / `#ffb53b` / `#f7a0ff` / `#6579f8` | swatch table and the `ShareBar` in the same card: `#FFB54D` / `#5AB4AC` / `#C89CFF` / `#EA5B62` | `GAS_STYLE.color` in `lib/gasComposition.ts` |

So orange means BAU in the table and Moderate in the chart; CO₂ is orange in the table and teal in the chart. The scenario
module and the gas module are also rendered in Ask answers, so the answers show the same mismatch.

**Target: every series pinned, one slot per category.**

| Category | Slot | Drawn as |
|---|---|---|
| Observed (emissions and temperature) | 1 | solid line |
| BAU | 2 | dashed line |
| Moderate | 3 | dashed line |
| Aggressive | 4 | dashed line |
| 5-year mean | 5 | plain solid line (decision below) |
| Temperature anchor marker | 1 | marker, pinned explicitly |
| CO₂ / CH₄ / N₂O / F-gas | 1 / 2 / 3 / 4 | keyed by gas `id`, never by API order |

Nothing relies on position: every series passes `slot`. Swatches, KPI/card accents and the share bar take the colour of the
same slot from the design system, so each category has one colour on the chart, its key and its cards.

**A slot's meaning holds within one chart, its key and its cards, not across the site.** With eight slots, the gases in 1–4
share colours with the scenario series: CO₂ has Observed's colour and CH₄ has BAU's. An Ask answer can show both modules one
after the other, so the same orange means BAU in one card and CH₄ in the next. That is expected, not this bug recurring.

**Constraint: the pathways must be slots 2–4.** The design system validates only slots 1–4 as thin dashed lines: "For the first
four slots (the slots that may be drawn as dashed lines) every candidate must also reach 3:1 against" the data surface, and
"Slots 5 to 8 are fills, bars and areas, or solid lines with markers and direct labels, never dashed lines"
(`syena-design-system/FOUNDATIONS.md`, Categorical, item 3). The pathways are dashed (projection cue), so they take 2–4 and
Observed keeps 1.

**Theme scope (checked in the design system).** `useChartTokens` resolves `data-cat-1…8` through `useResolvedTokens`, which
reads the theme provider's own `scope` element, not the nearest ancestor. `.syn-data-panel` (the dark chart panel) redefines
surfaces and text but not `data-cat-*`, so a consumer resolving the same token names from the same provider gets exactly the
colour the chart draws, in both themes (`night` and `tidewater` differ: for example slot 3 is `#efa7f5` / `#f7a0ff`).

**Design-system change (its own PR).** The palette is unchanged; the validation and the docs change.
- Export the resolved slot colour as a small hook, `useSeriesColour(slot: number): string | null`, built on `useChartTokens`
  and `seriesColour`, with a test, a story line and a note in the `Chart` docs on how a consumer gets the colour the chart draws.
- Add one check to `tokens/generators/run.mjs`: slot 5 drawn as a solid line reaches at least 3:1 against the data surface, in
  both themes.
- Change `FOUNDATIONS.md` (Categorical, item 3) to allow a plain solid line, without markers or direct labels, in slot 5 when
  that check passes.

**App change (files).**

| File | Change |
|---|---|
| `src/lib/seriesSlots.ts` (new) | the single source: `OBSERVED_SLOT`, `PATHWAY_SLOT`, `MEAN_5Y_SLOT`, `GAS_SLOT` (by id) |
| `src/components/module/ScenarioSection.tsx` | pin every series (Observed, 5-year mean, pathways, anchor) from `seriesSlots`; the table swatches and BAU panel border use `useSeriesColour`; `ON_DARK` deleted |
| `src/lib/pathways.ts`, `src/lib/scenarioView.ts` | `META.color` and `PathwayCard.color` removed; `pathwayColor()` returns the slot (or is replaced by a hook) with a correct comment |
| `src/agent/KpiRow.tsx` | the Ask KPI accents from the pathway's slot colour (the only consumer of `pathwayColor()`; Overview's `PathwaysSection` is one line of text with no pathway colours, as §5.30 says) |
| `src/lib/gasComposition.ts`, `src/components/module/GasComposition.tsx` | `GAS_STYLE.color` removed; each chart series gets `slot: GAS_SLOT[id]`; the swatch table and the `ShareBar` `order` use the same slot colours |
| tests: `ScenarioSection.test.tsx`, `countryAndGas.test.tsx`, `gasComposition.test.ts` | assert slots, not hex values |

`src/agent/climateWidgets.tsx` has no scenario or gas colour of its own (it renders the two modules above).

**Out of scope.** `ERA_COLORS` and `SERIES_ON_DARK` (`lib/climateColors.ts`), `components/climate/seriesStyles.ts` and the
landing-page bands colour emissions, concentration and temperature, not scenarios or gases. `ShareSection.tsx`'s
`SHARE_PALETTE` is a separate ten-colour palette (beyond the eight slots), kept deliberately: see §5.36.

**Rejected alternatives.**
- *Copy the palette's hex values into the app.* Quick, but they drift when the palette is regenerated and differ per theme
  (`night` and `tidewater` already differ), which is how the present mismatch arose.
- *Observed first, then the 5-year mean, then the pathways in 3–5.* Puts a dashed pathway in slot 5, which the design system
  does not validate for dashed lines.
- *Keep separate "meaningful" colour sets* (amber for business as usual, greens for mitigation). The design system's
  categorical slots are the only colours validated for contrast and colour-blind separation; colours chosen for their meaning
  would sit outside that validation. Meaning stays in the labels and the dash.

**Decision: the 5-year mean in slot 5 (option c), with option (a) as the fallback.** The design system allows a solid line in
slots 5–8 only "with markers and direct labels", and the 5-year mean has neither (it is named in the legend).
- **(c) Validate slot 5 for a plain solid line: chosen.** A solid line shows its full colour, so slot 5's existing fill checks
  carry over; the design-system PR adds the one solid-line contrast check and the `FOUNDATIONS.md` change above.
- **(a) Markers and a direct end label: the fallback,** if slot 5 fails the new check in either theme. It needs a new `Chart`
  feature: `SeriesKind` is `line | bar | area | marker`, and a line draws markers only on isolated points. It would also put
  markers along about 170 years of data.
- **(b) Slot 1 with a second line style: rejected.** Dashed is the only second style a series can have, and on this chart dashed
  means "pathway".

The theme-scope question is resolved (above): no workaround is needed.

**Verification.** In the design system: the new generator check passes for slot 5 in both themes, and the design-system test
suite runs green. In the app: `npm test` and `npm run build`; then, on the preview in both `night` and `tidewater`, the colours
read from the page on Scenario Comparison (both charts, the 2040 table, the BAU panel), Climate Correlation's gas chart, share
bar and table, and an Ask answer with scenario KPIs and the gas module: each category one colour across chart, key and card, and
no two series on one chart sharing a colour. Reported as a before/after table in the format of the audit above.


### 5.35 Paris temperature goals and external reference values (Docs-first)

**Status: Shipped 2026-11-11.** Approved 2026-11-10 (decided: the backstop dates as proposed, AR6 2028-06-30 and Paris 2028-12-31; the Paris
note only when the question names the goals; the search monthly with a heartbeat). Shipped in order: pipeline A, B, G (#103), API C (#104, merged
through #105), MCP D (#105), agent E (#106, merged through #107), front end F (#107), deployed to production 2026-11-10 with `correlate`,
`scenario_temperature` and `references` rerun. **Follow-up E fix (#108):** the scenario-only answer's lead is built in code and never reached
the Paris prompt rule, so the comparison sentence moved into `kpis.scenario_lead` (see E below). **H (2026-11-11):** pinned tracking issue #111
(label `reference-review`); the claude.ai routine "Monthly reference check" (1st of each month, 14:00 UTC; Claude Sonnet 5.5; GitHub through
the routine's GitHub tools, since `gh` is not authenticated in the cloud environment; `ipcc.ch` and `unfccc.int` added to the environment's
allowed domains); `heartbeat.issue` set to 111 (#112). **Verification done:** a manual run found nothing and left its heartbeat on #111; a test
routine with an entry whose successor exists (AR5 TCRE, superseded by AR6) opened #113 on its first run and reported it "already open" on the
second (closed, test routine disabled); the production `references` stage then read the heartbeat ("heartbeat ok", no deviation). The
verification also found the AR6 range mislabelled "very likely"; corrected to "likely" (#114).

**Problem.**
1. **The scenario answer cannot speak to the Paris goals.** Asked "What do the emissions projections indicate about our pathways to the Paris
   framework targets?", the agent (Qwen 3.8 27B, 2026-11-10) quoted the 2040 implied levels (BAU 1.69 °C, Moderate 1.64 °C, Aggressive 1.59 °C)
   but never named 1.5 °C or 2 °C. Nothing in the platform holds those limits, so the only way to compare is for the model to do it from its
   own knowledge, which the agent's guardrails avoid for figures.
2. **External reference values have no single home and no update path.** The IPCC AR6 TCRE range is written in `pipeline/correlation.py`
   (`AR6_TCRE`, served as `ar6_reference` with a computed `vs_ar6`), again in `climate-dashboard-react/src/lib/climateCopy.ts` (`AR6_TCRE`,
   used by `Ar6Strip.tsx` and the Methods & data text, not read from the API), and in prose in `docs/training/functional/03-benchmarks/`. A
   change means editing each copy by hand, and nothing says when a value may be out of date.

**These are reference values, not data.** They come from dated publications and change only with a new edition: AR6 Working Group I (2021) is
fixed until AR7's Working Group I report; the Paris goals are fixed by the treaty (Article 2.1(a): well below 2 °C, pursuing 1.5 °C, above
pre-industrial levels), and what can change is how crossing them is assessed (the IPCC uses 20-year means against 1850–1900). So they are
versioned with a review date and a reminder, not refreshed.

#### A. One registry: `pipeline/references.json`

Each entry: `id`; `values` and `unit`; `baseline` where one applies; `citation` and `edition` (for example "IPCC AR6 WGI, 2021"); `published`;
`what_it_is` and `what_it_is_not` (one sentence each, quotable); `review_by` (a date); `successor` (what would replace it, for example "IPCC AR7
WGI"). Earlier values stay in git history.

| `id` | Values | Notes |
|---|---|---|
| `ipcc_ar6_tcre` | best 0.45, likely 0.27–0.63 °C per 1,000 GtCO₂ (and the per-GtC form) | moved from `pipeline/correlation.py`'s `AR6_TCRE`, same values; its range was labelled "very likely" until 2026-11-11, corrected to AR6 WGI SPM D.1.1's "likely" (`likely_range`, `vs_ar6.within_likely_range`) |
| `paris_temperature_goals` | 1.5 °C and 2 °C above 1850–1900 | Article 2.1(a); `what_it_is_not`: a single year's or a projection's level crossing a goal is not the long-term warming the goals refer to, which the IPCC assesses on 20-year means |

A loader in the pipeline validates every entry (required fields, a valid `review_by`) and fails the stage on a malformed registry.
`correlation.py` reads the AR6 entry from it and still writes `ar6_reference` (same fields, plus `edition`).

#### B. The comparison, computed in the scenario stage

`pipeline/scenario_temperature.py` writes `paris_reference` (the registry entry) and, per scenario and per line (`headline`, `fossil_only`), a
`vs_paris` block for each goal:

| Field | Meaning |
|---|---|
| `goal_c` | 1.5 or 2.0 |
| `horizon_year`, `implied_level_c` | the last scenario year and that year's implied level, as already published |
| `margin_c` | `implied_level_c − goal_c` (positive = above) |
| `implied_level_above_goal` | `margin_c > 0` |
| `ci95_straddles_goal` | whether that year's `level_ci95` contains the goal |
| `first_year_implied_level_at_or_above` | the first scenario year whose implied level reaches the goal, or null |

The names say "implied level" on purpose. The level is anchored on the observed 5-year mean (1.33 °C in 2024), so it is a smoothed level, but
it is still one year of an illustrative translation, not the 20-year average the goals are assessed on; the block never says a goal is
"breached" or "exceeded". It is recomputed on every run with the scenarios.

#### C. API (pass-through)

`/api/correlation/scenario-temperature` builds `CorrelationScenarioTemperatureResponse` field by field, so `api/schemas.py` and the router add
`paris_reference` and each scenario's `vs_paris` (only for the line or lines the request selects, as for the levels). `/emissions-temperature`'s
`ar6_reference` gains `edition`. No computation in the API.

#### D. MCP server

`get_scenario_temperature` (`services/mcp-server/src/mcp_server/tools/climate.py`) adds `summary.vs_paris` (per scenario, for the returned
line or lines: the margin and the first year at or above each goal) and `summary.paris_note` (the registry's `what_it_is_not`), and its
docstring tells the model to quote them for a question about the Paris goals, 1.5 °C or 2 °C.

#### E. Agent

- The answer-writing prompt (`services/agent/src/agent/prompts.py`): for a question about the Paris goals, 1.5 °C or 2 °C, state where each
  pathway's implied level sits against each goal from `summary.vs_paris`, never compute it.
- **The deterministic scenario lead carries it too (added 2026-11-11).** When the scenario translation is a turn's only data result, the
  answer's lead is built in code (services/agent `SPEC.md` §15.11) and never reaches the answer-writing prompt, so the rule above did not
  apply: the first live runs of the battery case (three each on Qwen 3.8 27B and Claude Sonnet 5) gave the same answer, word for word, with no
  comparison. `kpis.scenario_lead` now adds one sentence for a Paris question, quoted from `summary.vs_paris` (headline line): for each goal,
  each shown pathway's margin in °C and the first year its implied level is at or above it, or how far below it stays, plus a note when the
  95% interval spans the goal. It is left out, not partly written, when any shown pathway lacks the comparison.
- `caveats.py` appends `paris_note` as a fixed scope note when the scenario-temperature tool ran **and** the question names Paris, 1.5 °C or
  2 °C: structural, like the other required statements (services/agent `SPEC.md` §15.3), and only when relevant, since the scenario answer
  already carries several notes.
- A battery case in `evals/run_battery.py` (and so the UI battery): the question above, expecting `get_scenario_temperature` and both goals
  named.

#### F. Front end: one copy of the AR6 range

`Ar6Strip.tsx` and the Methods & data text read the range from the API's `ar6_reference` (served with the headline relationship);
`climateCopy.ts`'s `AR6_TCRE` is deleted. Where the API leaves it out, the strip is not drawn rather than drawn from a stale constant. The
strip's label carries the edition ("IPCC AR6 (2021)"). Drawing 1.5 °C and 2 °C lines on the implied-temperature chart needs a horizontal
reference in the design system's `Chart` (it has `referenceX` only) and is a separate, optional change.

#### G. Detection is monthly; the refresh watches that it happens

The monthly search (H) is what catches an update, within about a month, whatever the review dates say. The risk is that the search silently
stops (the routine is disabled or expires, or its runs fail), so the monthly data refresh checks that it ran, and keeps a long review date only
as a last resort. Nothing here makes the refresh fail.

- **Heartbeat check.** `pipeline.run` reads the last comment on the pinned `reference-review` tracking issue (H) through GitHub's REST API.
  The repository is public, so this is an unauthenticated, read-only call; no token is stored on the host. A last comment older than **45 days**
  is a **deviation** on a `references` source, so the existing notification reports "Area 2 pipeline: deviations flagged" at high priority
  (`build_notification` in `pipeline/run.py`). Not being able to reach GitHub is a deviation too, never a failure.
- **`review_by` as a backstop.** An entry past its `review_by` date is also a deviation. The dates are long and tied to the edition, not a
  cadence: a monthly date would flag every refresh, and a warning that is always on is ignored. Proposed (open question 1): `ipcc_ar6_tcre`
  2028-06-30 (AR7 WGI is expected late in the decade); `paris_temperature_goals` 2028-12-31.

#### H. The search: a separate monthly cloud routine

A scheduled Claude Code routine (cloud, not on the Mac Studio) runs **monthly**:
- reads `pipeline/references.json` from `main`;
- searches for anything that would affect an entry: a new IPCC assessment or special report (in particular AR7 Working Group I), an erratum
  to AR6 Working Group I touching the TCRE range, a COP decision or IPCC statement changing how the Paris goals are assessed;
- when it finds a credible candidate, opens a GitHub issue labelled `reference-review` naming the entry, what changed and the sources, unless
  an open issue already covers it;
- **on every run**, found or not, adds a short comment to one pinned tracking issue (`reference-review`, "Monthly reference check"): the date,
  the entries checked and the outcome ("nothing found" or the issue it opened). That comment is the heartbeat G checks.

It **never edits** the registry or any value: an update is a reviewed PR. It is kept out of the refresh because the refresh is deterministic
and unattended on the production host, and a web search adds a dependency that can fail or hang it and results it cannot judge. Expect
occasional false positives (news coverage of the existing report); an issue is cheap to close. A candidate opens an issue only (GitHub
notifies the owner); the refresh's own notification covers a missed month.

#### Updating a reference

A normal PR: change the registry entry (values, `edition`, `published`, a new `review_by`); re-run the affected stages (`correlate` for AR6,
`scenario_temperature` for Paris); check the outputs that compare against it (`vs_ar6`, `vs_paris`) and the pages and answers that show them;
re-check the training pages that quote the value (a line added to `docs/training/_build/README.md`).

#### Files

| Area | File | Change |
|---|---|---|
| Pipeline | `pipeline/references.json` (new), a loader (for example in `pipeline/common.py`) | the registry and its validation |
| | `pipeline/correlation.py` | AR6 from the registry; `ar6_reference` gains `edition` |
| | `pipeline/scenario_temperature.py` | `paris_reference` and `vs_paris` |
| | `pipeline/run.py` | the heartbeat and `review_by` checks as deviations |
| API | `api/schemas.py`, `api/routers/correlation.py` | pass `paris_reference`, `vs_paris`, `edition` through |
| MCP | `services/mcp-server/src/mcp_server/tools/climate.py` | `summary.vs_paris`, `summary.paris_note`, docstring |
| Agent | `services/agent/src/agent/prompts.py`, `caveats.py`, `evals/run_battery.py` | the rule, the conditional note, the battery case |
| Front end | `src/lib/climateCopy.ts`, `src/components/module/Ar6Strip.tsx`, the Methods & data text | read `ar6_reference`; delete the constant |
| Docs | this section; services/agent `SPEC.md` §15.3; `services/mcp-server/SPEC.md` tool catalog; `pipeline/README.md`; `docs/training/_build/README.md` | |

#### Out of scope

- The agent's general-knowledge answers (for example the Paris answer calling the climate-finance goal "being renegotiated" when it was
  agreed at COP29): they come from the model's training, not the registry.
- The scenario source line that named a fossil-only second line the chart does not draw (`services/agent/src/agent/source_lines.py`;
  fixed 2026-11-11, it now names only the headline slope unless `line='fossil_only'`), the clipped 2040 label and the repeated
  "illustrative" caveat: separate fixes, all done 2026-11-11. The 2040 gap label is no longer clipped: the design system's `Chart` puts a reference
  label left of its line when it would run past the right margin. The caveat now appears twice in an Ask answer (the answer's chip and the guardrail
  note), not four times: there, the embedded scenario section leaves out its own chip and label line, and the source line drops its "illustrative"
  tail. The Scenario Comparison page is unchanged.

#### Rejected alternatives

- *Write the goals into the agent prompt or the front end.* A second copy that drifts, and the model doing the comparison.
- *Compute `vs_paris` in the API or the MCP server.* Only the pipeline knows how the implied levels were made (anchor, baseline, slope).
- *Search for updates inside the monthly refresh.* Puts a network dependency and unjudged results into the unattended production job.
- *Apply found updates automatically.* A new edition must be read for what it measures before it replaces a value.
- *Watch IPCC/UNFCCC pages for changes (hash the HTML).* Cosmetic page changes look like updates; the meaningful signal needs reading.

#### Open questions

None left. Decided 2026-11-10: the backstop dates as proposed (G); the Paris note only when the question names the goals (E); the search runs
monthly, with a heartbeat the refresh checks (G, H), rather than short review dates.

#### Verification

- Pipeline tests: the registry loader (a missing field, a bad date), the AR6 values unchanged after the move, `vs_paris` margins and the first
  year at or above for a pathway that crosses 1.5 °C, one that never reaches it, and a confidence interval that straddles it; a past
  `review_by`, a heartbeat older than 45 days and an unreachable GitHub each producing a deviation and the "flagged" notification (never a
  failure).
- API and MCP tests for the new fields; the agent battery case passing on Sonnet and the local models; the live preview showing the AR6 strip
  from the API with its edition.
- The routine: one manual run that finds nothing for the current registry and leaves its heartbeat comment, and one against a test entry
  whose `successor` already exists (opens an issue, does not duplicate it on a second run); then the refresh reading that heartbeat.

### 5.36 Share bars: the palette stays, and a read-out names every segment (Shipped)

**Status: Shipped 2026-11-11** (PR #122; checked on the preview in both themes on desktop, and by the user on a phone). Approved 2026-11-11 with three edits (folded in below: the stepping buttons' accessibility and ends, the "share of" phrase
from the measure and from the gas split, the hint wording by input type). One app PR (no design-system change), separate from the §5.34
colour work.

**Problem.** `ShareBar` (`components/overview/ShareSection.tsx`), used by Overview's share view and by the gas split in
`components/module/GasComposition.tsx`, names a segment only through its inline label. `segmentLabel()` (`lib/shareBars.ts`) prints
`CODE x.x%` at 8% and above, `CODE` from 3% to 8%, and nothing below 3%. Narrow labels are also clipped (`overflow: hidden`), and on
phones (≤ 640 px) every inline label is hidden. The segments have no title and no hover or tap handler. Screen readers are covered (the
bar is `role="img"` with an `aria-label` listing every name and share), but a sighted mouse or touch user can identify a narrow segment
only by matching its colour against the table. On the live page (OWID CO₂, 2024, ten countries), the flow bar leaves DEU, GBR, JPN, ZAF,
AUS and BRA unlabelled; Japan/Australia and UK/Russia are close in hue and unchecked for colour-vision deficiency.

#### Decisions (taken 2026-11-11; not to be reopened without the trigger in 1)

1. **The palette stays: `SHARE_PALETTE`, app-owned, ten fills.** The share bars do not move to the design system's categorical slots, and
   no fill palette is added to the design system for now. The dark segment label `#071C24` has 5.1:1 (`#EA5B62`) to 12.8:1 (`#D7E740`)
   contrast on all ten fills (re-measured from the code). Once the read-out below ships, every segment is identified by its inline label,
   the read-out or the table, so colour is never the only cue. *Would reopen it:* wanting the share view to follow the theme, or a country's
   colour to match other charts. Either means a theme-aware fill palette in the design system, checked for dark-label contrast and
   colour-vision separation (it would need more than eight fills).
2. **No cross-chart colour matching.** Colours belong to positions: `SHARE_PALETTE[rank % 10]`, by the latest year's cumulative share, so
   a country's colour can change with the selection or the measure. That is accepted. Overview has no per-country line chart to match, and
   eight slots cannot give some forty countries a stable colour each.
3. **The flow bar keeps the stock bar's order.** It is not sorted by its own share. The view compares each country's two shares by
   position, and the fixed order is what keeps the replay from reshuffling segments every year. The flow ranking is already in the
   table's flow column.

#### The read-out

- **What it shows.** One line: the segment's full name (the country's name, not its ISO code; the gas's name; "Rest of world"), its share
  to one decimal (`fmtShare`), and what the share is of, from a new `ShareBar` prop `shareOf` that every caller passes:
  - Overview's phrases follow the measure selector and come from `SHARE_MEASURES` (`lib/shareBars.ts`), never fixed text. Flow: "of
    {year} CO₂ emissions" under both CO₂ measures, "of {year} greenhouse-gas emissions" under All GHGs · PRIMAP-hist. Stock: "of cumulative
    CO₂ since {from}" and "of cumulative greenhouse-gas emissions since {from}", `{from}` being the data's own cumulative start
    (`frames.cumulativeFrom`; the phrase drops "since …" when it is unknown). Example: **"Germany · 1.5% of 2024 CO₂ emissions"**.
  - The gas split passes "of {year} CO₂-equivalent": **"Fluorinated gases · 2.4% of 2024 CO₂-equivalent"**. That one prop is the only
    change to `GasComposition.tsx`.
- **Where.** On a reserved line directly under the bar, in the bar's column, so opening or closing it never moves the page. With nothing
  selected the line carries a muted hint, chosen by input type (`(pointer: coarse)`), not screen width, so a touchscreen laptop gets the
  touch wording: pointer devices "Hover or click a segment to see its share"; touch devices "Tap a segment to see its share, then use ‹ ›
  to step" (a sliver too thin to tap is reached by tapping a wide segment first, then stepping). Theme tokens only:
  `--syn-color-text-primary` for the read-out, `--syn-color-text-muted` for the hint, both already contrast-checked by the design system on
  the page surface in `night` and `tidewater`.
- **Triggers.**
  - *Hover (mouse).* Pointer over a segment shows it; leaving the bar clears it, unless a segment is pinned.
  - *Tap or click.* Selects and pins that segment. Tapping it again, tapping anywhere outside the bar's section, or pressing Escape dismisses it.
    The section, not the bar: its own controls (Replay, the measure switch, the table) keep the read-out open, so a replay can be watched
    with one pinned (found on the preview: with "outside the bar", pressing Replay closed it).
    A tap on another segment moves the pin.
  - *Slivers.* A segment under about 1% can be two pixels wide on a phone, too narrow to tap. While a segment is pinned, the read-out
    shows ‹ and › buttons that step to the neighbouring segment in bar order, Rest of world included. They stop at the ends (disabled
    there), never wrapping round, so every segment is reachable on touch.
- **The selected segment** gets a 2 px outline in `--syn-color-text-primary`, offset 1 px outside the segment, so it shows on every fill
  and on a two-pixel sliver.
- **Replay and data changes.** The selection is held by the segment's code (or "rest"), not its index or value, so during a replay the
  read-out **tracks the live value** frame by frame. If the selected code leaves the bar (another measure or selection), the read-out
  closes. It never shows a stale value.
- **Accessibility.** `role="img"` with its `aria-label` stays the screen-reader path, and the table stays the keyboard path. Segments are
  not tab stops (ten-plus stops per bar to reach what the table already gives). **The one exception** is the ‹ › and dismiss buttons,
  which exist only while a segment is pinned and are real buttons: "Previous country" / "Next country" on Overview, "Previous gas" / "Next
  gas" on the gas split, and "Clear selection". Hover never announces anything. A step with ‹ or › does: the new read-out text goes to a
  polite live region, so a screen-reader user hears what the button changed.
- **Unchanged.** `SHARE_PALETTE`, the segment text colour, `segmentLabel`'s thresholds, the bar order, the table.

#### Files

| File | Change |
|---|---|
| `components/overview/ShareSection.tsx` | `ShareBar`: selection state (code, pinned), pointer and click handlers, outline, read-out line with ‹ › and dismiss, outside-tap and Escape; `ShareSection` passes `shareOf` from the measure to both bars |
| `lib/shareBars.ts` | `SHARE_MEASURES` gains the read-out nouns for the flow and stock phrases |
| `components/module/GasComposition.tsx` | passes `shareOf` ("of {year} CO₂-equivalent") and the stepping noun ("gas") |
| tests: `ShareSection.test.tsx`, `module/countryAndGas.test.tsx` | a segment under 3% gives a read-out naming it and its share; Rest of world; dismiss by tapping again, outside and Escape; ‹ › stepping that stops at the ends and announces politely (hover does not); the phrase follows the measure; the hint follows `(pointer: coarse)`; the read-out tracks a replay frame and closes when the code leaves |
| `STATUS.md` | the `SHARE_PALETTE` follow-up reads "kept deliberately; see §5.36" |

#### Out of scope

- The §5.34 scenario and gas colour work; any palette change (`STATUS.md`, the `SHARE_PALETTE` follow-up).
- Bar ordering; a sortable table (possible later).

#### Rejected alternatives

- *A native `title` tooltip per segment.* No touch support, a delay, and it cannot be styled or checked for contrast.
- *Segments as buttons (tab stops).* Ten-plus stops per bar for what the table already offers by keyboard.
- *A minimum segment width so every label fits.* It distorts the shares the bar exists to show.
- *Leader labels outside the bar.* They collide when several slivers sit together, which is the case to solve.
- *Sorting the flow bar by its own share.* See decision 3.

#### Verification

- `npm test` and `npm run build`.
- On the preview, in `night` and `tidewater`, at desktop and phone widths: hover and tap the smallest flow segment (GBR, about 0.8%) and
  the gas split's F-gas segment, and check that the read-out names each correctly; on the phone, tap a wide segment and step to them with ‹ ›; start a replay with
  a read-out open and check that it tracks. Screenshots on the PR.

### 5.37 Data Explorer: one data set at a time (Shipped)

The Data Explorer browses each published source series as its own table, chosen with a **Data set** switcher, instead of only the OWID country table (§5.5). Seven data sets, one per public `provenance.json` series, listed in chain order: Country emissions (OWID, default), Country emissions by gas (PRIMAP-hist), World CO₂ (OWID), Global emissions by gas (PRIMAP-hist), Atmospheric CO₂ annual (NOAA + Law Dome), Atmospheric CO₂ monthly (Mauna Loa), Global temperature (Berkeley Earth). Each keeps its own grain (country × year, world × year, world × month), filters, units, source, licence and download; they are never joined, so a global value is never repeated on country rows and no country series sits beside the temperature line (`pipeline/README.md`, Pairing).

| Aspect | Detail |
|---|---|
| API | New `GET /api/explorer/datasets` (registry joined with provenance and availability). `/explorer/{meta,data,summary,download}` take `dataset` (default `owid_country`; unchanged behaviour when omitted; unknown → 422; `countries` on a global data set → 422). Climate data sets read the harmonized layer through `climate_loaders`, with columns = catalog indicators whose `source_series` is the data set's provenance series; never recomputed. A missing climate store makes only those data sets unavailable |
| Data set card | Every figure is read from the API at request time (coverage, latest year, counts, release or retrieval date, licence, citation, `excluded_incomplete_years`); only titles, descriptions, the row label and licence-class wording are fixed copy. Licence class is derived in one place from the provenance licence string: `open`, `non_commercial`, `non_commercial_share_alike` |
| Summary | One row per selected non-key numeric column (count, missing, min, quartiles, mean, max), replacing `describe(include="all")`; key and text columns are not summarised |
| Download | A `.zip` of the CSV plus `ATTRIBUTION.txt` built from provenance (source, release, citation, full licence, changes made, caveats); PRIMAP-hist downloads carry the CC BY-NC-SA notice A download with no country or column filter is built once and kept in memory (`api/download_cache.py`: at most 16 files and 64 MiB, least recently used out first); an entry is used only while the table it was built from is still the one being served, so a restart or a reload of the loaders ends it. It does not follow file times, because after a failed refresh the API keeps serving the previous table. Filtered downloads are built each time, since their lists are free-form. |
| Front end | `Select` "Data set" kept in `?dataset=` (`useUrlChoice`); the select drawn in the pinned analysis bar (§5.37.1); a compact two-line data set card that opens the Dataset Preview section (licence `Tag`: positive for open, caution for NC / NC-SA; row meaning, coverage, short source label, vintage, cite and "charted on" links; a one-line share-alike notice and the source's caveats inside it); country picker only for country grains, a one-line note otherwise; units in table headers; `MethodNote` text from the API. No design-system change |
| Units | From the indicator catalog for the climate data sets; for OWID, from OWID's codebook (`owid-co2-codebook.csv`), downloaded by the refresh job beside the data file and registered in provenance, shown as OWID writes them. The monthly CO₂ file is not in the catalog, so its two columns carry units in the registry. A missing codebook leaves OWID headers without units; it is a pipeline deviation, never a failed refresh or a 503 |
| Defaults | PRIMAP-hist data sets open at 1970 (the Methods & data baseline); others at full coverage; the slider still reaches the first year |
| Scope | Observed data only: forecasts and scenarios are not in the Explorer. No charts (§5.30). `app.py`, the MCP server and the agent are unchanged |

#### Decisions

1. **Download is a zip**, so the licence and citation always travel with the data (NC-SA requires it for published derived data). Rejected: `#` comment lines in the CSV (some readers and Excel show them as rows); attribution on the page only.
2. **Summary is per column, numeric only, for every data set including OWID.** Rejected: keeping `describe(include="all")` for OWID (two code paths, empty rows, a meaningless mean of Year).
3. **OWID units come from OWID's codebook**, not a hand-written map of 79 columns, which would drift.
4. **Forecasts and scenarios are not data sets here.** Different grain (country × year × model or scenario, with intervals) and model outputs, not observations; a separate change if wanted.
5. **`primap_country` uses the same sovereign rule as OWID**: crosswalk `entity_type == "country"`, then `NON_SOVEREIGN` matched on `owid_name`, falling back to `primap_name` where it is blank. (Today every crosswalk row is `country`, so the second step does the work.)
6. **Chain order only in the switcher**, no group headings (grouping `Select` options would need a design-system change).
7. The PRIMAP-hist authors were notified on 2026-10-02 (§5.26, Licensing); no further notice.
8. **The Explorer serves what the API loaded, until it restarts.** Its tables are built through the same process caches as every other endpoint, never from the files directly: the refresh job restarts the API only for an approved run and, after a failed week or an urgent summary, leaves it serving the previous data because the new files may be partly written or unapproved. Each table carries the provenance entry read when it was built. *Known limit:* the pipeline writes each source's provenance before the harmonized layer, with no common version, so a run that fails in between leaves new provenance beside the previous harmonized CSV; `/api/correlation/*` has the same exposure. Closing it needs the pipeline to publish data and provenance as one versioned snapshot, a separate change. A second, API-wide limit: every loader is lazy and startup warms none, so a first request after a failed refresh, before anyone has loaded that file, reads whatever is on disk. Closing it needs eager loading at startup or an approved snapshot the refresh job publishes; also a separate change.
9. **Changed or settled during the build** (each checked against the real data and the design):
   - *Default columns* are the base series (`level`, `anomaly`, `uncertainty`) plus the temperature 5-year mean; cumulative and derived columns are offered, not shown. Keys come first in their declared order, then the defaults in a fixed order (OWID keeps its long-standing Country, Year, CO₂, CO₂ per capita, Population, GDP, Total GHG), then every other column, so the picker and the opening table read sensibly.
   - *Labels and figures:* column labels are the catalog's names; a column the catalog publishes at stated decimals is written at them (the download keeps every digit); OWID units are OWID's own wording ("million tonnes (Mt)"). The monthly CO₂ data set opens at full coverage.
   - *"Charted on"* follows §5.30, not the first draft: Global emissions by gas (`primap_global`) is charted on Climate Correlation only (Historical Trends shows OWID's composition); Country emissions by gas on Overview and Country Profile.
   - *Downloads fail closed.* A climate data set is downloadable only if its provenance names a licence and a citation, and the two PRIMAP-hist data sets must give CC BY-NC-SA; otherwise 503, while browsing still works. `ATTRIBUTION.txt` lists every citation the provenance carries, prints the OWID land-use terms its licence refers to, and discloses derived and cumulative columns as computed (the catalog cannot say which cumulative series a source publishes itself, so all are disclosed).
   - *Front end:* where the select and card sit was settled again in §5.37.1 (the select pinned in the analysis bar, a compact card at the start of the Dataset Preview section); the first build put both in the page body under the jump row, which let the select scroll away. An empty column selection fetches nothing (the API reads an empty list as "all columns").
   - *Checked, no change needed:* the AG Grid pager the first draft worried about is `display: none` and hidden from assistive technology, so no design-system change.

#### Verification before building

Checked against the Mac Studio's `data/climate/` on 2026-11-24: derived catalog entries carry `source_series`; the catalog has 6 `primap_country_annual` indicators (no derived ones) and 5 for temperature; `co2_concentration_monthly_mlo.csv` is `year, month, co2_ppm, co2_deseasonalized_ppm` and is not in the catalog; all 207 areas in `harmonized_country_annual.csv` are `country` in the crosswalk (2 of its 220 rows have no `owid_name`); `owid_country_co2` is in provenance; only `DataExplorerPage` calls the summary and download routes; OWID's codebook has `column`, `description` and `unit`; the design system at the pinned commit has `Option.disabled`, `Tag` `positive`/`caution`, `DataTableColumn.unit` and a pinned first column.

#### Delivery

Shipped 2026-11-24 as: this spec (#126); the codebook download and its provenance entry (#127); the API (#129, after six review rounds); the page (#131, which replaced #130: GitHub closed that stacked PR when #129's branch was deleted); the follow-ups recorded in `STATUS.md` (#132); and this update with `ARCHITECTURE.md`.

**Not deployed by that.** Merging is not a deploy. Until the refresh job next runs after the codebook change is deployed, `data/owid-co2-codebook.csv` does not exist on the production host, so OWID column units are `null` there (the headers show no unit line; nothing fails). The two API-wide follow-ups (eager loading at startup or an approved snapshot; one versioned data-and-provenance publication in the pipeline) are in `STATUS.md`.

#### 5.37.1 Pinned data set menu, compact card (follow-up, Docs-first)

On the shipped page the Data set select and the card sit in the page body, below the jump links, so after any jump (Summary Statistics, then back to Dataset Preview) both are off screen and the pinned bar shows Countries, Year range and Columns without the data set they apply to. The card is also tall: **252 px** at 1440 (the four-fact list wraps Licence onto a second row and the full source name takes three lines), beside a pinned area (analysis bar plus jump row) of **202 px**.

| Aspect | Detail |
|---|---|
| Select | The first page-wide filter: drawn in the analysis bar through `PageFilters`, before Countries, Year range and Columns, and first in the phone's controls sheet. It lives in the Explorer's stable body, never in the keyed subtree, so it keeps focus across a data set change. Unavailable data set: the select stays; the warning alert shows in the body; no card |
| Shell | `PageFilters` keeps its API, but the shell counts registrations (`registerFilters` returns an unregister function; the layout holds a count and shows the slot while it is above zero) instead of toggling a boolean. A page may then hold more than one: the keyed content's filters remount on every data set change, and a boolean would drop the slot (and the select's portal, and the phone's Filters button) while the next data set loads |
| Card | Not pinned. Two lines: the description; then licence `Tag` · "One row: …" · coverage · the short source label (`source_label`, not the full provenance name) · vintage (with "preliminary release" when flagged) · How to cite · Charted on. Target at 1440: card ≤ 80 px without a notice, pinned area ≤ ~210 px |
| Notice and notes | A CC BY-NC-SA data set adds one line inside the card, below a hairline, with an info icon, naming the licence and the source and saying the download carries the notice. The source's caveats (any data set that has them) sit in a closed "Source notes (n)" disclosure inside the card: one click away, no height when closed. `LicenceNotice` and the separate `InlineAlert` go |
| Jump target | The card is the first child of a `<section id="dataset-preview">` that holds the card, the Dataset Preview heading, the table, the pager and the download, so the jump link lands on the card and the table. The jump items keep their ids, so the scroll spy and deep links are unchanged |
| Phone | The top bar's summary names the data set (the title alone; a year range only if it needs no new data path), and the data set is first in the existing filters sheet. The page chrome moves into the body, which knows the data set, and exactly one `PageChrome` is mounted at a time (a bare one only while the list loads) |

**Decisions**

1. **Pin the select, not the card.** Rejected: pinning the card (about 450 px pinned on a 732 px-high window); leaving the select in the body (it scrolls away after any jump).
2. **A count, not a boolean, in the shell.** The other pages each hold one `PageFilters`, so their behaviour is unchanged. The registration function is stable (`useCallback`), so the effect that registers does not re-run each render. The one test that builds a context by hand (`AgentPage.test.tsx`: `{ set, setHasFilters, slot }`) is updated with the new member.
3. **The select is wider than the first draft said.** The longest label, "Atmospheric CO₂, annual · NOAA and Law Dome", is 291 px of text in the select's own font, about **345 px** as a box with its padding and chevron, so a 300 px basis truncates it. Use `flex: 0 1 350px; min-width: 260px`. With the existing controls (210 + 152 + 199 px, 14 px gaps), four controls fit one row down to about a 1225 px-wide window (so 1280 stays on one row) and wrap to a second row below that (the basis decides where, because a wrapping row wraps before it shrinks).
4. **The phone styles key on the shell, not on 640 px.** The shell turns the analysis bar into a sheet below its `compact` breakpoint (49.75rem, 796 px), and in the sheet the controls are a column. A width basis on the select would be a height there. The select's width rules therefore apply outside the sheet only (`[data-syn-menu="inline"]` marks it), and inside it the sheet's own `width: 100%` governs.
5. **The notice reads the licence name from the API's `short_license`**, which carries a suffix ("CC BY-NC-SA 4.0 · non-commercial"): the name is the text before the first " · ", in one helper with a test that pins the real strings. *Default; a `licence_name` field on `/explorer/datasets` is the cleaner follow-up if the rule proves brittle.*
6. **Settled mockup points (defaults, each a one-line change):** the card names `source_label` and the version shows in the vintage ("Published 2026-09-29 (v2.8)"); coverage keeps the mockup's wording, "1750–2024 · shown from 1970" (the slider still reaches the first year); this replaces the shipped "opens at 1970", which `coverageText` (`lib/explorerDatasets.ts`) and its test still write until the page PR changes them; every global data set says "A global series: no country filter" and the monthly one "One station: no country filter"; the phone card carries the same facts as the desktop card, wrapped; the source notes use the design system's `Accordion` if it fits the card's height, otherwise a native `<details>` styled with tokens. The mockups' phone top bar (a "Filters" text button, a two-line title and summary) and the sheet's "Done" button are mockup drawings: the real shell has an icon-only controls button, a product-name line and a close icon, and does not change.

**Checked before building (2026-11-25, the preview and the shell code):** the slot is `display: contents` inside a wrapping flex row with `align-items: flex-end`, so the select becomes a sibling of the other filters; the controls sheet renders the same slot; the top bar's summary truncates with an ellipsis, so it cannot push the Filters button off a 390 px screen. *Not yet observed:* that two portals into one container keep their mount order across a remount of the second (React appends portal children in commit order, so it should); a test pins it, and CSS `order` on the select is the fallback. Pinned area 202 / 202 / 228 px and card 252 / 220 / 252 px at 1440 / 1280 / 1024 wide.

**Delivery:** four PRs: this spec; the shell counter and its tests (Copilot review loop, kept separate so a regression on another page is easy to bisect); the page, card, styles and tests (checked on the preview at 1440 × 732, 1280 × 800, 1024 × 768 and 390 × 844); then marking this Shipped and recording what changed in the build.

**Follow-up (2026-11-26), from the owner's review of the preview.** Two fixes, each its own PR through the Copilot review loop, and two points left as they are.

1. **Focus in the phone's filters sheet.** On a phone, after a data set is chosen in the sheet, keyboard focus lands on the sheet's "Close analysis controls" button instead of staying on the Data set menu (on a desktop, where there is no sheet, it stays). *Cause (reproduced in the design system):* `useFocusTrap` took `onEscape` as an effect dependency, and the shell passes a new function every render, so every re-render while the sheet is open handed focus back to where it was before the sheet opened and then moved it into the sheet's first control, the close button. Here the re-render is the page changing its top-bar summary to the new data set's title. *Fix, in the design system (the nav drawer and `ChartCard` share the hook):* only activation takes focus; the latest `onEscape` is read through a ref, so a re-render while the trap is active leaves focus where it is. Then the pin bump here, with the test that matters to this page: in the sheet, a data set switch leaves `document.activeElement` on the Data set menu.
2. **The card's height.** Target about 80 px for `owid_country` at 1440 × 732 and at 1280; measured 116 px at both. The review's diagnosis was that "Charted on …" sits on a third line while the second has room. In the markup it is already the last item of the one wrapping facts line (`.explorer-facts-line`), so there is nothing to move; it wraps because the facts do not all fit one row, and the licence `Tag` is the tallest item in that row (the default size is about 32 px; the text beside it is shorter). *Fix:* the design system's small `Tag` (`size="small"`, which exists, so no hand-styling) and the card's spacing, measured in a real browser at 1440 and 1280. Whether the facts then fit one row at each width is measured and reported, not assumed: where they do not, the card is two rows of facts and the number says by how much.
3. **Left as they are, pending a decision:** at 1024 px the analysis bar wraps to 258 px (304 px with the jump row; the select is about 350 px wide); and the column headings use the catalog's full names, with mixed "CO2"/"CO₂", "1850-1900" and "MtCO2e"/"Mt CO2".
4. **Known, not a bug:** OWID column units are empty until the monthly refresh downloads the OWID codebook.

### 5.38 Column filters on the tables

Every table had column filters before the move to the design system, through the old table's default, and lost them in the move. The design system's `DataTable` now has them when asked (`filterable`), and all ten tables ask: Key statistics (Country Profile), cumulative emissions (Scenario Comparison), the forecast summary, model comparison and ETS parameters (Forecasts), the preview and summary statistics (Data Explorer), and the three table widgets on the Ask page. No column opts out. A numeric column has a number filter on its value; any other column a text filter on what the cell shows, except the word columns below, which have a checklist of their values (`valuesFilter`): a search, Select all, Select none, Clear, and each distinct value with its row count; with nothing ticked every row shows. Summary Statistics and the download do not follow the preview's column filters; while one is applied, a line under the table says so.

**Checklist columns.** Country (forecast summary, five-model comparison, ETS parameters, cumulative emissions and the Ask tables), Best Model (the five-model comparison, on its page and on Ask), Direction (change summary), Gas (emissions by gas), Source (data sources), Unit (Data Explorer summary) and the Data Explorer preview's key columns other than the year (country, ISO code, month). Year and every figure keep the number or text filter. Several of these tables have one row per value; the checklist is there to pick a set of them at once. A data set with no units lists one value, "(blank)", under the summary's Unit.

**The preview holds the whole selection.** The preview used to show 50 rows at a time, as it did before the move, so sorting and every column filter reached only the page shown: a country list named two countries of 218. It now asks for every row of the selection, and there are no pages.

| Aspect | Detail |
|---|---|
| API cap | `/api/explorer/data` takes `page_size` up to 60,000 (it was 500), just above the largest data set, country emissions by gas (56,358 rows on 2026-11-30). A fixed cap, not unlimited. A selection past it shows its first rows and says how many there are |
| While loading | The table on screen stays, under its own years, with the loading spinner, until the next one arrives; the column filters and the sort stay with it. A change of data set starts afresh |
| One request per change | The selection is fetched once it has rested for 300 ms, so a drag of the year slider is one request, not one for each step |
| Compression | The API gzips any answer of 1,000 bytes or more for a caller that accepts it (`GZipMiddleware`, level 5; `api/main.py`, `api/tests/test_compression.py`). Whole selections of 17.7 MB and 15.5 MB of JSON leave the server as 2.0 MB and 1.2 MB, in about 90 ms and 45 ms |
| Column types | A figure column keeps its number filter, and a word column its text filter, through a selection with no rows or with the column empty: the page types each column from every answer so far, where the table alone would type it from the rows in hand and drop the filter |
| A removed column | Its filter goes with it: the rows return, and the column comes back unfiltered (the browser check) |
| Offline copies | `api/explorer/data` is cached as the rest of the API is (`NetworkFirst`, 7 days), in its own cache, `explorer-data-cache`, holding the last 3 answers and dropped if storage runs out: one whole selection can be 15 MB or more unpacked, and the shared cache keeps 80 |
| Number formatting | `lib/explorerFigures.ts` keeps one `Intl.NumberFormat` for each number of decimals. A formatter made for every cell took most of the time to draw a large table |
| No on-demand loading | Every selection loads when chosen, with the normal loading state. Through the public preview, gzipped by the API, each data set as it opens is under 0.3 MB; the largest selections are country emissions with all 79 columns, 2.0 MB, and country emissions by gas with every year and column, 1.2 MB |
| Times | Data request to table, 390×844, CPU four times slower, 1.6 Mbit/s, 150 ms, design system `4ff6ac3`, median of three (a laptop in low-power mode): country emissions 2.0 s as opened and 13.3 s with every column; country emissions by gas 2.2 s as opened and 8.9 s with every year. About 9.8 s and 6.5 s of the large two is the download. Measured in the same run on `401504b`, the large two took 18.6 s and 12.8 s |

| Aspect | Detail |
|---|---|
| Source check | `climate-dashboard-react/src/tableFilters.test.ts`: the ten tables by file and caption, each written with a bare `filterable`, no column opting out, and the checklist columns by name. A table or checklist column added or removed fails it until the list is updated |
| Browser check | `climate-dashboard-react/scripts/check-table-filters.mjs <base url>`, 1440×900 and 390×844: a filter button of at least 24 px on every column, no header text under it or outside its cell; every column's filter is of the expected kind, opens in view, closes on Escape and returns focus; every checklist filters by a ticked value, searches and clears, and Escape closes it straight after Clear; each table's first number or text filter filters and clears; the Data Explorer preview holds as many rows as it states; last, a checklist filter and a number filter on columns that are then removed are cleared and do not return with the column. The Ask page's tables are drawn from a canned answer |

---

### 5.39 Emissions change from any start year (Docs-first)

**Problem.** `GET /historical/change-summary`, and the MCP tool `get_emissions_change_summary` over it, always compare with 1990. Asked "since emissions fell everywhere last year, which country fell most?" (Tier 2 case E3), Qwen 4 called the tool in all nine runs of 2026-12-22, as its description invites, and answered with changes since 1990. One answer said last year's change was not in the data, which is false. "Largest percentage increase since 2000" has the same gap.

| Aspect | Decision |
|---|---|
| `start_year` | Optional, default 1990. From 1990 to the year before the latest; anything else is a 422 naming the range, which the MCP tool passes on. "Last year" is the year before the latest against the latest: 2024 to 2025 on the Dec 2026 data |
| `rank_by` | `absolute` (default, Mt, as now) or `percent`. One ranking per call |
| Minimum size, percentage ranking only | At least **5 Mt in the start year**. It applies to the start year because that is the divisor: without it, "since 2000" is led by Laos (+2,397%) and "last year" by New Caledonia (+102%, from 2.6 Mt). Countries at or above it emit 98.6% (since 1990), 99.0% (since 2000) and 99.7% (since 2024) of the latest total of the countries compared. All 39 expanded countries pass it in every one of those years (the smallest is Bangladesh, 14.3 Mt in 1990) |
| The minimum is always stated | The response carries `min_start_mt` and `countries_ranked`; the table title and the answer's summary say "of countries emitting at least 5 Mt in 2024". It is a named default in the API (`DEFAULT_MIN_START_MT`), not a request parameter |
| Counts | Up, down and unchanged always cover every country with both years, whichever ranking is asked for |
| Rows | `co2_start` is added to the change summary's own row type. `co2_1990` stays, filled only when the start year is 1990. `MoverRow`, shared with Overview, does not change |
| Dashboard output unchanged | With no new parameter, every existing field of the response has the same value, and the Ask table has the same title, columns and rows. A test compares both with output saved before the change. No other page uses this endpoint |
| Ask table | The "1990 (Mt)" column takes its year from the result; so do the title, the progress label and the source line |
| Tool description | Says what `start_year` and `rank_by` are for, with "last year" and "since 2000" as examples, and that a yearly question must pass `start_year`. The server instructions stop saying "since 1990" only |

**Figures the tests freeze** (2025 against each start year). These come from the data, calculated separately from the endpoint. The tool's own output is frozen beside the tests (`api/tests/change_summary_frozen.json`) and equals them.

| Start | Scope | Compared | Up / down / same | Fell most, Mt | Fell most, % | Rose most, % |
|---|---|---|---|---|---|---|
| 2024 | sovereign | 220 | 142 / 69 / 9 | Russia −21.8 | Botswana −18.1 | Zimbabwe +14.1 |
| 2024 | expanded | 39 | 25 / 14 / 0 | Russia −21.8 | Taiwan −4.7 | Bangladesh +10.5 |
| 2000 | expanded | 39 | 27 / 12 / 0 | United States −983.5 | Ukraine −51.4 | Vietnam +592.9 |
| 1990 | sovereign | 214 | 159 / 55 / 0 | Russia −782.0 | Moldova −85.0 | Vietnam +1,643.9 |

**142, not 144.** OWID's own growth column shows 144 countries up in 2025. It is calculated before rounding: Albania (4.636 Mt) and Niue (0.008 Mt) are the same in both years at the three decimals published, so the change summary counts them as unchanged. Neither affects a ranking.

**Tests.** Unit tests on fixture data: the default response, the year range, both rankings, a start value just under and at the minimum, and a zero start value. A real-data test, skipped where the data is absent, recalculates the table above from the OWID file without using the endpoint's code. After deployment to temporary copies: E3 and A1 on the live model.

**Order.** The API, the MCP server and the agent change together, and the API must be deployed first: an older API ignores an unknown parameter and would answer for 1990. The MCP tool therefore checks that `baseline_year` in the response is the year it asked for, and reports an error if not.

### 5.40 Privacy notice

**Status: Shipped.** The dashboard logged visitors' IP addresses and said so nowhere. `/privacy` states what is recorded, who handles it and for how long.

| Item | Detail |
|---|---|
| Links | Both footers (Home and the dashboard), and one line under the Ask page's empty prompt, before a first question is sent. Not in the rail or the top nav |
| Model provider | The model is an admin setting (`services/agent/SPEC.md` §14), so the text says questions *may* be processed by Anthropic's API and that visitors don't choose |
| Keep it true | The 30 days are `api/log_retention.py` and `services/agent/src/agent/log_retention.py`. A change to logging, retention, providers or analytics changes the page and its date |
| Question shapes | The page says each question's general shape is recorded and kept for up to 12 months (`services/agent/SPEC.md` §15.26). The sentence and the agent's recording go live together: the page first, then the agent |

## 6. Post-Ship Corrections to the Curriculum Notebooks

> **This section is different from §5.** §5 documents the *separate* reference architecture —
> additional scope, not a correction. This section instead documents
> corrections to the curriculum notebooks themselves (Weeks 1, 3 and 5), found after the fact via
> external comparison, not a scope change. The corrections apply going forward.

### 6.1 Regression Target Leakage & Sovereignty Filter Fixes

**Status: Shipped** —Found by comparing this repo's
Week 1/3 notebooks against an independent implementation of the same
curriculum (an external project); every claim below was verified directly
against this repo's own current code and data before being adopted, not taken on the other
project's word. Three PRs merged (Week 1, Week 3, `api`/`app.py`); deployed to
the Mac Mini and verified live — the Overview "All Countries" tier shows 218 countries in
production, and an on-demand `ghg-data-refresh` run confirmed the notebook fixes re-execute
cleanly in the exact environment the weekly job uses (no hard-fail or soft-flag on the
220→218 count shift, well under the 5% validation threshold).

| Aspect | Detail |
|---|---|
| Regression target leakage | Week 3's `FEATURES` includes `co2_yoy_pct_change` (a same-row function of `co2`), while `TARGET` was same-year `co2`, unshifted — `co2_yoy_pct_change` and `co2_lag1` together algebraically determine `co2` exactly, so the feature leaks the answer. Present in every version of `week3_regression.ipynb`'s git history |
| Fix: next-year target | Introduced `REGRESSION_TARGET = 'target_co2_next'` (`co2` shifted forward one year per country) in `notebook/constants.py`, alongside — not replacing — the existing `TARGET = 'co2'`, which `week4_ets_forecasting.ipynb` still needs for same-year ETS evaluation. `FEATURES` itself is unchanged; under the new framing, `co2_yoy_pct_change` becomes a legitimate "known-as-of-year-Y" input to a Y+1 target |
| Downstream effects | Each country's most recent year loses its training/test row (no next-year actual to shift into); §3.8's recursive forecast loop and its `build_forecast_features` helper needed restructuring — the old loop and its rolling-mean/YoY lookback windows were built around same-year prediction and had already been forced into a one-year-stale approximation by the same leak; MAE/RMSE now measure a genuinely harder "predict next year" task, not directly comparable to pre-fix numbers |
| Sovereignty filter gap | `notebook/constants.py`'s `NON_SOVEREIGN` list never wrongly excludes a real country, but is missing two null-`iso_code` entities — `Kosovo` and bare `Ryukyu Islands` (only `"Ryukyu Islands (GCP)"` is listed). Both immaterial (Kosovo's max annual `co2` is 8.8 Mt; Ryukyu Islands has no `co2` data at all) and absent from the current `data/selected_countries.json` expanded set — verified empirically, not assumed |
| Fix: `iso_code.notna()` | Switched Week 1's operative filter to `df_raw['iso_code'].notna()` (220 → 218 sovereign countries), keeping `NON_SOVEREIGN` as a reviewable audit record with a runtime drift-check logging any divergence between the two, rather than deleting the list outright |
| Three-way mirror fix | The identical `NON_SOVEREIGN`-based gap existed independently in `api/data_loaders.py`'s and `app.py`'s own hand-mirrored `load_raw_sovereign()` (used for the Overview "All Countries" tier and the world map) — both switched to the same `iso_code.notna()` filter for consistency across all three copies |
| Not a curriculum scope change | §3.1's problem-framing text already described a "year Y+1" target before this fix existed — the notebook implementation is what's catching up to the spec, not the other way around |

### 6.2 Week 5 BAU Is a Second ETS Fit on All Observed Years (Backlog B2)

**Status: PR open** (`feat/week5-bau-refit`; becomes *Shipped* when merged) —Backlog B2. Found while building the Area 2
scenario translation (§5.26): Week 5's BAU pathway was Week 4's ETS forecast, fitted through 2018 (`TRAIN_CUTOFF`) so that 2019 onward can be held out for the
forecast-vs-actual chart. That is the right choice for *evaluation* and the wrong input for a *scenario baseline*: the scenarios started in 2025 at a level that
never saw 2019–2024 — **+3.7% above the observed 2024 total** for the expanded set, with per-country steps from −51% to +62% — a discontinuity unrelated to mitigation.

| Item | Detail |
|---|---|
| The fix | **Two fits, not a changed cutoff.** Week 4 is untouched and keeps its teaching job (the forecast-vs-actual demonstration). Week 5 fits the **same model, ETS(A,Ad,N), on every observed year (1990–2024)** per country and forecasts to 2040. |
| Why in the notebook | The notebooks do not run `pipeline/` (the Area 2 expansion), so Week 5 fits the baseline itself; it no longer reads Week 4's `ets_forecasts.csv` and is genuinely independent of Weeks 3–4. `pipeline/ets_baseline.py` is an independent implementation (the Area 2 production feed); the two agree exactly (max difference 0.0000 Mt over 640 values). |
| Result | The first BAU year is **+0.9%** above the observed 2024 total (within ±2%); 37 of 40 countries are within ±5% (Kuwait −13.8%, Netherlands −5.8%, United Kingdom −5.4%). *On the Dec 2026 data (observed through 2025): **+0.3%** above the 2025 total; 37 of 39 countries within ±5% (Kuwait −29.6%, Netherlands −5.5%).* |
| COVID | No outlier handling: the 2020 dip stays in the training data. A backtest fitting through 2021 and 2022 forecast the following years with a median per-country error of 3.5 / 6.4 / 6.8% and 3.9 / 5.5%, against 6.7 / 9.4 / 11.1% and 9.4 / 11.1% for the fit stuck at 2018; interpolating 2020 gave no consistent benefit. |
| New §5.2b | A continuity check (aggregate within ±2%, countries outside ±5% listed) and a single-year anomaly scan. Kuwait 1991 (493 Mt, the oil fires) is the one anomaly in the expanded set (40 countries on the data to 2024, 39 on the Dec 2026 data); it distorts Kuwait's fit and is flagged, not altered. |
| Scope limits (carried in the notebook) | ETS(A,Ad,N) only, no model selection; the expanded set only (aggregates mix large and small emitters); two short, overlapping backtest cutoffs, so it does **not** establish forecast skill over the 16-year scenario horizon; point forecast only; territorial fossil + cement CO₂. |
| Rewritten text | §5.4's interpretation quoted numbers from the old BAU and four claims no longer held (Japan → Indonesia in the top five by BAU; three → two countries beating the best of the original ten; the UK → the Netherlands as the smallest percentage reducer; China 67,700 → 69,100 Mt saved). It was rewritten from the recomputed values. The §5.2b and §5.4 text was rewritten again from the first run on the 2025 data (Dec 2026): China ≈ 55,500 Mt saved (28.7%), Indonesia and Vietnam the two largest percentage reducers above India, the Netherlands, France, Germany, Poland and Italy the smallest, Kuwait's smoothing parameter 0.000. |
| Known limit | The Netherlands' BAU falls 82% over 2025–2040 (to ≈ 19.5 Mt; on the Dec 2026 data, 53% over 2026–2040, to ≈ 52 Mt), a steep extrapolation a damped trend does not flatten quickly; flagged in the notebook. The first-year thresholds would not catch it. |
| Consumers | `api/routers/scenarios.py` and `app.py` build BAU from `ets_forecasts.csv` for 2020–2040; they take BAU from `scenario_projections.csv`, and each country's compare line is observed history up to the year before the scenarios begin followed by its projection (open; safe to ship before the data is regenerated). |
| Not a scope change | Week 5 remains optional; the scenario definitions (BAU, −2%/year, −5%/year) are unchanged. |
| Start year follows the data (Dec 2026) | The Dec 10 2026 refresh failed in Week 5: OWID now ends in 2025, so the hardcoded `SCENARIO_START = 2025` tripped the notebook's own guard. The start is now `LAST_OBSERVED + 1` (2026); the horizon stays 2040 (`SCENARIO_END`; the API's `year_2040`, the dashboard and the MCP tools read it). The API's grey history now ends the year before the first scenario year instead of at a literal 2024, and the dashboard's `SCENARIO_START_YEAR` is 2026. The §5.2b/§5.4 interpretation text quotes numbers from the 2024-based run and needs rewriting from the first run on the 2025 data. |


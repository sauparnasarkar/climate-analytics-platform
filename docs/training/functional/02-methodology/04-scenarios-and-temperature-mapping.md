# Scenarios and Temperature Mapping

> Part of the [Functional Series](../README.md). The platform builds three emissions pathways to
> 2040 and translates them into the *implied* warming they would add, using the relationship
> measured in the [previous document](03-emissions-temperature-relationship.md). This document
> explains each step and, as importantly, how little the result should be read as a prediction.

## 1. The three pathways

| Scenario | Definition | Basis |
|---|---|---|
| **Business as Usual (BAU)** | The damped-trend ETS forecast for each country, refitted on all observed years (1990–2025), continuing from 2026 | Each country's own history |
| **Moderate Mitigation** | BAU reduced by 2% per year, compounding from 2027 | An illustrative bounding case |
| **Aggressive Mitigation** | BAU reduced by 5% per year, compounding from 2027 | An illustrative bounding case |

**What "BAU" means.** It is not "emissions stay flat". It is the model's continuation of each
country's recent trajectory, including declines already under way (Germany's, for
example) and slowdowns (China's). "No policy change" really means "nothing beyond what is already
in the historical trend".

**What the reductions mean.** All three pathways share the first year, 2026. The reductions then
*compound*: in year *n* after 2026, the pathway is BAU × (1 − rate)ⁿ. By 2040 (14 steps on) that is
**25% below BAU for Moderate and 51% below BAU for Aggressive**. Both are applied identically to every country, so they ignore real differences
in how fast a country can change. Nothing links them to GDP, energy mix, carbon prices or
technology costs.

## 2. Why BAU is a second fit

A forecast fitted only to 2018 has not seen 2019–2025. Used as the baseline, it would start 2026
about 4.7% above the observed 2025 total, so every scenario would carry a discontinuity unrelated
to mitigation. The scenarios therefore use the
same model refitted on 1990–2025. A continuity check confirms the result: the aggregate 2026
step is **+0.3%** against 2025, within a ±2% tolerance, and any country outside ±5% is listed
for explanation (two are: Kuwait, distorted by the 1991 oil fires, at −29.6%, and the Netherlands
at −5.5%).

The evidence for the refit is a short-horizon test: forecasts made from data through 2021 or 2022
(pandemic years included) had median country errors of roughly 3.5–7% over the following years,
against roughly 7–11% for the fit stuck at 2018 (a test run before 2025 data arrived). It supports using the full-data fit; it does
**not** show skill over a 15-year horizon.

## 3. The 2040 emissions picture

| | 39 covered countries, 2040 | World-equivalent, 2040 |
|---|---|---|
| BAU | 37,921 MtCO₂ | 42,647 MtCO₂ |
| Moderate | 28,579 MtCO₂ | 32,140 MtCO₂ |
| Aggressive | 18,493 MtCO₂ | 20,798 MtCO₂ |

The 39 covered countries hold 88.9% of the 2025 world CO₂ total. To translate to a global figure,
the **rest of the world is held at its last observed share** (11.1%), so it moves in proportion
with the covered countries. International aviation and shipping fall inside that remainder.
The Aggressive world-equivalent is about half of BAU by 2040.

## 4. From emissions to implied warming

For each scenario and year:

1. **Cumulative emissions since 2025** are accumulated: the scenario's global fossil and cement
   CO₂, plus land-use CO₂.
2. **Land use is held flat** at its trailing five-year mean (about 4,410 MtCO₂ per year, 2021–2025),
   because the scenarios do not model it. This is an explicit assumption, not a finding.
3. **Implied added warming** = the slope (0.494 °C per 1,000 GtCO₂) × the cumulative emissions
   since 2025. The band shown is the slope's 95% interval only.
4. **The level** = an *anchor* + the implied added warming. The anchor is the **mean of the
   observed anomaly over the last five years (2021–2025), 1.36 °C**. It is not the single 2025
   value (1.46 °C), which would bake in one year's natural variability, and not the regression
   line, which sits below the observed anomaly and would make the curve jump at the start.

A second line applies the fossil-only slope (0.754) to fossil and cement emissions only, so the
effect of the definition is visible.

## 5. The result

| Scenario | Added warming by 2040 | Implied level in 2040 (°C above 1850–1900) |
|---|---|---|
| BAU | +0.34 °C | 1.70 (slope-uncertainty band 1.67–1.73) |
| Moderate | +0.30 °C | 1.66 (1.63–1.69) |
| Aggressive | +0.25 °C | 1.61 (1.59–1.63) |

**The scenarios differ by only about 0.09 °C in 2040**, although their annual emissions differ by
a factor of about 2.1. The reasons are what makes the figure instructive:

- 2026–2040 is a short window against the 176 years of emissions already accumulated.
- Most of the 2040 level (80–85%) is warming **already observed** by 2025, before any scenario
  begins.
- What a scenario changes is only the emissions still to come. Relative to BAU's +0.34 °C of
  further warming, the Aggressive pathway adds about 26% less.
- The gap keeps widening each year the pathways stay apart (about 0.019 °C by 2032, 0.087 °C
  by 2040).

## 6. How to read these numbers

| Do | Do not |
|---|---|
| Treat them as *comparative*: how much does a bounded change in the pathway matter? | Quote 1.70 °C as a forecast of the 2040 temperature |
| Note that the band covers only the slope's statistical uncertainty | Read the band as the range of possible outcomes; it excludes scenario, policy and climate-system uncertainty |
| Compare the three pathways with each other | Compare a 2040 level here directly with an IPCC "warming level", which is a 20-year average under defined conditions (see [Benchmarks](../03-benchmarks/04-pathway-comparison.md)) |

The dashboard labels these results "Illustrative · implied outcomes, not projections", and the
output file names them "illustrative, partial-coverage translation", dependent on "the selected
regression period, emissions source and model assumptions".

## 7. Where this appears in the dashboard

| Dashboard element | What it shows |
|---|---|
| Scenario Comparison page | The implied temperature by scenario, 2026–2040 (emissions and temperature for the same three pathways, side by side, labelled illustrative), the three pathways per country, a treemap of cumulative BAU emissions coloured by each scenario's 2040 level against today's, a cumulative table |
| Overview | One line giving the range of implied temperatures at the horizon year, labelled illustrative, with links to Scenario Comparison and Forecasts |
| Methods & data, "Scenarios & implied temperature" | The three pathways and how the implied temperature is calculated |

## See also

- [Forecasting](02-forecasting.md)
- [The Emissions–Temperature Relationship](03-emissions-temperature-relationship.md)
- [Limitations and Uncertainty](05-limitations-and-uncertainty.md)
- [Technical: Time-Series Forecasting](../../technical/01-data-science-ml/04-time-series-forecasting.md)
- [Technical: Multi-Source Data Pipelines §8](../../technical/01-data-science-ml/05-multi-source-pipelines.md):
  how the translation is computed

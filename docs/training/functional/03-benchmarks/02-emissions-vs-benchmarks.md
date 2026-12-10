# Emissions Compared with Benchmarks

> Part of the [Functional Series](../README.md). This document compares the platform's emissions
> series with the Global Carbon Budget, the UNEP Emissions Gap Report and the IPCC. The scope
> columns matter more than the numbers: the sources agree closely once their definitions are
> aligned, and disagree by several gigatonnes when they are not.

## 1. Fossil CO₂ in 2025

| Source | 2025 fossil CO₂ (GtCO₂) | Gases | Bunkers (international aviation and shipping) | Cement carbonation sink |
|---|---|---|---|---|
| **Platform, OWID World row** | 39.0 | CO₂ | Included (1.24) | Not netted out, as far as can be checked |
| **Global Carbon Budget 2026** | 38.4 ± 1.8 | CO₂ | Included | **Netted out** (0.16 GtC ≈ 0.6 GtCO₂) |
| **UNEP EGR 2026** | 40.0 ± 3.2 | CO₂ | Included | Not stated |

PRIMAP-hist ends at 2024 (37.97 GtCO₂, without bunkers), so it has no 2025 row.

The gap between the platform's 39.0 and the Global Carbon Budget's 38.4 is about 0.6 GtCO₂, which
is the size of the cement carbonation sink the latter nets out: adding the sink back to 38.4 gives
39.0. The platform's number therefore appears to be the gross figure. OWID's codebook does not
state its treatment, so this is a consistent explanation, not a verified one.

The same alignment works for the totals including land use:

| | Fossil CO₂ | Land-use CO₂ | Total anthropogenic CO₂ |
|---|---|---|---|
| Platform (OWID / Global Carbon Project), 2025 | 39.0 | 4.35 | 43.35 |
| Platform, less the 0.6 carbonation sink | 38.4 | 4.35 | 42.8 |
| Global Carbon Budget 2026, 2025 | 38.4 ± 1.8 | 4.4 (1.2 ± 0.7 GtC) | 42.8 ± 3.2 |

For 2026 the Global Carbon Budget projects 38.2 GtCO₂ of fossil CO₂ (−0.4%, range −1.5% to
+0.6%, net of the sink) and 5.1 GtCO₂ from land use, 43.3 in total. The platform has no observed
2026 value.

**Land use is the largest relative uncertainty.** Its uncertainty is about ±2.6 GtCO₂ a year
(one standard deviation), compared with ±1.8 for all fossil CO₂.

## 2. Total greenhouse gases

The totals look very different, and almost all of the difference is scope:

| | Platform (PRIMAP-hist) 2024 | UNEP EGR 2026, 2024 | Difference |
|---|---|---|---|
| Fossil CO₂ | 37.97 | 39.8 | +1.8 |
| Land-use CO₂ (bookkeeping) | not included | 4.6 | +4.6 |
| Methane (CO₂e) | 8.42 | 9.3 | +0.9 |
| Nitrous oxide (CO₂e) | 2.73 | 2.9 | +0.2 |
| F-gases (CO₂e) | 1.45 | 1.9 | +0.45 |
| **Total (GtCO₂e)** | **50.55** | **58.5 ± 5.6** | **+7.9** |
| GWP set | AR5 GWP-100 | AR6 GWP-100 | |

UNEP has revised its 2024 total from the 57.7 GtCO₂e in the 2025 report, mainly because of a
change in how the Global Carbon Budget calculates land-use emissions. For 2025 it reports
58.4 ± 5.5 GtCO₂e.

An approximate decomposition of the 7.9 GtCO₂e gap, not a reconciliation:

- **Land-use CO₂ (4.6)** is the biggest single item, a scope difference the platform states.
- **Fossil CO₂ (+1.8)** is mostly the international aviation and shipping that PRIMAP-hist
  excludes (about 1.2 in OWID's 2024 figures); the remainder reflects different inventories.
- **Methane (+0.9)** is the largest gap that is not a scope difference. It was not traced here.
  A similar pattern appears against the IPCC's 2019 estimate (below).
- Nitrous oxide and F-gases add smaller amounts (0.2 and 0.45).

**The same check for 2019 against the IPCC.** AR6 Working Group III estimates net
anthropogenic emissions in 2019 at 59 ± 6.6 GtCO₂e, made up of:

| Component, 2019 | IPCC AR6 WGIII (GtCO₂e) | Platform (PRIMAP-hist, OWID) | Note |
|---|---|---|---|
| Fossil CO₂ and industry | 38 ± 3 | 37.1 (OWID, incl. bunkers); 36.4 (PRIMAP-hist, excl.) | Consistent |
| Land-use CO₂ | 6.6 ± 4.6 | 5.5 (OWID / Global Carbon Project) | Within the IPCC's range |
| Methane | 11 ± 3.2 | 8.2 | Platform is lower |
| Nitrous oxide | 2.7 ± 1.6 | 2.6 | Consistent |
| F-gases | 1.4 ± 0.41 | 1.2 | Consistent |
| **Total** | **59 ± 6.6** | **48.3** (PRIMAP-hist, no land use) | Platform total excludes land use |

Excluding land use, the IPCC's own components sum to about 53.1, against the platform's 48.3, a
gap of about 4.8. Methane (2.8) and fossil CO₂ (about 1.6, largely the bunkers PRIMAP-hist
excludes) account for most of it.

## 3. Growth in 2025

| Source | 2025 growth | What it covers |
|---|---|---|
| Platform, OWID fossil CO₂ | +0.9% | Fossil CO₂ with bunkers; not adjusted for the 2024 leap year |
| Global Carbon Budget 2026 | +1.2% | Fossil CO₂; adjusted for the leap year |
| UNEP, fossil CO₂ (from its rounded Table 2.1) | about +0.5% | Fossil CO₂ |
| UNEP, total GHG | about 0% | All gases including land use |
| UNEP, total GHG excluding land use (derived from its Table 2.1) | about +0.7% | All gases without land use |

The platform and the Global Carbon Budget agree once the leap-year adjustment (about 0.27
percentage points) is allowed for. UNEP's total is flat because its land-use CO₂ fell from 4.6 to
4.1 GtCO₂, offsetting growth elsewhere; UNEP says it is too soon to conclude that global emissions
are peaking. This is the main reason for keeping land use out of trend comparisons.

## 4. Cumulative emissions

| | Platform | IPCC AR6 | Comparison |
|---|---|---|---|
| Cumulative net CO₂, 1850–2019 | 2,528 GtCO₂ (fossil 1,657; land use 871) | 2,400 ± 240 GtCO₂ (Synthesis Report A.1.3) | Within the IPCC's range |
| Share emitted 1990–2019 | 42.2% | "about 42%" | Matches |

The Global Carbon Budget 2026 puts cumulative emissions for 1850–2025 at 2,765 ± 205 GtCO₂;
the platform's figure for the same period is 2,780.

## 5. What this comparison shows

- **Levels agree once scope is aligned.** Fossil CO₂ matches the Global Carbon Budget within
  rounding after the cement carbonation sink; land use and cumulative totals sit inside the IPCC
  and Global Carbon Budget ranges.
- **The platform's total GHG is lower by design, not by error.** It excludes land use and
  international transport, uses an older GWP set, and (not traced here) carries less methane than
  the global inventories.
- **Trends agree better than levels.** Fossil CO₂ growth in 2025 matches the Global Carbon Budget
  once the leap-year adjustment is allowed for.
- **2025 fossil CO₂ is a record** in the platform's series (39.0 GtCO₂ gross); the Global Carbon
  Budget expects a small fall in 2026.

## See also

- [The Reference Landscape](01-reference-landscape.md)
- [Temperature and Concentration Compared with Benchmarks](03-temperature-and-concentration-vs-benchmarks.md)
- [Data Quality and Harmonization](../01-data-sources/03-data-quality-and-harmonization.md): the
  known discrepancies between the platform's own sources

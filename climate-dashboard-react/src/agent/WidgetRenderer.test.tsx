import { readdirSync, readFileSync } from 'node:fs';
import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { Themed } from '../test/Themed';
import { WidgetRenderer } from './WidgetRenderer';
import { TEXT_ANSWER_TAGS } from './types';
import type { WidgetSpec } from './types';

// Same convention as CountryProfilePage.test.tsx/OverviewPage.test.tsx -- Plotly's DOM
// lifecycle is the design system's own test suite's concern; stub Chart down to its own props so
// this file's mapping logic (WidgetSpec.props -> Chart series) is what's under test.
vi.mock('@syena/ds', async (importOriginal) => {
  const actual = (await importOriginal()) as Record<string, unknown>;
  return {
    ...actual,
    Chart: (props: { series: Array<{ name: string; kind?: string }>; yRange?: [number, number] }) => (
      <div data-testid="chart" data-series={JSON.stringify(props.series)} data-yrange={props.yRange ? JSON.stringify(props.yRange) : undefined} />
    ),
    Choropleth: (props: { values: Record<string, number>; valueLabel: string; unit?: string }) => (
      <div data-testid="choropleth" data-values={JSON.stringify(props.values)} data-value-label={props.valueLabel} data-unit={props.unit} />
    ),
  };
});

function widget(overrides: Partial<WidgetSpec>): WidgetSpec {
  return {
    intent: 'text',
    chart_kind: null,
    title: 'Widget',
    as_of: null,
    source_tool_call: 'get_methodology_notes:{}',
    props: {},
    ...overrides,
  };
}

describe('WidgetRenderer', () => {
  it('renders get_historical_emissions as a line chart with one series per country', () => {
    const w = widget({
      intent: 'chart',
      chart_kind: 'line',
      source_tool_call: 'get_historical_emissions:{"countries":["China"]}',
      props: { gas_label: 'CO₂', series: [{ name: 'China', years: [2020, 2021], values: [100, 110] }] },
    });
    render(<Themed><WidgetRenderer widget={w} /></Themed>);
    const series = JSON.parse(screen.getByTestId('chart').dataset.series!);
    expect(series).toEqual([{ name: 'China', x: [2020, 2021], y: [100, 110], kind: 'line' }]);
  });

  it('renders get_historical_emissions as a chart at exactly the series cap', () => {
    const series = Array.from({ length: 10 }, (_, i) => ({ name: `Country${i}`, years: [2020], values: [i] }));
    const w = widget({
      intent: 'chart',
      chart_kind: 'line',
      source_tool_call: 'get_historical_emissions:{}',
      props: { series },
    });
    render(<Themed><WidgetRenderer widget={w} /></Themed>);
    expect(screen.getByTestId('chart')).toBeInTheDocument();
  });

  it('falls back to a table for get_historical_emissions past the series cap, not a spaghetti chart', () => {
    // Reported live: a 209-country call rendered as one unreadable chart with a giant legend.
    const series = Array.from({ length: 11 }, (_, i) => ({ name: `Country${i}`, years: [1990, 2024], values: [100, 90] }));
    const w = widget({
      intent: 'chart',
      chart_kind: 'line',
      title: 'Historical emissions -- many countries',
      source_tool_call: 'get_historical_emissions:{}',
      props: { series },
    });
    render(<Themed><WidgetRenderer widget={w} /></Themed>);
    expect(screen.queryByTestId('chart')).not.toBeInTheDocument();
    expect(screen.getByText('Historical emissions -- many countries')).toBeInTheDocument();
    expect(screen.getByText(/11 series/)).toBeInTheDocument();
  });

  it('falls back to a table for get_forecast_comparison past the series cap', () => {
    const forecasts = Array.from({ length: 11 }, (_, i) => ({
      country: `Country${i}`,
      hist_years: [2018],
      hist_co2: [100],
      forecast_years: [2040],
      forecast_mean: [120],
    }));
    const w = widget({
      intent: 'chart',
      chart_kind: 'line',
      source_tool_call: 'get_forecast_comparison:{}',
      props: { forecasts },
    });
    render(<Themed><WidgetRenderer widget={w} /></Themed>);
    expect(screen.queryByTestId('chart')).not.toBeInTheDocument();
    expect(screen.getByText(/11 series/)).toBeInTheDocument();
  });

  it('caps compare_scenarios_across_countries on COUNTRY count, not raw series count', () => {
    // 4 countries × 3 scenarios = 12 raw series, well past a flat MAX_CHART_SERIES=10 series
    // cap -- but only 4 countries, which is a perfectly readable comparison and must stay a
    // chart, not degrade to a table just because of the scenario multiplier.
    const makeSeries = (n: number) => Array.from({ length: n }, (_, i) => ({ name: `Country${i}`, years: [2020], values: [i] }));
    const w = widget({
      intent: 'chart',
      chart_kind: 'line',
      source_tool_call: 'compare_scenarios_across_countries:{}',
      props: { scenarios: { BAU: makeSeries(4), Moderate: makeSeries(4), Aggressive: makeSeries(4) } },
    });
    render(<Themed><WidgetRenderer widget={w} /></Themed>);
    expect(screen.getAllByTestId('chart')).toHaveLength(3);
  });

  it('draws compare_scenarios_across_countries as one panel per scenario, each country one colour across the panels, on one y range', () => {
    const series = (k: number) => ['China', 'India', 'Germany'].map((name, i) => ({ name, years: [2020, 2040], values: [10 * (i + 1), 10 * (i + 1) * k] }));
    const w = widget({
      intent: 'chart',
      chart_kind: 'line',
      title: 'Scenarios',
      source_tool_call: 'compare_scenarios_across_countries:{}',
      props: { scenarios: { Aggressive: series(0.5), BAU: series(2), Moderate: series(1) } },
    });
    render(<Themed><WidgetRenderer widget={w} /></Themed>);
    // panels in the pathway order, whatever order the result's keys come in
    expect(screen.getAllByRole('heading', { level: 4 }).map((h) => h.textContent)).toEqual(['BAU', 'Moderate', 'Aggressive']);
    const panels = screen.getAllByTestId('chart').map((c) => JSON.parse(c.dataset.series!) as Array<{ name: string; slot?: number }>);
    for (const p of panels) expect(p.map((s) => [s.name, s.slot])).toEqual([['China', 1], ['India', 2], ['Germany', 3]]);
    expect(screen.getAllByTestId('chart').map((c) => c.dataset.yrange)).toEqual(Array(3).fill('[0,60]'));
    // the key is shown once, not once per panel
    expect(screen.getByRole('list', { name: 'Countries' }).children).toHaveLength(3);
  });

  it('falls back to a table past the eight colour slots, so no two countries share a colour', () => {
    const makeSeries = (n: number) => Array.from({ length: n }, (_, i) => ({ name: `Country${i}`, years: [2020], values: [i] }));
    const w = widget({
      intent: 'chart',
      chart_kind: 'line',
      source_tool_call: 'compare_scenarios_across_countries:{}',
      props: { scenarios: { BAU: makeSeries(9), Moderate: makeSeries(9), Aggressive: makeSeries(9) } },
    });
    render(<Themed><WidgetRenderer widget={w} /></Themed>);
    expect(screen.queryByTestId('chart')).not.toBeInTheDocument();
    expect(screen.getByText(/9 countries/)).toBeInTheDocument();
  });

  it('falls back to a table for compare_scenarios_across_countries past the country-count cap', () => {
    const makeSeries = (n: number) => Array.from({ length: n }, (_, i) => ({ name: `Country${i}`, years: [2020], values: [i] }));
    const w = widget({
      intent: 'chart',
      chart_kind: 'line',
      source_tool_call: 'compare_scenarios_across_countries:{}',
      props: { scenarios: { BAU: makeSeries(11), Moderate: makeSeries(11), Aggressive: makeSeries(11) } },
    });
    render(<Themed><WidgetRenderer widget={w} /></Themed>);
    expect(screen.queryByTestId('chart')).not.toBeInTheDocument();
    // Cap is by country count here, not raw series count (11 countries x 3 scenarios = 33
    // raw series) -- the note must say what's actually being counted.
    expect(screen.getByText(/11 countries/)).toBeInTheDocument();
  });

  it('renders get_forecast_comparison, trimming trailing nulls from hist_co2 before joining to the forecast segment', () => {
    // a Copilot review: a trailing null in hist_co2 right before the forecast segment
    // would otherwise create a visible gap in the line at the historical/forecast join.
    const w = widget({
      intent: 'chart',
      chart_kind: 'line',
      source_tool_call: 'get_forecast_comparison:{"countries":["China"]}',
      props: {
        forecasts: [
          { country: 'China', hist_years: [2016, 2017, 2018], hist_co2: [9000, 9500, null], forecast_years: [2019, 2020], forecast_mean: [10000, 10200] },
        ],
      },
    });
    render(<Themed><WidgetRenderer widget={w} /></Themed>);
    const series = JSON.parse(screen.getByTestId('chart').dataset.series!)[0];
    expect(series.x).toEqual([2016, 2017, 2019, 2020]);
    expect(series.y).toEqual([9000, 9500, 10000, 10200]);
  });

  it('renders get_top_emitters as bar with colorValues by default', () => {
    const w = widget({
      intent: 'chart',
      chart_kind: 'bar',
      source_tool_call: 'get_top_emitters:{}',
      props: { year: 2040, emitters: [{ country: 'China', iso_code: 'CHN', co2: 9000 }] },
    });
    render(<Themed><WidgetRenderer widget={w} /></Themed>);
    const series = JSON.parse(screen.getByTestId('chart').dataset.series!)[0];
    expect(series.kind).toBe('bar');
    expect(series.x).toEqual(['China']);
    expect(series.colorValues).toEqual([9000]);
  });

  it('renders get_top_emitters as a choropleth keyed by ISO code when chart_kind is choropleth', () => {
    const w = widget({
      intent: 'chart',
      chart_kind: 'choropleth',
      source_tool_call: 'get_top_emitters:{}',
      props: { year: 2024, emitters: [{ country: 'China', iso_code: 'CHN', co2: 9000 }] },
    });
    render(<Themed><WidgetRenderer widget={w} /></Themed>);
    const map = screen.getByTestId('choropleth');
    expect(screen.queryByTestId('chart')).not.toBeInTheDocument();
    expect(JSON.parse(map.dataset.values!)).toEqual({ CHN: 9000 }); // keyed by ISO code, valued in MtCO₂
    expect(map.dataset.valueLabel).toBe('CO₂ Emissions, 2024, MtCO₂');
  });

  it('renders get_emissions_change_summary combining top_increases/top_decreases into one titled grid', () => {
    const w = widget({
      intent: 'grid',
      title: 'Emissions change since 1990: 154 up, 55 down of 209 countries (sovereign)',
      source_tool_call: 'get_emissions_change_summary:{"scope":"sovereign"}',
      props: {
        top_increases: [{ country: 'China', co2_1990: 2400, co2_latest: 12000, absolute_change: 9600, pct_change: 400 }],
        top_decreases: [{ country: 'Ukraine', co2_1990: 700, co2_latest: 140, absolute_change: -560, pct_change: -80 }],
      },
    });
    render(<Themed><WidgetRenderer widget={w} /></Themed>);
    expect(screen.getByText('Emissions change since 1990: 154 up, 55 down of 209 countries (sovereign)')).toBeInTheDocument();
    expect(screen.queryByTestId('chart')).not.toBeInTheDocument();
  });

  it('renders get_model_comparison as a titled grid Card without crashing on its columns/rows', () => {
    // AG Grid needs real layout measurements it never gets in jsdom (no ResizeObserver-driven
    // width), so -- same as every other DataTable-bearing page in this app -- cell content
    // isn't asserted here, only that the Card/header wiring from props.columns/rows is correct.
    const w = widget({
      intent: 'grid',
      title: 'Five-Model Comparison',
      source_tool_call: 'get_model_comparison:{}',
      props: { columns: ['model', 'mae'], rows: [{ model: 'ETS', mae: 12.3 }] },
    });
    render(<Themed><WidgetRenderer widget={w} /></Themed>);
    expect(screen.getByText('Five-Model Comparison')).toBeInTheDocument();
  });

  it('dispatches get_country_profile by widget.intent, not just source_tool_call, since both widgets share one source', () => {
    const source = 'get_country_profile:{"country":"China"}';
    const props = { years: [2020, 2021], co2: [100, null], co2_per_capita: [7.1, null], yoy_values: [5.2] };

    render(<Themed><WidgetRenderer widget={widget({ intent: 'card', source_tool_call: source, props })} /></Themed>);
    expect(screen.getByText('CO₂ Emissions (Mt)')).toBeInTheDocument();
    expect(screen.queryByTestId('chart')).not.toBeInTheDocument();

    render(<Themed><WidgetRenderer widget={widget({ intent: 'chart', chart_kind: 'line', source_tool_call: source, props })} /></Themed>);
    expect(screen.getByTestId('chart')).toBeInTheDocument();
  });

  it('renders get_country_profile card KpiStats from the last non-null value in each array', () => {
    const w = widget({
      intent: 'card',
      source_tool_call: 'get_country_profile:{}',
      props: { years: [2020, 2021, 2022], co2: [100, 110, null], co2_per_capita: [7, 7.5, null], yoy_values: [3.1, -2.4] },
    });
    render(<Themed><WidgetRenderer widget={w} /></Themed>);
    expect(screen.getByText('110')).toBeInTheDocument();
    expect(screen.getByText('−2.4%')).toBeInTheDocument();
  });

  it('renders get_methodology_notes as labeled text sections', () => {
    const w = widget({
      intent: 'text',
      source_tool_call: 'get_methodology_notes:{}',
      props: { forecasting_methodology: 'ETS(A,Ad,N) Holt damped trend.' },
    });
    render(<Themed><WidgetRenderer widget={w} /></Themed>);
    expect(screen.getByText('Forecasting Methodology')).toBeInTheDocument();
    expect(screen.getByText('ETS(A,Ad,N) Holt damped trend.')).toBeInTheDocument();
  });

  it('renders general_climate_node\'s fixed-literal source_tool_call as plain text, not the unrecognized-type fallback', () => {
    const w = widget({
      intent: 'text',
      source_tool_call: 'general_climate',
      title: 'Climate context',
      props: { text: 'CO2 is the primary driver of anthropogenic warming.' },
    });
    render(<Themed><WidgetRenderer widget={w} /></Themed>);
    expect(screen.getByText('CO2 is the primary driver of anthropogenic warming.')).toBeInTheDocument();
    expect(screen.queryByText(/recognized yet/)).not.toBeInTheDocument();
  });

  it('knows every text answer the agent builds itself, and renders each one', () => {
    // Read from the agent's code: `not_covered` was added there and not here, so "What are Kosovo's CO2 emissions?" showed "not recognized" under its answer.
    const dir = '../services/agent/src/agent';
    const agent = readdirSync(dir).filter((f) => f.endsWith('.py')).map((f) => readFileSync(`${dir}/${f}`, 'utf8')).join('\n');
    const given = [...agent.matchAll(/source_tool_call\s*=(?!=)\s*([^,)\n]+)/g)].map((m) => m[1].trim());
    const tags = given.filter((v) => v !== 'source').map((v) => /^["'](\w+)["']$/.exec(v)?.[1] ?? `unreadable: ${v}`);
    // `source` is a tool call's own key (ui_selection.py). Every WidgetSpec sets one or the other, so none is missed.
    expect(given).toHaveLength([...agent.matchAll(/(?<!class )WidgetSpec\(/g)].length);
    expect(new Set(tags)).toEqual(TEXT_ANSWER_TAGS);
    for (const tag of tags) {
      const { unmount } = render(<Themed><WidgetRenderer widget={widget({ intent: 'text', source_tool_call: tag, title: 'Answer', props: { text: `Text of ${tag}` } })} /></Themed>);
      expect(screen.getByText(`Text of ${tag}`)).toBeInTheDocument();
      expect(screen.queryByText(/recognized yet/)).not.toBeInTheDocument();
      unmount();
    }
  });

  it('renders ui_selection_node\'s context_reuse tag (zero-tool-call turn) the same way as general_climate', () => {
    // SPEC.md correction #22: a turn that reused prior context instead of calling a new tool
    // gets its own distinct tag, not "general_climate" -- semantically different (this path did
    // reuse tool data at some point; general_climate never calls a tool at all) even though both
    // render identically as a single text widget.
    const w = widget({
      intent: 'text',
      source_tool_call: 'context_reuse',
      title: 'Answer',
      props: { text: "India's emissions have grown steadily." },
    });
    render(<Themed><WidgetRenderer widget={w} /></Themed>);
    expect(screen.getByText("India's emissions have grown steadily.")).toBeInTheDocument();
    expect(screen.queryByText(/recognized yet/)).not.toBeInTheDocument();
  });

  it('renders markdown -- headers, bold, and a GFM table -- as real elements, not raw syntax', () => {
    // Confirmed live: agent_node's own unconstrained answers (surfaced via the context_reuse
    // path above) routinely include headers/bold/tables for a detailed comparison, unlike
    // compose_response_node's plain-prose summaries -- raw '##'/'**'/'|---|' syntax showing up
    // as literal text reads as broken, not just unstyled.
    const markdown = [
      '## India vs. Peers',
      '',
      "**India** leads in relative growth.",
      '',
      '| Country | Growth |',
      '| --- | --- |',
      '| India | +452% |',
      '| China | +395% |',
    ].join('\n');
    const w = widget({ intent: 'text', source_tool_call: 'context_reuse', title: 'Answer', props: { text: markdown } });
    render(<Themed><WidgetRenderer widget={w} /></Themed>);

    expect(screen.getByRole('heading', { name: 'India vs. Peers' })).toBeInTheDocument();
    expect(document.querySelector('strong')?.textContent).toBe('India');
    expect(screen.getByRole('table')).toBeInTheDocument();
    expect(screen.getByRole('columnheader', { name: 'Growth' })).toBeInTheDocument();
    expect(screen.getByRole('cell', { name: '+452%' })).toBeInTheDocument();
    expect(screen.queryByText(/##|\*\*India\*\*/)).not.toBeInTheDocument();
  });

  it('falls back to a warning for a tool ui_selection.py has no mapping for, without crashing', () => {
    const w = widget({ intent: 'card', source_tool_call: 'some_future_tool:{}', props: {} });
    render(<Themed><WidgetRenderer widget={w} /></Themed>);
    expect(screen.getByText(/recognized yet/)).toBeInTheDocument();
  });
});

// SPEC.md §5.34: scenario lines take the pathways' slots whether or not the history is present, matching the KPI accents.
describe('WidgetRenderer scenario projection slots', () => {
  const scen = (name: string) => ({ name, years: [2025, 2040], values: [38, 40] });
  const slots = (props: Record<string, unknown>) => {
    render(<Themed><WidgetRenderer widget={widget({ intent: 'chart', chart_kind: 'line', source_tool_call: 'get_scenario_projection:{}', props })} /></Themed>);
    return (JSON.parse(screen.getByTestId('chart').dataset.series!) as Array<{ name: string; slot?: number }>).map((s) => [s.name, s.slot]);
  };
  it('pins the history to slot 1 and BAU, Moderate and Aggressive to 2, 3 and 4', () => {
    expect(slots({ historical: { name: 'Historical (1990–2024)', years: [2024], values: [38] }, scenarios: [scen('BAU'), scen('Moderate'), scen('Aggressive')] }))
      .toEqual([['Historical (1990–2024)', 1], ['BAU', 2], ['Moderate', 3], ['Aggressive', 4]]);
  });
  it('keeps the pathways in their slots when there is no history, rather than BAU sliding into slot 1', () => {
    expect(slots({ historical: null, scenarios: [scen('BAU'), scen('Aggressive')] })).toEqual([['BAU', 2], ['Aggressive', 4]]);
  });
});

// Reported live: every chart in an answer showed its "Source: ..." line twice, once in the chart card's footer and again under the card.
describe('WidgetRenderer source line', () => {
  const SOURCE = 'Source: OWID, 1990–2024 · territorial CO₂ from fossil fuels and cement; land-use change excluded';
  const cases: Array<[string, Partial<WidgetSpec>]> = [
    ['a line chart', { intent: 'chart', chart_kind: 'line', source_tool_call: 'get_historical_emissions:{}', props: { series: [{ name: 'China', years: [1990, 2024], values: [2483.5, 12289] }] } }],
    ['a bar chart', { intent: 'chart', chart_kind: 'bar', source_tool_call: 'get_top_emitters:{}', props: { year: 2024, emitters: [{ country: 'China', iso_code: 'CHN', co2: 12289 }] } }],
    ['the table a chart falls back to past the series cap', { intent: 'chart', chart_kind: 'line', source_tool_call: 'get_historical_emissions:{}', props: { series: Array.from({ length: 11 }, (_, i) => ({ name: `C${i}`, years: [1990, 2024], values: [i, i + 1] })) } }],
    ['a table', { intent: 'grid', source_tool_call: 'get_model_comparison:{}', props: { columns: ['model', 'mae'], rows: [{ model: 'ETS', mae: 12.3 }] } }],
    ['a country KPI card', { intent: 'card', source_tool_call: 'get_country_profile:{}', props: { years: [2023, 2024], co2: [100, 110], co2_per_capita: [7, 7.5], yoy_values: [1.2] } }],
  ];
  it.each(cases)('shows it exactly once for %s', (_label, overrides) => {
    render(<Themed><WidgetRenderer widget={widget({ ...overrides, source_line: SOURCE })} /></Themed>);
    expect(screen.getAllByText(SOURCE)).toHaveLength(1);
  });
});

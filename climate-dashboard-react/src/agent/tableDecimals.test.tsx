import { render } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import type { WidgetSpec } from './types';
import { WidgetRenderer } from './WidgetRenderer';

// The grid draws no cells in jsdom, so this reads the columns the table is given.
const seen: Array<{ key: string; header?: string; decimals?: number }> = [];
vi.mock('@syena/ds', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@syena/ds')>()),
  DataTable: ({ columns }: { columns: Array<{ key: string; header?: string; decimals?: number }> }) => {
    seen.splice(0, seen.length, ...columns);
    return null;
  },
}));

const columnsFor = (source_tool_call: string, props: Record<string, unknown>) => {
  render(<WidgetRenderer widget={{ intent: 'grid', title: 't', source_tool_call, props } as unknown as WidgetSpec} />);
  return Object.fromEntries(seen.map((c) => [c.key, c.decimals]));
};

describe('percentages in the agent tables', () => {
  it('writes the movers table percentage with one decimal and leaves the Mt columns alone', () => {
    const d = columnsFor('get_emissions_change_summary:{}', { top_increases: [], top_decreases: [] });
    expect(d.pct_change).toBe(1);
    expect(d.co2_latest).toBeUndefined();
  });

  it('names the start year in the movers table: 1990 as before, any other year from the result', () => {
    const headers = (props: Record<string, unknown>) => {
      columnsFor('get_emissions_change_summary:{}', { top_increases: [], top_decreases: [], ...props });
      return seen.map((c) => `${c.key}=${c.header}`);
    };
    const before = ['country=Country', 'direction=Direction', 'co2_1990=1990 (Mt)', 'co2_latest=Latest (Mt)', 'absolute_change=Change (Mt)', 'pct_change=% Change'];
    expect(headers({})).toEqual(before);
    expect(headers({ baseline_year: 1990 })).toEqual(before);
    expect(headers({ baseline_year: 2024 })[2]).toBe('co2_start=2024 (Mt)');
  });

  it('does the same for the other percentage tables', () => {
    const many = Array.from({ length: 11 }, (_, i) => `C${i}`);
    expect(columnsFor('get_historical_emissions:{}', { series: many.map((name) => ({ name, years: [1990], values: [1] })) }).pct_change).toBe(1);
    expect(columnsFor('get_forecast_comparison:{}', { forecasts: many.map((country) => ({ country, hist_years: [2025], hist_co2: [1], forecast_years: [2040], forecast_mean: [2] })) }).pct_change).toBe(1);
    expect(columnsFor('get_forecast_summary:{}', { rows: [] }).pct_change_2020_2040).toBe(1);
    expect(columnsFor('get_gas_composition_by_decade:{}', { decades: [1990], series: [{ gas_label: 'CO₂', share: [75.12345] }] })['CO₂']).toBe(1);
  });
});

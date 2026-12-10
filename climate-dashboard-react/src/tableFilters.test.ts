// Every table the app draws had column filters before the move to the design system, whose DataTable only has them when asked (`filterable`). This reads the
// source, so it also covers the Ask page's tables, and fails when a table is added, removed or loses its filters. scripts/check-table-filters.mjs checks the
// same ten tables in a real browser: jsdom draws no grid headers.
import fs from 'node:fs';
import path from 'node:path';
import ts from 'typescript';
import { describe, expect, it } from 'vitest';

const src = path.resolve(__dirname);

/** Each table, by its file and its caption as written. */
const TABLES = [
  'agent/WidgetRenderer.tsx: {`Table of ${title}`}',
  'agent/climateWidgets.tsx: "Data sources"',
  'agent/climateWidgets.tsx: "Emissions by gas"',
  'pages/CountryProfilePage.tsx: {`Key statistics for ${country}`}',
  'pages/DataExplorerPage.tsx: "Summary statistics"',
  'pages/DataExplorerPage.tsx: {`${dataset.title}, ${data.data!.yearMin}–${data.data!.yearMax}`}',
  'pages/ForecastsPage.tsx: "ETS(A,Ad,N) fitted parameters by country"',
  'pages/ForecastsPage.tsx: "Five-model comparison: mean absolute error and root mean squared error"',
  'pages/ForecastsPage.tsx: "Forecast summary by country"',
  'pages/ScenarioComparisonPage.tsx: {`Cumulative emissions by country under each scenario, ${SCENARIO_START_YEAR}–${SCENARIO_END_YEAR}`}',
];

/** Each column offered as a checklist of its values (`valuesFilter`): the statement it is written in, then the column's key, or the condition that picks it. */
const VALUES_COLUMNS = [
  "agent/WidgetRenderer.tsx HistoricalEmissionsWidget: 'name'",
  "agent/WidgetRenderer.tsx CompareScenariosWidget: 'country'",
  "agent/WidgetRenderer.tsx ForecastComparisonWidget: 'country'",
  "agent/WidgetRenderer.tsx ModelComparisonWidget: c === 'country' || c === 'best_model'",
  "agent/WidgetRenderer.tsx EmissionsChangeSummaryWidget: 'country'",
  "agent/WidgetRenderer.tsx EmissionsChangeSummaryWidget: 'direction'",
  "agent/WidgetRenderer.tsx ForecastSummaryWidget: field === 'country'",
  "agent/WidgetRenderer.tsx ScenarioCumulativeWidget: 'country'",
  "agent/climateWidgets.tsx GhgCompositionWidget: 'gas'",
  "agent/climateWidgets.tsx CorrelationMetadataWidget: 'source'",
  "pages/DataExplorerPage.tsx SUMMARY_COLUMNS: 'unit'",
  "pages/DataExplorerPage.tsx DataExplorerContent: d?.is_key && c !== 'year'",
  "pages/ForecastsPage.tsx SUMMARY_COLUMNS: 'country'",
  "pages/ForecastsPage.tsx ETS_COLUMNS: 'country'",
  "pages/ForecastsPage.tsx ForecastsContent: c === 'country' || c === 'best_model'",
  "pages/ScenarioComparisonPage.tsx ScenarioComparisonContent: 'country'",
];

const sources = fs
  .readdirSync(src, { recursive: true, encoding: 'utf8' })
  .map((file) => file.split(path.sep).join('/'))
  .filter((file) => /\.tsx?$/.test(file) && !/\.test\.tsx?$/.test(file) && !file.startsWith('test/'))
  .map((file) => ts.createSourceFile(file, fs.readFileSync(path.join(src, file), 'utf8'), ts.ScriptTarget.Latest, true));

function nodes(root: ts.Node): ts.Node[] {
  const found: ts.Node[] = [root];
  root.forEachChild((child) => {
    found.push(...nodes(child));
  });
  return found;
}

const tables = sources.flatMap((file) =>
  nodes(file)
    .filter((n): n is ts.JsxSelfClosingElement | ts.JsxOpeningElement => ts.isJsxSelfClosingElement(n) || ts.isJsxOpeningElement(n))
    .filter((n) => n.tagName.getText() === 'DataTable')
    .map((n) => {
      const attributes = n.attributes.properties;
      const named = (name: string) => attributes.filter(ts.isJsxAttribute).find((a) => a.name.getText() === name);
      return {
        id: `${file.fileName}: ${named('caption')?.initializer?.getText()}`,
        // Written bare, so `filterable={false}` or a value worked out at run time does not pass, and no spread that could override it.
        filtered: named('filterable') !== undefined && named('filterable')?.initializer === undefined && !attributes.some(ts.isJsxSpreadAttribute),
      };
    }),
);

/** The name of the top-level function or constant a node is written in. */
function statementName(node: ts.Node): string {
  let n = node;
  while (!ts.isSourceFile(n.parent)) n = n.parent;
  if (ts.isFunctionDeclaration(n)) return n.name?.getText() ?? '';
  return ts.isVariableStatement(n) ? n.declarationList.declarations[0].name.getText() : '';
}

/** The column a `valuesFilter: true` belongs to: its literal `key`, or the condition under which it is added. */
function columnOf(property: ts.Node): string {
  const literal = property.parent as ts.ObjectLiteralExpression;
  const key = literal.properties.filter(ts.isPropertyAssignment).find((p) => p.name.getText() === 'key')?.initializer;
  if (key && ts.isStringLiteral(key)) return key.getText();
  for (let n: ts.Node = literal; !ts.isSourceFile(n); n = n.parent) if (ts.isConditionalExpression(n)) return n.condition.getText();
  return `unknown: ${literal.getText()}`;
}

describe('column filters on the tables', () => {
  it('finds the ten tables, no more and no fewer', () => {
    expect(tables.map((t) => t.id).sort()).toEqual([...TABLES].sort());
  });

  it('asks for filters on every one of them', () => {
    expect(tables.filter((t) => !t.filtered).map((t) => t.id)).toEqual([]);
  });

  it('opts no column out', () => {
    const optedOut = sources.flatMap((file) =>
      nodes(file)
        .filter((n) => ts.isPropertyAssignment(n) && n.name.getText() === 'filterable' && n.initializer.kind !== ts.SyntaxKind.TrueKeyword)
        .map((n) => `${file.fileName}: ${n.getText()}`),
    );
    expect(optedOut).toEqual([]);
  });

  it('offers a checklist of values on these columns, and no others', () => {
    const offered = sources.flatMap((file) =>
      nodes(file)
        .filter((n): n is ts.PropertyAssignment => ts.isPropertyAssignment(n) && n.name.getText() === 'valuesFilter')
        .map((n) => `${file.fileName} ${statementName(n)}: ${n.initializer.kind === ts.SyntaxKind.TrueKeyword ? columnOf(n) : n.getText()}`),
    );
    expect(offered.sort()).toEqual([...VALUES_COLUMNS].sort());
  });

  it('imports DataTable under its own name, so none is missed above', () => {
    const renamed = sources.flatMap((file) =>
      nodes(file)
        .filter((n) => ts.isImportSpecifier(n) && n.propertyName?.getText() === 'DataTable')
        .map((n) => `${file.fileName}: ${n.getText()}`),
    );
    expect(renamed).toEqual([]);
  });
});

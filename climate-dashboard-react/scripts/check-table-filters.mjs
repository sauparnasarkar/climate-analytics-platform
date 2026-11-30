// Opens every page with a table, and checks that each of the ten tables has a filter button on every column and that no header text runs under it. Every column's
// filter is opened: it must be the kind expected (a checklist of values on the columns named below, a number or text filter on the rest), open where it can be
// reached, and close on Escape with focus back on its button. Every checklist filters by a ticked value, searches and clears, and Escape closes it straight after Clear; each table's first number or text
// filter filters and clears. The Data Explorer's preview must hold as many rows as it states. The Ask page's tables are drawn from a canned answer (the request
// to the agent is answered here), so no model is called. Last, on the Data Explorer: a filter on a column the reader removes is cleared, and does not come back
// with the column.
// Usage: node scripts/check-table-filters.mjs <base url> [WxH ...]   (default 1440x900 and 390x844)
// CHECK_TIMEOUT_MS: how long to wait for a page or a table to arrive (30000 by default); raise it on a slow link.
import { createRequire } from 'node:module';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const { chromium } = createRequire(path.resolve(here, '../../../syena-design-system/package.json'))('playwright');
const [base = 'http://127.0.0.1:4273', ...sizes] = process.argv.slice(2);

const patience = Number(process.env.CHECK_TIMEOUT_MS) || 30000;
const widget = (intent, title, source_tool_call, props, extra) => ({ intent, title, source_tool_call, props, ...extra });
const ELEVEN = ['Algeria', 'Argentina', 'Australia', 'Brazil', 'Canada', 'China', 'Egypt', 'France', 'Germany', 'India', 'Japan'];
const mover = (country, change) => ({ country, co2_1990: 100, co2_latest: 100 + change, absolute_change: change, pct_change: change });
const ANSWER = {
  thread_id: 'check', response_text: 'Tables.', scope_notes: [], suggested_prompts: [], percent: 100,
  widgets: [
    widget('grid', 'Check rows', 'check_rows:{}', { rows: [{ country: 'China', co2: 100 }, { country: 'India', co2: 50 }] }),
    widget('grid', 'Gas mix', 'get_ghg_composition:{}', { years: [{ year: 2024, values: [{ gas: 'co2', name: 'CO₂', mtco2e: 100, share_pct: 80 }, { gas: 'ch4', name: 'Methane', mtco2e: 25, share_pct: 20 }] }], gases: [] }),
    widget('card', 'Sources', 'get_correlation_metadata:{}', {}, { summary: { sources: [{ id: 'owid', coverage: [1990, 2024], retrieved_at: '2026-11-01', license: 'CC BY 4.0' }, { id: 'primap', coverage: [1970, 2023], retrieved_at: '2026-11-01', license: 'CC BY 4.0' }] } }),
    widget('chart', 'Many histories', 'get_historical_emissions:{}', { series: ELEVEN.map((name, i) => ({ name, years: [2000, 2024], values: [10 + i, 20 + i] })) }),
    widget('chart', 'Many scenarios', 'compare_scenarios_across_countries:{}', { scenarios: { BAU: ELEVEN.map((name, i) => ({ name, years: [2040], values: [10 + i] })) } }),
    widget('chart', 'Many forecasts', 'get_forecast_comparison:{}', { forecasts: ELEVEN.map((country, i) => ({ country, hist_years: [2024], hist_co2: [10 + i], forecast_years: [2040], forecast_mean: [20 + i] })) }),
    widget('grid', 'Models', 'get_model_comparison:{}', { columns: ['country', 'ets_mae', 'best_model'], rows: [{ country: 'China', ets_mae: 1.5, best_model: 'ETS' }, { country: 'India', ets_mae: 2.5, best_model: 'LR' }, { country: 'Japan', ets_mae: 3.5, best_model: 'ETS' }] }),
    widget('grid', 'Movers', 'get_emissions_change_summary:{}', { top_increases: [mover('China', 80), mover('India', 40)], top_decreases: [mover('Germany', -30)] }),
    widget('grid', 'Outlook', 'get_forecast_summary:{}', { rows: ['China', 'India'].map((country, i) => ({ country, actual_2020: 10 + i, forecast_2030: 20 + i, forecast_2035: 30 + i, forecast_2040: 40 + i, pct_change_2020_2040: 5 + i })) }),
    widget('grid', 'Impact', 'get_scenario_cumulative_impact:{}', { scenarios: ['BAU'], rows: ['China', 'India'].map((country, i) => ({ country, current_level: 10 + i, values: { BAU: 100 + i } })) }),
  ],
};

/** Each page's tables, by the start of the caption each is shown under, with the columns filtered from a checklist. `open` names accordion items to open first. */
const t = (caption, values = []) => ({ caption, values });
const PAGES = [
  { route: '/country-profile', tables: [t('Key statistics for ')] },
  { route: '/scenarios', tables: [t('Cumulative emissions by country', ['Country'])] },
  { route: '/forecasts', tables: [t('Forecast summary by country', ['Country']), t('Five-model comparison', ['Country', 'Best Model']), t('ETS(A,Ad,N) fitted parameters', ['Country'])], open: [/Five-Model Comparison/, /ETS.*Parameters/i] },
  { route: '/data-explorer', tables: [t(/, \d{4}–\d{4}$/, ['Country']), t('Summary statistics', ['Unit'])] },
  { route: '/data-explorer?dataset=primap_country', tables: [t(/, \d{4}–\d{4}$/, ['Country', 'ISO code'])] },
  { route: '/data-explorer?dataset=co2_monthly', tables: [t(/, \d{4}–\d{4}$/, ['Month'])] },
  {
    route: '/ask', ask: true,
    tables: [
      t('Table of Check rows'), t('Emissions by gas', ['Gas']), t('Data sources', ['Source']), t('Table of Many histories', ['Country']), t('Table of Many scenarios', ['Country']),
      t('Table of Many forecasts', ['Country']), t('Table of Models', ['Country', 'Best Model']), t('Table of Movers', ['Country', 'Direction']), t('Table of Outlook', ['Country']), t('Table of Impact', ['Country']),
    ],
  },
];

const browser = await chromium.launch({ args: ['--disable-features=OverlayScrollbar'], ignoreDefaultArgs: ['--hide-scrollbars'] });
let failures = 0;
let checked = 0;
let removals = 0;
const fail = (where, what) => { failures += 1; console.log(`FAIL ${where}: ${what}`); };

for (const size of (sizes.length ? sizes : ['1440x900', '390x844'])) {
  const [w, h] = size.split('x').map(Number);
  for (const { route, tables, open = [], ask } of PAGES) {
    const context = await browser.newContext({ viewport: { width: w, height: h }, serviceWorkers: 'block' });
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    if (ask) await page.route('**/agent/query', (r) => r.fulfill({ status: 200, contentType: 'text/event-stream', body: `event: result\ndata: ${JSON.stringify(ANSWER)}\n\n` }));
    try { await page.goto(base + route, { waitUntil: 'networkidle', timeout: patience }); } catch (e) { fail(`${size} ${route}`, `the page did not load: ${e.message.split('\n')[0]}`); await context.close(); continue; }
    if (ask) {
      const input = page.getByRole('textbox', { name: 'Ask about climate emissions' });
      await input.fill('check');
      await input.press('Enter');
    }
    for (const name of open) {
      const button = page.getByRole('button', { name }).and(page.locator('[aria-expanded="false"]'));
      await button.first().waitFor({ timeout: patience }).catch(() => {}); // the section is drawn when its data arrives
      if ((await button.count()) === 1) await button.click();
      else fail(`${size} ${route}`, `no one closed section named ${name}`);
    }
    await page.waitForTimeout(2500);

    for (const { caption, values } of tables) {
      const where = `${size} ${route} "${caption}"`;
      const captionEl = page.locator('p[id]').filter({ hasText: typeof caption === 'string' ? new RegExp(`^${caption.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}`) : caption });
      await captionEl.first().waitFor({ timeout: patience }).catch(() => {}); // a table is drawn when its data arrives
      if ((await captionEl.count()) !== 1) { fail(where, `${await captionEl.count()} captions found`); continue; }
      const id = await captionEl.getAttribute('id');
      // The table's own element: the caption's row and the grid share it.
      const table = page.locator(`xpath=//p[@id="${id}"]/ancestor::div[.//div[contains(@class,"ag-root-wrapper")]][1]`);
      await table.scrollIntoViewIfNeeded();
      await table.locator('.ag-header-cell').first().waitFor({ timeout: patience });
      checked += 1;

      // Every column, scrolling sideways, since the grid only draws the columns in view.
      const columns = new Map();
      const scroller = table.locator('.ag-grid-viewport');
      for (let step = 0; step < 40; step += 1) {
        for (const c of await table.locator('.ag-header-cell').evaluateAll((cells) => cells.map((cell) => {
          const button = cell.querySelector('button[aria-haspopup="dialog"]');
          // The header's words: every text outside a button, the name first.
          const walker = document.createTreeWalker(cell, NodeFilter.SHOW_TEXT);
          const words = [];
          while (walker.nextNode()) if (walker.currentNode.textContent.trim() && !walker.currentNode.parentElement.closest('button')) words.push(walker.currentNode);
          // Words reaching under the button, or past their cell; a button smaller than the 24 px target.
          const faults = [];
          const box = cell.getBoundingClientRect();
          const b = button?.getBoundingClientRect();
          for (const node of words) {
            const range = document.createRange();
            range.selectNodeContents(node);
            for (const r of range.getClientRects()) {
              if (b && Math.min(r.right, b.right) - Math.max(r.left, b.left) > 1 && Math.min(r.bottom, b.bottom) - Math.max(r.top, b.top) > 1) faults.push(`"${node.textContent}" runs under the button`);
              if (r.right > box.right + 1 || r.bottom > box.bottom + 1) faults.push(`"${node.textContent}" runs out of its cell`);
            }
          }
          if (b && (b.width < 23.5 || b.height < 23.5)) faults.push(`the button is ${Math.round(b.width)}×${Math.round(b.height)}`);
          return { id: cell.getAttribute('col-id'), name: words[0]?.textContent ?? '', label: button?.getAttribute('aria-label') ?? null, faults };
        }))) if (!columns.has(c.id) || c.faults.length) columns.set(c.id, c);
        const atEnd = await scroller.evaluate((el) => { const before = el.scrollLeft; el.scrollLeft += Math.max(80, el.clientWidth / 2); return el.scrollLeft === before; });
        await page.waitForTimeout(100);
        if (atEnd) break;
      }
      await scroller.evaluate((el) => { el.scrollLeft = 0; });
      await page.waitForTimeout(200);
      const total = await table.locator('[aria-colcount]').first().getAttribute('aria-colcount');
      if (columns.size !== Number(total)) fail(where, `saw ${columns.size} of ${total} columns`);
      const bare = [...columns.values()].filter((c) => c.label !== `Filter ${c.name}`);
      if (bare.length) fail(where, `no filter button on: ${bare.map((c) => c.name || c.id).join(', ')}`);
      for (const c of columns.values()) if (c.faults.length) fail(where, `${c.name}: ${[...new Set(c.faults)].join('; ')}`);
      const absent = values.filter((v) => ![...columns.values()].some((c) => c.name === v));
      if (absent.length) fail(where, `no column named: ${absent.join(', ')}`);

      // Every column's filter.
      const rows = () => table.locator('[aria-rowcount]').first().getAttribute('aria-rowcount').then((n) => Number(n) - 1);
      const before = await rows();
      // The preview holds the whole selection, not a page of it: as many rows as the count above it states.
      if (typeof caption !== 'string') {
        const stated = await page.locator('#dataset-preview p').filter({ hasText: /^[\d,]+ rows$/ }).allInnerTexts();
        if (stated.length !== 1 || Number(stated[0].replace(/\D/g, '')) !== before) fail(where, `the table holds ${before} rows and the page states ${stated.join(', ') || 'no count'}`);
      }
      let conditionsTried = false;
      let lists = 0;
      for (const column of columns.values()) {
        if (column.label === null) continue; // already reported above
        const at = `${where} column "${column.name}"`;
        const button = table.locator(`.ag-header-cell[col-id=${JSON.stringify(column.id)}] button[aria-haspopup="dialog"]`);
        for (let step = 0; step < 60 && (await button.count()) === 0; step += 1) {
          await scroller.evaluate((el, first) => { el.scrollLeft = first ? 0 : el.scrollLeft + 80; }, step === 0);
          await page.waitForTimeout(60);
        }
        // Brought to the middle of the window, clear of the page's sticky bars, then sideways until neither the pinned column nor the table's edge covers it.
        await button.evaluate((el) => el.scrollIntoView({ block: 'center', inline: 'nearest' }));
        for (let step = 0; step < 20; step += 1) {
          const shift = await button.evaluate((el) => {
            const r = el.getBoundingClientRect();
            if (el.contains(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2))) return 0;
            const grid = el.closest('.ag-root-wrapper');
            const pinned = grid.querySelector('.ag-grid-pinned-left-cells')?.getBoundingClientRect().right ?? grid.getBoundingClientRect().left;
            return r.left < pinned + 8 ? r.left - pinned - 16 : r.right - grid.getBoundingClientRect().right + 16;
          });
          if (shift === 0) break;
          await scroller.evaluate((el, by) => { el.scrollLeft += by; }, shift);
          await page.waitForTimeout(100);
        }
        try { await button.click({ timeout: 5000 }); } catch { fail(at, 'the filter button cannot be clicked'); continue; }
        const popup = table.locator('.ag-popup');
        const group = popup.getByRole('group', { name: `${column.name} values`, exact: true });
        const input = popup.locator('.ag-filter input[type="text"]:visible, .ag-filter input[type="number"]:visible').first();
        try { await group.or(input).first().waitFor({ timeout: 3000 }); } catch { fail(at, 'the filter did not open'); await page.keyboard.press('Escape'); continue; }
        const isList = (await group.count()) === 1;
        const expected = values.includes(column.name);
        if (isList !== expected) fail(at, expected ? 'no checklist of values' : 'a checklist where a number or text filter was expected');
        const field = isList ? popup.getByRole('searchbox', { name: `Search ${column.name} values`, exact: true }) : input;
        if ((await field.count()) !== 1) { fail(at, 'no search box in the checklist'); await page.keyboard.press('Escape'); continue; }
        const reach = await field.evaluate((el) => {
          const shell = el.closest('.ag-popup-child, .ag-menu') ?? el;
          const r = shell.getBoundingClientRect();
          const i = el.getBoundingClientRect();
          return { inView: r.left >= -1 && r.top >= -1 && r.right <= innerWidth + 1 && r.bottom <= innerHeight + 1, hit: document.elementFromPoint(i.left + i.width / 2, i.top + i.height / 2) === el, box: [r.left, r.top, r.right, r.bottom].map(Math.round) };
        });
        if (!reach.inView || !reach.hit) fail(at, `the filter is ${reach.inView ? 'covered' : 'outside the window'} (box ${reach.box})`);

        if (isList) {
          lists += 1;
          const choices = group.locator('label');
          const offered = await choices.count();
          if (offered === 0) fail(at, 'the checklist is empty');
          else {
            const first = (await choices.first().innerText()).trim();
            const [, word, count] = first.match(/^(.*) \((\d+)\)$/s) ?? [];
            await choices.first().click();
            await page.waitForTimeout(500);
            if ((await rows()) !== Number(count)) fail(at, `ticking "${first}" left ${await rows()} rows`);
            if (!(await button.getAttribute('aria-label'))?.endsWith(', filtered')) fail(at, 'the button does not say the column is filtered');
            await field.fill('zzzznomatch');
            if ((await choices.count()) !== 0) fail(at, 'a search for no value still lists values');
            await field.fill(word ?? first);
            if ((await choices.count()) < 1) fail(at, `a search for "${word}" lists nothing`);
            await popup.getByRole('button', { name: 'Clear', exact: true }).click();
            await page.waitForTimeout(500);
            if ((await rows()) !== before) fail(at, `Clear left ${await rows()} of ${before} rows`);
            if ((await choices.count()) !== offered) fail(at, `${await choices.count()} of ${offered} values listed after Clear`);
            if ((await button.getAttribute('aria-label')) !== `Filter ${column.name}`) fail(at, 'the button still says the column is filtered');
            // Escape is pressed from wherever Clear left the focus, which must still be in the filter: Clear disables itself, and focus once fell to the page with it,
            // so that Escape no longer closed anything.
            if (!(await popup.evaluate((el) => el.contains(document.activeElement)))) fail(at, 'after Clear the focus left the filter');
          }
        } else if (!conditionsTried) {
          conditionsTried = true;
          await input.fill((await input.getAttribute('type')) === 'number' ? '-987654321' : 'zzzznomatch');
          await page.waitForTimeout(900);
          if (!((await rows()) < before)) fail(at, `the rows did not change (${before} to ${await rows()})`);
          if (!(await button.getAttribute('aria-label'))?.endsWith(', filtered')) fail(at, 'the button does not say the column is filtered');
          await input.fill('');
          await page.waitForTimeout(900);
          if ((await rows()) !== before) fail(at, `the rows did not come back (${before} to ${await rows()})`);
        }
        await page.keyboard.press('Escape');
        await page.waitForTimeout(300);
        if (await popup.locator('.ag-filter').count()) fail(at, 'Escape did not close the filter');
        if (!(await button.evaluate((el) => document.activeElement === el))) fail(at, 'focus did not return to the button');
      }
      await scroller.evaluate((el) => { el.scrollLeft = 0; });
      const height = await table.locator('.ag-header').first().evaluate((el) => Math.round(el.getBoundingClientRect().height));
      console.log(`seen ${where}: ${columns.size} columns (${lists} checklists), ${before} rows, header ${height} px`);
    }
    if (errors.length) fail(`${size} ${route}`, `page errors: ${errors.join('; ')}`);
    await context.close();
  }
}
// A filter on a column the reader removes: its rows come back, nothing says a filter is on, and the column returns without it (SPEC.md §5.38). At a desktop width,
// where the column picker is on the page.
{
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, serviceWorkers: 'block' });
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto(`${base}/data-explorer`, { waitUntil: 'networkidle', timeout: patience }).catch((e) => fail('removed column', `the page did not load: ${e.message.split('\n')[0]}`));
  const preview = page.locator('#dataset-preview');
  const grid = preview.locator('.ag-root-wrapper');
  await grid.locator('.ag-header-cell').first().waitFor({ timeout: patience }).catch(() => {});
  const rows = () => grid.locator('[aria-rowcount]').first().getAttribute('aria-rowcount').then((n) => Number(n) - 1);
  const notice = preview.getByText(/^Column filters:/);
  const header = (name) => grid.getByRole('button', { name: new RegExp(`^Filter ${name}(, filtered)?$`) });
  const toggle = async (name) => {
    await page.getByRole('combobox', { name: /Columns/ }).click();
    await page.getByRole('option', { name, exact: true }).click();
    await page.keyboard.press('Escape');
  };
  const filters = [
    { column: 'Country', apply: () => preview.getByRole('group', { name: 'Country values' }).locator('label').first().click() },
    { column: 'CO2', apply: () => preview.locator('.ag-popup .ag-filter input[type="number"]:visible').first().fill('-987654321') },
  ];
  for (const { column, apply } of filters) {
    const where = `removed column "${column}"`;
    try {
      const before = await rows();
      await header(column).evaluate((el) => el.scrollIntoView({ block: 'center' }));
      await header(column).click();
      await apply();
      await page.keyboard.press('Escape');
      await notice.waitFor({ timeout: 5000 });
      if (!((await rows()) < before)) fail(where, 'the filter did not narrow the rows');
      await toggle(column);
      await header(column).waitFor({ state: 'detached', timeout: patience });
      await page.waitForTimeout(1500);
      if ((await rows()) !== before) fail(where, `removed, ${await rows()} of ${before} rows show`);
      if (await notice.count()) fail(where, `removed, the page still says "${await notice.innerText()}"`);
      await toggle(column);
      await header(column).waitFor({ timeout: patience });
      await page.waitForTimeout(1500);
      const label = await header(column).getAttribute('aria-label');
      if ((await rows()) !== before || label !== `Filter ${column}` || (await notice.count())) fail(where, `added again, the filter came back (${await rows()} of ${before} rows, button "${label}")`);
      else console.log(`seen ${where}: filter cleared, ${before} rows`);
      removals += 1;
    } catch (e) {
      fail(where, e.message.split('\n')[0]);
    }
  }
  if (errors.length) fail('removed column', `page errors: ${errors.join('; ')}`);
  await context.close();
}
await browser.close();
const done = `${checked} table checks and ${removals} removed-column checks`;
console.log(failures === 0 ? `PASS: filters on all ${done}` : `FAIL: ${failures} failure(s) in ${done}`);
process.exit(failures === 0 ? 0 : 1);

// Opens every page with a table, and checks that each of the ten tables has a filter button on every column, that the button's filter opens where it can be
// reached, that it filters the rows, that Escape closes it and puts focus back, and that no header text runs under its button. The Ask page's three tables are
// drawn from a canned answer (the request to the agent is answered here), so no model is called.
// Usage: node scripts/check-table-filters.mjs <base url> [WxH ...]   (default 1440x900 and 390x844)
import { createRequire } from 'node:module';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const { chromium } = createRequire(path.resolve(here, '../../../syena-design-system/package.json'))('playwright');
const [base = 'http://127.0.0.1:4273', ...sizes] = process.argv.slice(2);

const widget = (intent, title, source_tool_call, extra) => ({ intent, title, source_tool_call, props: {}, ...extra });
const ANSWER = {
  thread_id: 'check', response_text: 'Three tables.', scope_notes: [], suggested_prompts: [], percent: 100,
  widgets: [
    widget('grid', 'Check rows', 'check_rows:{}', { props: { rows: [{ country: 'China', co2: 100 }, { country: 'India', co2: 50 }] } }),
    widget('grid', 'Gas mix', 'get_ghg_composition:{}', { props: { years: [{ year: 2024, values: [{ gas: 'co2', name: 'CO₂', mtco2e: 100, share_pct: 80 }, { gas: 'ch4', name: 'Methane', mtco2e: 25, share_pct: 20 }] }], gases: [] } }),
    widget('card', 'Sources', 'get_correlation_metadata:{}', { summary: { sources: [{ id: 'owid', coverage: [1990, 2024], retrieved_at: '2026-11-01', license: 'CC BY 4.0' }, { id: 'primap', coverage: [1970, 2023], retrieved_at: '2026-11-01', license: 'CC BY 4.0' }] } }),
  ],
};

/** Each page's tables, by the start of the caption each is shown under. `open` names accordion items to open first. */
const PAGES = [
  { route: '/country-profile', tables: ['Key statistics for '] },
  { route: '/scenarios', tables: ['Cumulative emissions by country'] },
  { route: '/forecasts', tables: ['Forecast summary by country', 'Five-model comparison', 'ETS(A,Ad,N) fitted parameters'], open: [/Five-Model Comparison/, /ETS.*Parameters/i] },
  { route: '/data-explorer', tables: [/, \d{4}–\d{4}$/, 'Summary statistics'] },
  { route: '/ask', tables: ['Table of Check rows', 'Emissions by gas', 'Data sources'], ask: true },
];

const browser = await chromium.launch({ args: ['--disable-features=OverlayScrollbar'], ignoreDefaultArgs: ['--hide-scrollbars'] });
let failures = 0;
let checked = 0;
const fail = (where, what) => { failures += 1; console.log(`FAIL ${where}: ${what}`); };

for (const size of (sizes.length ? sizes : ['1440x900', '390x844'])) {
  const [w, h] = size.split('x').map(Number);
  for (const { route, tables, open = [], ask } of PAGES) {
    const context = await browser.newContext({ viewport: { width: w, height: h }, serviceWorkers: 'block' });
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    if (ask) await page.route('**/agent/query', (r) => r.fulfill({ status: 200, contentType: 'text/event-stream', body: `event: result\ndata: ${JSON.stringify(ANSWER)}\n\n` }));
    await page.goto(base + route, { waitUntil: 'networkidle' });
    if (ask) {
      const input = page.getByRole('textbox', { name: 'Ask about climate emissions' });
      await input.fill('check');
      await input.press('Enter');
    }
    for (const name of open) {
      const button = page.getByRole('button', { name }).and(page.locator('[aria-expanded="false"]'));
      if ((await button.count()) === 1) await button.click();
      else fail(`${size} ${route}`, `no one closed section named ${name}`);
    }
    await page.waitForTimeout(2500);

    for (const caption of tables) {
      const where = `${size} ${route} "${caption}"`;
      const captionEl = page.locator('p[id]').filter({ hasText: typeof caption === 'string' ? new RegExp(`^${caption.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}`) : caption });
      if ((await captionEl.count()) !== 1) { fail(where, `${await captionEl.count()} captions found`); continue; }
      const id = await captionEl.getAttribute('id');
      // The table's own element: the caption's row and the grid share it.
      const table = page.locator(`xpath=//p[@id="${id}"]/ancestor::div[.//div[contains(@class,"ag-root-wrapper")]][1]`);
      await table.scrollIntoViewIfNeeded();
      await table.locator('.ag-header-cell').first().waitFor({ timeout: 10000 });
      checked += 1;

      // Every column, scrolling sideways, since the grid only draws the columns in view.
      const columns = new Map();
      const scroller = table.locator('.ag-grid-viewport');
      for (let step = 0; step < 40; step += 1) {
        for (const c of await table.locator('.ag-header-cell').evaluateAll((cells) => cells.map((cell) => {
          const button = cell.querySelector('button[aria-haspopup="dialog"]');
          const words = cell.querySelector('button')?.previousElementSibling;
          const text = [...cell.querySelectorAll('span')].find((s) => s.children.length > 0 && !s.closest('button'));
          // Header text past its own box, or reaching under the button.
          let overlap = 0;
          if (button && text) {
            const range = document.createRange();
            for (const leaf of text.querySelectorAll('span')) {
              range.selectNodeContents(leaf);
              for (const r of range.getClientRects()) overlap = Math.max(overlap, r.right - button.getBoundingClientRect().left);
            }
          }
          return { id: cell.getAttribute('col-id'), name: text?.firstElementChild?.textContent ?? '', label: button?.getAttribute('aria-label') ?? null, overlap: Math.round(overlap), words: Boolean(words) };
        }))) columns.set(c.id, c);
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
      const crowded = [...columns.values()].filter((c) => c.overlap > 1);
      if (crowded.length) fail(where, `header text runs under the button: ${crowded.map((c) => `${c.name} by ${c.overlap}px`).join(', ')}`);

      // The first column's filter, for a value no row has.
      const rows = () => table.locator('[aria-rowcount]').first().getAttribute('aria-rowcount').then(Number);
      const before = await rows();
      const button = table.locator('.ag-header-cell button[aria-haspopup="dialog"]').first();
      if ((await button.count()) === 0) continue; // already reported above
      await button.click();
      const input = table.locator('.ag-popup .ag-filter input[type="text"]:visible, .ag-popup .ag-filter input[type="number"]:visible').first();
      try { await input.waitFor({ timeout: 3000 }); } catch { fail(where, 'the filter did not open'); continue; }
      const reach = await input.evaluate((el) => {
        const popup = el.closest('.ag-popup-child, .ag-menu') ?? el;
        const r = popup.getBoundingClientRect();
        const i = el.getBoundingClientRect();
        return { inView: r.left >= -1 && r.top >= -1 && r.right <= innerWidth + 1 && r.bottom <= innerHeight + 1, hit: document.elementFromPoint(i.left + i.width / 2, i.top + i.height / 2) === el, box: [r.left, r.top, r.right, r.bottom].map(Math.round) };
      });
      if (!reach.inView || !reach.hit) fail(where, `the filter is ${reach.inView ? 'covered' : 'outside the window'} (box ${reach.box})`);
      await input.fill((await input.getAttribute('type')) === 'number' ? '-987654321' : 'zzzznomatch');
      await page.waitForTimeout(900);
      const filtered = await rows();
      const label = await button.getAttribute('aria-label');
      if (!(filtered < before)) fail(where, `the rows did not change (${before} to ${filtered})`);
      if (!label?.endsWith(', filtered')) fail(where, `the button does not say the column is filtered ("${label}")`);
      await input.fill('');
      await page.waitForTimeout(900);
      if ((await rows()) !== before) fail(where, `the rows did not come back (${before} to ${await rows()})`);
      await input.press('Escape');
      await page.waitForTimeout(300);
      if (await table.locator('.ag-popup .ag-filter').count()) fail(where, 'Escape did not close the filter');
      if (!(await button.evaluate((el) => document.activeElement === el))) fail(where, 'focus did not return to the button');
      console.log(`seen ${where}: ${columns.size} columns, ${before - 1} rows`);
    }
    if (errors.length) fail(`${size} ${route}`, `page errors: ${errors.join('; ')}`);
    await context.close();
  }
}
await browser.close();
console.log(failures === 0 ? `PASS: filters on all ${checked} table checks` : `FAIL: ${failures} failure(s) in ${checked} table checks`);
process.exit(failures === 0 ? 0 : 1);

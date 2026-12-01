// The Ask page with an answer that offers follow-up questions: the page is no wider than the window, and every question's chip can be reached. On a narrow window the
// chips are one row that scrolls sideways; on a wider one they wrap. Each chip is reached with Tab, is then mostly in view (a browser scrolls a chip that is already
// partly shown no further), and fills the input when pressed. The answer is canned (the request to the agent is answered here), so no model is called.
// Usage: node scripts/check-ask-layout.mjs <base url> [WxH ...]   (default 320x568, 390x844, 768x1024, 844x390 and 1440x900)
// CHECK_TIMEOUT_MS: how long to wait for the page and the answer (30000 by default); raise it on a slow link.
import { createRequire } from 'node:module';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const { chromium } = createRequire(path.resolve(here, '../../../syena-design-system/package.json'))('playwright');
const [base = 'http://127.0.0.1:4273', ...sizes] = process.argv.slice(2);
const patience = Number(process.env.CHECK_TIMEOUT_MS) || 30000;
/** The width up to which the chips stay on one row (FollowUpChips.tsx). */
const ONE_ROW_UP_TO = 768;
// Longer than a narrow window, as the agent's own suggestions often are.
const PROMPTS = ['What share of historical emissions comes from China?', 'Show the relationship between cumulative emissions and warming.', 'What are the top 10 forecasted emitters in 2040?'];
const ANSWER = { thread_id: 'check', response_text: 'An answer. '.repeat(120), scope_notes: [], widgets: [], suggested_prompts: [], follow_up_prompts: PROMPTS, percent: 100 };

const browser = await chromium.launch();
let failures = 0;
let checked = 0;
const sizesToRun = sizes.length ? sizes : ['320x568', '390x844', '768x1024', '844x390', '1440x900'];
for (const size of sizesToRun) {
  const [w, h] = size.split('x').map(Number);
  const faults = [];
  const context = await browser.newContext({ viewport: { width: w, height: h }, serviceWorkers: 'block' });
  const page = await context.newPage();
  page.on('pageerror', (e) => faults.push(`page error: ${e.message}`));
  await page.route('**/agent/query', (r) => r.fulfill({ status: 200, contentType: 'text/event-stream', body: `event: result\ndata: ${JSON.stringify(ANSWER)}\n\n` }));
  try {
    await page.goto(`${base}/ask`, { waitUntil: 'networkidle', timeout: patience });
    const input = page.getByRole('textbox', { name: 'Ask about climate emissions' });
    await input.fill('check');
    await input.press('Enter');
    const group = page.getByRole('group', { name: 'Suggested follow-up questions' });
    await group.waitFor({ timeout: patience });
    await page.waitForTimeout(800);

    const width = await page.evaluate(() => document.documentElement.scrollWidth);
    if (width > w) faults.push(`the page is ${width} px wide in a ${w} px window`);

    // Where the chips are: inside the window, the row's two ends reachable by scrolling it.
    const row = await group.locator('ul').evaluate((list) => {
      const chips = [...list.querySelectorAll('button')];
      list.scrollLeft = 0;
      const start = chips[0].getBoundingClientRect().left - list.getBoundingClientRect().left;
      list.scrollLeft = list.scrollWidth;
      const end = list.getBoundingClientRect().right - chips.at(-1).getBoundingClientRect().right;
      list.scrollLeft = 0;
      const box = list.getBoundingClientRect();
      return { left: box.left, right: box.right, start, end, scrolls: list.scrollWidth > list.clientWidth + 1, lines: new Set(chips.map((c) => Math.round(c.getBoundingClientRect().top))).size, past: chips.filter((c) => c.getBoundingClientRect().right > box.right + 1).length };
    });
    if (row.left < -0.5 || row.right > w + 0.5) faults.push(`the row of chips runs from ${Math.round(row.left)} to ${Math.round(row.right)} px`);
    if (row.start < -0.5 || row.end < -0.5) faults.push('an end of the row cannot be scrolled into view');
    if (w <= ONE_ROW_UP_TO && row.lines !== 1) faults.push(`the chips take ${row.lines} lines on a narrow window`);
    if (w > ONE_ROW_UP_TO && (row.scrolls || row.past)) faults.push('the chips do not wrap on a wide window');

    // By keyboard: Tab goes through the chips in order, and the one with focus is in view.
    const chips = group.getByRole('button');
    if ((await chips.count()) !== PROMPTS.length) faults.push(`${await chips.count()} chips for ${PROMPTS.length} questions`);
    await chips.first().focus();
    for (const [i, prompt] of PROMPTS.entries()) {
      if (i > 0) await page.keyboard.press('Tab');
      await page.waitForTimeout(250);
      const seen = await chips.nth(i).evaluate((chip) => {
        const c = chip.getBoundingClientRect();
        const list = chip.closest('ul').getBoundingClientRect();
        const shown = Math.min(c.right, list.right, innerWidth) - Math.max(c.left, list.left, 0);
        return { focused: document.activeElement === chip, shown, of: Math.min(c.width, list.width) };
      });
      if (!seen.focused) faults.push(`Tab did not reach "${prompt}"`);
      else if (seen.shown < seen.of * 0.75) faults.push(`"${prompt}" has focus with ${Math.round(seen.shown)} of ${Math.round(seen.of)} px in view`);
    }
    // By pointer: each chip fills the input.
    for (const [i, prompt] of PROMPTS.entries()) {
      await input.fill('');
      await chips.nth(i).click({ timeout: 5000 });
      if ((await input.inputValue()) !== prompt) faults.push(`pressing "${prompt}" did not fill the input`);
    }
    checked += 1;
  } catch (e) {
    faults.push(e.message.split('\n')[0]);
  }
  if (faults.length) failures += 1;
  console.log(`${faults.length ? 'FAIL' : 'ok  '} ${size}${faults.length ? `: ${faults.join('; ')}` : ''}`);
  await context.close();
}
await browser.close();
console.log(failures === 0 ? `PASS: the Ask page at ${checked} window sizes` : `FAIL: ${failures} of ${sizesToRun.length} window sizes`);
process.exit(failures === 0 ? 0 : 1);

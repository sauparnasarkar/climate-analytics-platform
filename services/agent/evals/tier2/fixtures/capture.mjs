// Captures the F1 and F2 fixtures: real chart cards from the deployed dashboard. Uses the Playwright install in evals/ui.
//   node evals/tier2/fixtures/capture.mjs [baseUrl]
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
const require = createRequire(new URL('../../ui/', import.meta.url));
const { chromium } = require('playwright');
const base = (process.argv[2] || 'https://degreesofcarbon.syena.io').replace(/\/$/, '');
const shots = {
  'f1-us-emissions.png': ['/country-profile?country=United+States', 'CO₂ Emissions — United States'],
  'f2-canada-uk.png': ['/historical?countries=Canada&countries=United+Kingdom', 'CO₂ Emissions by Country'],
};
const browser = await chromium.launch();
for (const [file, [route, title]] of Object.entries(shots)) {
  const page = await browser.newPage({ viewport: { width: 1280, height: 1000 }, deviceScaleFactor: 2 });
  await page.goto(base + route, { waitUntil: 'networkidle' });
  // the innermost element holding both the card's title and its chart
  const card = page.locator('div,section,article').filter({ has: page.getByText(title, { exact: true }) }).filter({ has: page.locator('.js-plotly-plot') }).last();
  await card.scrollIntoViewIfNeeded();
  await page.waitForTimeout(800);
  await card.screenshot({ path: fileURLToPath(new URL(file, import.meta.url)) });
  console.log(file, await card.boundingBox());
}
await browser.close();

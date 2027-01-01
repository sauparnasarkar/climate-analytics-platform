# STATUS

Follow-ups recorded so they are not lost. Not a changelog: `SPEC.md` has the history.

## Degrees of Carbon: live since 2026-10-29

- **Origins:** production `degreesofcarbon.syena.io`, preview `degreesofcarbon-preview.syena.io`. The old hosts `climate-analytics.syena.io` and `climate-analytics-preview.syena.io` stay on the tunnel indefinitely and only retire visitors.
- **Old-origin switch:** `RETIRE_OLD_ORIGIN=1` is set in the production `vitepreview` plist (and the preview instance's environment). On a retired host `/sw.js` is a kill-switch worker (200, `no-store`, never a redirect: claims the tab, clears caches, unregisters, moves it to the same path on the new origin) and every other front-end path is a 301 to the same path and query. The Cloudflare redirect rule (host is the old host, path is not `/sw.js`, dynamic target, query kept) covers the paths the tunnel sends straight to a back end (`/api`, `/mcp`, `/agent`) as well. Plist backup: on the MacBook, `~/work/syena-ds-workspace/archive/com.ghgemissions.vitepreview.plist.pre-retire-20261029`.
- **Rollback:** disable the Cloudflare redirect rule, remove `RETIRE_OLD_ORIGIN` from the plist (`launchctl bootout` + `bootstrap`; kickstart keeps the old environment) and the old host serves the app again. Browsers that already moved stay on the new origin, which keeps working. Previous front end: `~/ClaudeWorkspace/rollback/dist-before-6ce64a3-was-fa15087`.
- **Not carried over:** the theme preference (per-origin `localStorage`) and any installed home-screen app of the old origin (reinstall from the new one).
- **Left unchanged on purpose:** repo and folder names, the MCP server name (`ghg-emissions-analysis-mcp...`), launchd labels (`com.ghgemissions.*`), service names, the pipeline's HTTP `User-Agent` (`pipeline/common.py`, a pipeline file), the generic phrase "climate analytics platform" in README and CLAUDE.md, and test fixtures using the old host as an example URL.
- **Checks that name a hostname:** none. The front-end health check and the uptime script probe loopback; the monthly data refresh does not use the public hostname.
- **Still to repoint by hand:** `~/Library/Application Support/Claude/claude_desktop_config.json` (remote MCP, still `https://climate-analytics.syena.io/mcp`) and `~/.claude/settings.json` line 71 (descriptive text). The Cloudflare redirect rule answers a POST with a 301, which many clients turn into a GET, so the MCP client may stop working until it is repointed to `https://degreesofcarbon.syena.io/mcp` (a 308 in the rule would keep the method).

## Live release

- **Dashboard `42abf53`**, live since 2027-01-01. Only the service worker file changed from `2e21d87`: PRs #239 and #240 update build and test packages for security alerts, and the order of the precache list moved with them. The production and preview checkouts are at the same commit; the API, MCP server and agent were not restarted.
- **Rollback:** the `2e21d87` release folder, which is kept whole.
- **Checked on both sites:** the ten pages load without errors in both themes, and a browser holding the previous service worker moves to the new one by itself.

## Chart colours: follow-ups from §5.34 (2026-11-10)

- **`SHARE_PALETTE`** (`climate-dashboard-react/src/lib/shareBars.ts`, Overview's share view): kept deliberately; see `SPEC.md` §5.36 for the reason, the rejected alternatives and what would reopen it (a theme-aware or colour-matched share view, meaning a fill palette in the design system).
- **Ask `compare_scenarios_across_countries` chart: fixed 2026-11-11.** `CompareScenariosWidget` (`climate-dashboard-react/src/agent/WidgetRenderer.tsx`) now draws one panel per scenario, as Scenario Comparison does: one colour per country, held across the panels (slot = the country's position), one shared y range, and one key and source line for all three. Past eight countries (the design system's categorical slots, after which every line takes the one "other" colour) it shows the table instead. Before, it coloured countries × scenarios by position, so a third country already ran into the shared colour. Scenario Comparison's own panels still allow ten countries, so countries 9 and 10 share the "other" colour there.

## Dependencies: follow-ups from the security triage (2026-11-11)

- **`glob` GHSA-3g3m-2fjr-6pw4: fixed 2026-11-11** by an override, `overrides.glob = { ".": "14.0.3", "minimatch": "11.0.2" }` (`climate-dashboard-react/package.json`). Upgrading `vite-plugin-pwa` to 2.x would not have fixed it: 2.0.0 still uses `workbox-build` 7.4.1 (the latest), which asks for `glob` ^11, and no 11.x is patched. `workbox-build` only calls `globSync`, which `glob` 14 keeps; the built `sw.js` precaches the same 12 URLs before and after. 14.0.3 (not the newer 14.0.4) because it accepts the already-pinned `minimatch` 11.0.2 (§ PR #109). Since 2027-01-01 the override is `glob` 15.0.14 with `minimatch` 11.0.26, for the later alerts (Dependabot #77 to #86, build-time only); `glob` 15 drops the stream functions, which `workbox-build` does not use. Drop the override once `workbox-build` moves to a patched `glob`. The `vite-plugin-pwa` 2.x upgrade is now optional, not a security fix.
- **`orjson` Dependabot alerts #72, #74, #75 and #76** (1 critical, 2 high, 1 moderate): **left open on purpose, 2026-12-23.** No fixed version exists, and the agent installs the package without calling it. The reasoning and the conditions are in `SECURITY.md`. Upgrade when a fixed version is published.
- **`deepmerge` Dependabot alert #56** (low, GHSA-gcqx-w48m-w2h4): build-time only, through `@rollup/plugin-node-resolve` under `vite-plugin-pwa`. No patched version exists yet; left open on purpose. Still unpatched on 2026-11-11 (4.3.1 is the latest release and inside the range). Recheck when a fix is published.
- **CodeQL #1–#5** were dismissed as false positives on 2026-11-11, each with its reason in the Security tab (two test assertions on lists or fixed strings, and an e-mail redaction regex writing Markdown). Dependabot #58 (`minimatch`) was fixed by #109.

## Data Explorer API: follow-ups from the #129 review (2026-11-24)

Both were raised by Copilot's review of the Explorer API (`SPEC.md` §5.37, decision 8; `api/explorer_datasets.py`, module docstring). Neither is an Explorer problem: they are properties of how the whole API and the pipeline publish data, so each needs its own change.

- **Eager loading at startup, or an approved snapshot.** Every loader is lazy and startup warms none (`api/data_loaders.py`, `api/climate_loaders.py`). The refresh job restarts the API only for an approved run and, after a failed week or an urgent pipeline summary, deliberately leaves it serving the previous data. But a file nobody has requested since the last restart is read for the first time from disk, so a first request after a failed refresh can read partly written or unapproved output (`ghg_filtered.csv` is overwritten in place by Week 1). This affects every endpoint that reads a CSV (`/forecasts`, `/scenarios`, `/historical`, `/correlation/*` and the Explorer). Either load and validate every file at startup (an API-wide change to `api/main.py`, with a clear failure when one is missing) or have the refresh job publish an approved snapshot (a directory or manifest the API reads from). Needs its own tests: warm nothing, rewrite a file, make the first request.
- **Publish data and provenance as one versioned snapshot (pipeline).** `pipeline/run.py` writes each source's provenance in the source step and builds the harmonized layer afterwards, with no version tying the two together. A run that fails in between leaves new provenance beside the previous harmonized CSV, so a table can be served with a release, citation or licence that describes newer data than it holds. `/api/correlation/*` has the same exposure. The fix is for the pipeline to write both under one version (for example a manifest naming the files and the provenance they belong to, replaced atomically as the last step) and for the API to read through it. Together with the item above this closes the gap between "approved" and "loaded".

## Forecast intervals: seeded per country (PR #128, merged 2026-12-09; Backlog B1 closed)

- **Done:** Week 4 §4.3's `fit.simulate(...)` now takes `random_state=forecast_seed(country)` (`FORECAST_SIMULATION_SEED` + CRC32 of the country name, `notebook/constants.py`). A refresh on unchanged data reproduces the same bounds; adding or removing a country leaves the others unchanged; the mean forecast is untouched. Test: `notebook/tests/test_forecast_seed.py`.
- **One-time effect, to note in the data record:** the 95% bounds in `ets_forecasts.csv` change once, on the first monthly refresh after the merge, because they move from the old unseeded draw to the seeded one. They then stay put until the data changes. Expect a one-off diff in the bounds (the mean should not move); do not read it as a data revision. Seeding makes the bounds repeatable, not less uncertain.
- **Not changed:** `pipeline/ets_baseline.py` still publishes point forecasts only, with no bands.

## Agent, models and Ask: open items (2026-12-23)

The live model is Qwen 4 (`qwen4-35b-a3b-ctx32k`); the 2026-12-23 model round is in `services/agent/OLLAMA_EVALUATION.md`. Memory rule: the model stays under about 64 GB, the unload job acts at 60 GB of real use, and 30 GB stays available.

**Before the next model round**

1. **Scorer v6**, frozen before any new model is scored, with every saved result re-scored. Known false failures:
   - E3 fails a correct "largest emissions decline" answer.
   - F3 failed two correct chart answers for the phrase "double-digit growth in the 2000s".
   - B3 and E2 each misread one correct Glimmer 1.5 answer.
   - Tier 1 flags Brazil's 10.8% as untraceable (10.75%, correctly rounded).
   - D2 is for the owner to decide: "larger numerically", said after pointing out that the units differ.
2. **A harder third tier**, written from a few weeks of recorded question shapes. Consider asking colleagues or former interns for real questions.

**Scheduled, or to watch**

3. **Question-shapes summary:** first run on 2026-12-31, with too few questions so far to draw conclusions from. Run it again before writing the third tier (item 2).
4. **Data refresh of 2027-01-10 (03:30):** afterwards run `evals/tier2/fixture_check.py` and check Tier 2's frozen figures. If the data changed, re-freeze and record the new vintage.
5. **Unload job log and name counts:** how often the job acts, and whether visitors ask about OPEC, NATO or similar groups, before adding more bloc lists.
6. **Ollama bug [#19891](https://github.com/ollama/ollama/issues/19891)** (saved prompts are never released): when it is fixed, remove the unload job and the notes about it in the Tier 1 README and the deploy notes.

**Checked on 2026-12-23 and closed**

- **The three jump-navigation bugs** (`SPEC.md` §5.19, §5.20) no longer occur. On the eight pages with jump links, at laptop and phone widths on preview, clicking scrolled to the section, arriving by a link moved focus to it, and Back to top appeared after more than one screen of scrolling.
- **A link straight to `/data-explorer#summary-stats`** did not always reach the section, because the jump ran before the two tables had loaded. Fixed in #232 and live since 2026-12-23: it reached the section on all 12 production loads, at laptop and phone widths.
- **The Data Explorer dataset switcher** from the handover shipped on 2026-11-24 (`SPEC.md` §5.37).

**Accepted for now, no action**

- The agent's workaround for "Taiwan", because Qwen 4 sometimes writes "Taipei".
- A crash report may include part of a question; the privacy notice says so.
- The political-status filter works from a list of phrases. The fixed text for places that are not in the data is the main safeguard.
- The privacy notice must be kept in step with any change to logging, retention, the AI provider or analytics.

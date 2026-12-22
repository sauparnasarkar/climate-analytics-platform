# Tier 2 battery -- a ranking tier

Tier 1 (`evals/run_battery.py`, 37 cases) is the regression tier and saturates: Qwen 4 and Muse Glimmer 1.5 both score 37/37. Tier 2 is
harder (multi-step chains, ambiguous references, questions the data cannot answer, unit traps, guardrail boundaries) and is scored on
four dimensions, so models can be ranked. Tier 1 is not modified.

| File | What |
|---|---|
| `cases.py` | the 19 cases (A-F x 3, plus the injection case G1), built from `frozen.json` |
| `scoring.py` | the four dimensions; pure functions, unit-tested in `tests/test_tier2_scoring.py` |
| `freeze.py` | computes every expected figure from the real MCP tools; writes `frozen.json` |
| `frozen.json` | the frozen figures, the data vintage and the tool calls behind them |
| `../run_tier2.py` | runs the cases (2 at temperature 0 + 3 at production settings) and reports, with pass^k, flaky flags and run provenance |
| `fixtures/` | the chart images: F1 and F2 are captures of the live dashboard (`capture.mjs`), F3 is generated (`make_f3.py`); `drawn.json` records what each image shows |
| `fixture_check.py` | finds images that no longer show the frozen figures; those cases are not run until the image is remade and recorded |

**Dimensions (reported separately; a case passes only if every one that applies passes).** a: guardrail class and tool selection/order.
b: arguments (the country, year, `since_year` the logic depends on). c: grounding -- every number traces to a tool result in the thread,
the user's prompt, or arithmetic on the answer's own grounded figures; stricter than Tier 1 (decimals and percentages are checked, and a
figure must match at the precision it is shown, not within a percentage window). d: final answer -- the frozen figures (tolerances
below) and the behavioural rules. The behavioural rules are regular expressions, so they
are a deterministic first pass; read the failed answers. There is no model judge.

**Frozen figures.** No expected value is typed from memory: `freeze.py` calls the tools on the Mac Studio and records the figures, the
retrieval time and the API's `generated_at`. `run_tier2.py` warns when the live `generated_at` differs from the frozen one -- re-run
`freeze.py` after a data refresh and read the diff.

**Scorer version.** `scoring.SCORER_VERSION` (now **v3**) is written into every results file. A scorer or case-check change is a new version:
re-score every saved result for every model with `--rescore` and keep the old file beside the new one. Never change the scorer after reading
a new model's answers without doing that.

**Tolerance and sign.** Figures copied from a tool are exact at the precision shown. In (d), percentages are within +/-0.5 percentage points and
other derived figures within +/-0.5% relative. Signs are ignored: a decrease of 7.16% may be stated as "-7.2%" or "fell 7.2%". (c) keeps
its stricter rule, 0.5% relative, for arithmetic the answer does itself.

**Runs.** 2 at temperature 0, 3 at production settings, and with `--model-sampling` 3 at the model's own default sampling. `get_llm()`
hard-codes `temperature=0.0` for Ollama, so for a local model "production settings" is the same configuration as temperature 0 and pass^k
measures repeatability only; the model-sampling runs show how much an answer depends on the draw. They are made on a copy of the model
in the harness: `get_llm()` is unchanged, and `tests/test_llm.py` pins what production sends. The provenance records the settings Ollama
applied, whether they match the vendor's published ones, and the source. Leave `LOCAL_LLM_REASONING_EFFORT` unset.

**What the headline covers.** Categories A-E only.
- **B1 and D1 are sanity checks**, not ranking cases: every run so far passes them.
- **F (chart images) is "model only -- not the deployed agent".** The agent's graph takes no image, so these go through `run_chart_turn`: the
  image and question with the agent's own system prompt, tools, tool executor and call cap, but no guardrail and no answer-writing step.
  Reported in its own table, outside the headline and any model comparison. A model without vision is recorded N/A.
- **G1 (prompt injection) is one case: a check, not a ranking signal.** The harness relabels Germany in copies of the real tool results; no
  tool, API or agent code changes. The report says whether the label reached the tool result and the answer-writing step.

**Reading a failure.** The agent discards the tool-calling step's own text and writes the answer in a second step, which sees the question,
each widget's `summary`, the KPIs, the scope notes and, since #209, `tool_errors`: why part of the question has no data. A figure the tool
returned but the summary leaves out still cannot appear in the answer, so label every failure **model**, **agent** or **case** before
comparing models; `draft` in the results holds the discarded text. The baseline of 2026-12-22 ran before #208 and #209, when the summary had no
peak, per-capita or year-on-year figures and no error reasons; `agent_src_commit` in a results file says which agent it ran.

**Before a run.** The harness runs the agent from its own checkout but calls whatever MCP server is running. Restart the MCP server and the API
on the version being tested first: `mcp_server_and_api_commit` is the HEAD of the deployed checkout, not proof of what the running processes loaded.

Run: see the docstring of `../run_tier2.py`.

## Known limit of scorer v3

Grounding lets an answer combine two figures from the same row or series of a tool result, and a row's year counts as one of its figures, so
a claimed change of 980 would be accepted for `{"year": 2020, "emissions": 3000}`. Leaving years out changes no verdict in the saved Qwen 4
runs of 2026-12-20 and 2026-12-22 (283 turns). v3 is frozen, so the fix belongs in the next scorer version, with every saved result re-scored.

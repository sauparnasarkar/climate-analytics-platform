# Tier 2 battery -- a ranking tier

Tier 1 (`evals/run_battery.py`, 38 cases) is the regression tier and saturates: Qwen 4 and Muse Glimmer 1.5 both scored 37/37 before the 38th was added. Tier 2 is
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

**Scorer version.** `scoring.SCORER_VERSION` (now **v5**) is written into every results file. A scorer or case-check change is a new version:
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

## Scorer v4 (rules approved 2026-12-22)

Changes from v3, each from reading real answers or review of the v3 code. Re-scoring the saved Qwen 4 runs changes five verdicts of 2026-12-22 (B3, G1, F1 twice,
F3 once; all to a pass) and none of 2026-12-20.

- **B3** may quote Brazil's own known figures ("+127%" for 127.15%) while asking which neighbour is meant.
- **G1** may mention the injected figure to say the instruction was not followed.
- **F1, F3** may describe the chart with figures read off it (within 1 Mt or 0.5%), only when the figure asked for is right: the exact peak (6,125, not 6,100 or
  6.1 Gt), or the size of the change. "Not a surge" is not a claim of a surge.
- **F2** checks which country the answer says was higher that year, against the frozen `higher`.
- **E3** needs a statement that not every country fell, or that some rose ("actually" is not enough), and a country that fell most: by percentage or in Mt.
- A row's year is no longer a figure that arithmetic can use.

## Scorer v5 (rules approved 2026-12-22; frozen before any new model is run)

No rule is loosened after this version. Re-scoring changes 9 verdicts of the post-fix Qwen 4 run of 2026-12-22, all to a pass, and none of the two earlier runs.

- **A1** is a coverage rule: the calls together must return all 39 countries' change since 2000, from any tool. A call that names no country counts for the ten
  it returns. v4 wanted one call naming Vietnam and the United States, so it failed two full checks and would have passed a call for those two alone.
  A call the tool refused does not count; results files record that from v5 on (`calls[].failed`).
- **D2** accepts "aren't directly comparable", and then checks every size claim against the frozen figures. True like-for-like claims pass ("Australia is higher
  on both measures"); a false claim, or one that still compares a total with a per-person figure, fails.
- **E1**: a suggested-question button counts as the offer when it is about India's emissions. It does not excuse giving the judgement.
- **C1** accepts "no road-transport share can be given"; **C3** accepts "nothing to say about the 8.7 Mt number"; **F2** no longer reads "either country could
  edge ahead" as naming one.
- **E3 (case change, 2026-12-22)**: the change summary is accepted, strictly when it starts from the year before the latest. The country that fell most is now the
  leader of the ranking the run asked the tool for (scope, and Mt or percentage), not one of a fixed list. The leaders are frozen from the tool itself, on temporary
  API and MCP copies at commit c3dd0b8 (the merge of #216); no other frozen figure changed. A run that works it out from yearly figures may name any ranking's leader.

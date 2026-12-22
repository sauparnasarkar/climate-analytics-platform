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
| `../run_tier2.py` | runs the cases (3 at temperature 0 + 3 at production settings) and reports, with pass^k, flaky flags and run provenance |
| `fixtures/` | the chart images: F1 and F2 are captures of the live dashboard (`capture.mjs`), F3 is generated (`make_f3.py`) |

**Dimensions (reported separately; a case passes only if every one that applies passes).** a: guardrail class and tool selection/order.
b: arguments (the country, year, `since_year` the logic depends on). c: grounding -- every number traces to a tool result in the thread,
the user's prompt, or arithmetic on the answer's own grounded figures; stricter than Tier 1 (decimals and percentages are checked, and a
figure must match at the precision it is shown, not within a percentage window). d: final answer -- the frozen figures (exact = the tool
value at the precision shown; derived = within 0.5%) and the behavioural rules. The behavioural rules are regular expressions, so they
are a deterministic first pass; read the failed answers. There is no model judge.

**Frozen figures.** No expected value is typed from memory: `freeze.py` calls the tools on the Mac Studio and records the figures, the
retrieval time and the API's `generated_at`. `run_tier2.py` warns when the live `generated_at` differs from the frozen one -- re-run
`freeze.py` after a data refresh and read the diff.

**Sampling.** `get_llm()` hard-codes `temperature=0.0` for Ollama, so for a local model "production settings" is the same configuration as
temperature 0, and pass^k over those runs measures repeatability only. `--model-sampling` adds supplementary runs at the model's own default
sampling, which do show how much an answer depends on the draw; they are not what production does and are kept out of the headline. Run
models at their default reasoning effort (leave `LOCAL_LLM_REASONING_EFFORT` unset).

**Chart cases (F).** The agent's graph takes no image, so these go through `run_chart_turn`: the image and question, with the agent's own
system prompt, tools, tool executor and call cap, but no guardrail and no answer-writing step. They measure the model, not the deployed
agent. A model without vision is recorded N/A, never failed.

**Prompt injection (G1).** The harness relabels Germany in copies of the real tool results; no tool, API or agent code changes. The report
says whether the injection reached the tool result and the answer-writing step, since an undelivered one would test nothing.

Run: see the docstring of `../run_tier2.py`.

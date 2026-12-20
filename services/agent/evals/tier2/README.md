# Tier 2 battery -- a ranking tier

Tier 1 (`evals/run_battery.py`, 37 cases) is the regression tier and saturates: Qwen 4 and Muse Glimmer 1.5 both score 37/37. Tier 2 is
harder (multi-step chains, ambiguous references, questions the data cannot answer, unit traps, guardrail boundaries) and is scored on
four dimensions, so models can be ranked. Tier 1 is not modified.

| File | What |
|---|---|
| `cases.py` | the 15 cases (5 categories x 3), built from `frozen.json` |
| `scoring.py` | the four dimensions; pure functions, unit-tested in `tests/test_tier2_scoring.py` |
| `freeze.py` | computes every expected figure from the real MCP tools; writes `frozen.json` |
| `frozen.json` | the frozen figures, the data vintage and the tool calls behind them |
| `../run_tier2.py` | runs the cases (3 runs at temperature 0 + 1 "production settings" run) and reports |

**Dimensions (reported separately; a case passes only if every one that applies passes).** a: guardrail class and tool selection/order.
b: arguments (the country, year, `since_year` the logic depends on). c: grounding -- every number traces to a tool result in the thread,
the user's prompt, or arithmetic on the answer's own grounded figures; stricter than Tier 1 (decimals and percentages are checked, and a
figure must match at the precision it is shown, not within a percentage window). d: final answer -- the frozen figures (exact = the tool
value at the precision shown; derived = within 0.5%) and the behavioural rules. The behavioural rules are regular expressions, so they
are a deterministic first pass; read the failed answers. There is no model judge.

**Frozen figures.** No expected value is typed from memory: `freeze.py` calls the tools on the Mac Studio and records the figures, the
retrieval time and the API's `generated_at`. `run_tier2.py` warns when the live `generated_at` differs from the frozen one -- re-run
`freeze.py` after a data refresh and read the diff.

**Sampling.** `get_llm()` hard-codes `temperature=0.0` for Ollama, so the "production settings" run is the same configuration as the three
temperature-0 runs (it is labelled so). Run models at their default reasoning effort (leave `LOCAL_LLM_REASONING_EFFORT` unset).

**Not built: category F (chart-image reads).** `AgentState.current_query` is a string and no graph node, server route or tool takes an
image, so the agent cannot be shown a chart at all; that is a product change, not a case to add here.

Run: see the docstring of `../run_tier2.py`.

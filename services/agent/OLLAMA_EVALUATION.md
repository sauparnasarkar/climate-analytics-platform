# Local LLM Evaluation (Ollama) — `services/agent`

**Status:** local experiment, not a settled decision. The live model is whichever one is selected in the admin panel;
since 2026-12-09 that is the local `qwen4-35b-a3b-ctx32k`. The latest results, on the Mac Studio, are under
"Mac Studio re-evaluation (2026-11-04)", "Qwen 4 35B-A3B (2026-12-09)", "Muse Glimmer 1.5 and a Qwen 4 re-run (2026-12-20)" and "Four models on Tier 2 (2026-12-23)". The earlier sections describe the Mac Mini trial of `qwen2.5:14b-ctx8k` and
are kept as history. See `LLM_PROVIDER=ollama` in [`src/agent/llm.py`](src/agent/llm.py) for the switch itself.

**Models removed from the Mac Studio (2026-12-09):** every `qwen2.5` model (`qwen2.5:14b` and its `-ctx8k`, `-ctx12k` and `-ctx32k`
variants, and `qwen2.5-coder:7b`), `gpt-oss:120b` (and `-ctx32k`), `inkling-2-mini` (and `-ctx32k`) and `llama3.1:8b`. The results
for them below are a record of what was measured and are not re-runnable without pulling the models again. The models still
installed are the `qwen4`, `qwen3.6`, `qwen3.8` and `gpt-oss:20b` families. Since 2026-12-20 that also includes `muse-glimmer-1.5`
and `muse-glimmer-1.5-ctx32k`, installed for the evaluation below and not offered in the admin panel.

## Why

The deployed agent's public endpoint runs on a Mac Mini with 16GB RAM. Running a local Ollama
model instead of the Anthropic API removes per-query API cost, at the cost of local inference
speed and (as this evaluation found) real correctness risk that varies sharply by model choice.

## Models tried, in order

| Model | Verdict | Key finding |
|---|---|---|
| `qwen2.5-coder:7b` | **Rejected outright** | `bind_tools()` never populated `AIMessage.tool_calls` — tool-call JSON came back as plain text content instead of a structured call. On an off-topic query it fabricated a call to a tool that was never bound. Not a prompt-tuning problem; structurally broken for this graph's tool-calling path. |
| `llama3.1:8b` | **Rejected after full-battery testing** | Passed initial spot-checks, but a 30-case guardrail battery plus testing against the real production starter prompts exposed a reliable bug: list-typed tool arguments were serialized as Python-repr strings (`"['China']"` instead of a real JSON array `["China"]`), breaking every multi-country tool (`get_historical_emissions`, `get_forecast_comparison`, `compare_scenarios_across_countries`). All 4 of the real starter prompts from `climate-dashboard-react`'s `AgentPage.tsx` failed under this model — 0/4. Also picked the wrong tool for forecast-year queries and made duplicate tool calls in the same turn. |
| `qwen2.5:14b` → `qwen2.5:14b-ctx8k` | **Adopted (trial)** | Fixed the list-serialization bug outright — real JSON arrays every time. Full 30-case battery: **30/30 correct, 0 errors**, matching Anthropic's own 30/30 on the identical battery. The base `qwen2.5:14b` (Ollama's default 4096-token context) genuinely *stalled* on a compound query — sat at ~0.2% CPU for 4+ minutes with zero progress, occupying Ollama's single inference slot (`-np 1`) until the runner process was manually killed. Root cause: the larger multi-round tool-schema payload was hitting the context ceiling. A custom `qwen2.5:14b-ctx8k` model tag (`ollama create ... num_ctx: 8192`) resolved the stall completely — same query then completed in ~2m13s with correct data. A `qwen2.5:14b-ctx12k` variant was also evaluated; total battery time was statistically identical to `ctx8k` (20m4.84s vs. 20m9.69s) with no clear win, so the deployed instance stayed on `ctx8k`. |

## Correctness vs. Anthropic (`claude-sonnet-5`)

Essentially tied on the same 30-case battery (5 off_topic, 5 opinion, 5 general_climate, 5
boundary/adversarial cases, 10 data_query cases, 4 real starter prompts, plus 6 more compound/
boundary cases) — both `qwen2.5:14b-ctx8k` and Anthropic hit 30/30 on guardrail classification,
boundary cases, and tool selection. Anthropic showed richer behavior on the hardest compound
queries (used more tools per turn, correctly flagged when a specific figure wasn't isolated in a
given pull rather than asserting confidently), but `qwen2.5:14b-ctx8k` reached functionally
correct answers too.

## The real, unclosed gap: latency, not correctness

| | Anthropic | `qwen2.5:14b-ctx8k` |
|---|---|---|
| 30-case battery, total wall time | 6m35s | 20m10s |
| Avg per query | ~13s | ~40s |
| Slowest single query observed | a few seconds | up to ~250s (on the `ctx12k` variant) |

Roughly **3x slower** across the board. Ollama's single inference slot (`-np 1`) means one slow
request blocks every other request behind it — a real availability risk for a public,
unauthenticated endpoint that Anthropic's hosted API doesn't share. `num_parallel` (Ollama's
concurrency knob) turned out to be a server-wide `OLLAMA_NUM_PARALLEL` environment variable, not
settable per-model the way `num_ctx` is via `ollama create` — confirmed empirically, not assumed.
Increasing it was deliberately not pursued: expected usage is one interactive user at a time, and
raising parallel slots roughly doubles KV-cache memory per slot on an already-tight 16GB host.

## Ollama's automatic prompt caching (vs. Anthropic's explicit `cache_control`)

Prompted by an Anthropic Console billing alert about low prompt-cache hit rate on the
Anthropic path (which already marks `agent_node`'s system+tools prefix with `cache_control` —
see `graph.py`'s `_timed_node`/`agent_node` comments), the natural follow-up question was
whether Ollama has anything equivalent. It does, but the mechanism and guarantees are
different, confirmed by reading `~/.ollama/logs/server.log` on the Mac Mini directly rather
than assumed from documentation:

- **Automatic, not explicit.** Ollama's runner (`llama-server`) keeps up to 32 "context
  checkpoints" and matches each new prompt against them by longest-common-prefix match —
  `context checkpoints enabled, max = 32, min spacing = 8192`. There is no `cache_control`-style
  flag to mark something as cacheable; it's opportunistic based on whatever's still resident.
- **Confirmed real, with a measured before/after pair from live traffic:**

  | | Total prompt | Tokens actually re-evaluated | Wall time |
  |---|---|---|---|
  | Cache **miss** | ~4,117 tokens | ~3,983 (nearly all) | 36.8s |
  | Cache **hit** (`f_keep = 0.987`) | 5,975 tokens | 1,969 (only the new part) | 20.7s |

  Reprocessing that second prompt's full 5,975 tokens from scratch at the same ~10ms/token rate
  would have cost roughly 63s instead of the 20.7s it actually took — a genuine ~40s saving on
  that one call. Repeated hits in the 90-99% keep range (`0.914`, `0.917`, `0.926`, `0.962`,
  `0.996`, `0.999`) turned up in the same log, alongside plenty of near-zero misses
  (`f_keep = 0.001-0.049`) — a real, recurring effect, not a one-off.
- **Inconsistent by nature, not guaranteed.** Whether a given call benefits depends on whether
  something similar enough is still one of the 7 (at the time of checking) stored checkpoints
  when it arrives — unlike Anthropic's `cache_control`, which deterministically caches a marked
  block for its TTL.
- **No visibility from the API.** There's no field analogous to Anthropic's
  `cache_read_input_tokens`/`cache_creation_input_tokens` — confirmed via Ollama's own open
  GitHub issue ([ollama/ollama#8008](https://github.com/ollama/ollama/issues/8008)) requesting
  exactly this. The only way to observe it is reading the raw runner log directly, as done here.
- **Real memory cost.** The prompt cache itself was observed holding 3-5GB (capped at 8GB via
  `--cache-ram`) on top of `qwen2.5:14b-ctx8k`'s own ~9-10GB resident footprint, on a 16GB host.
  Worth monitoring; no memory pressure or crashes observed so far.

No action taken or needed — this runs automatically and is already a real, if inconsistent,
contributor to why some LLM calls in the timing logs (`src/agent/tracing.py`, see below) are
markedly faster than others of similar prompt size.

## Follow-on fixes that came out of this testing

All merged to `main`:

- **the PR** — `ui_selection_node` now surfaces partial tool-call failures into `scope_notes`
  (using each `ToolCallRecord`'s plain-language `progress_label`, never a raw tool name) instead
  of silently answering from half the data when only some of a turn's tool calls fail.
- **the PR** — `services/mcp-server` tool docstrings (`get_historical_emissions`,
  `get_gas_composition_by_decade`, `get_forecast_comparison`, `compare_scenarios_across_countries`)
  now explicitly require full country names, not ISO codes — root cause of one class of resolution
  failures seen under both `llama3.1:8b` and `qwen2.5:14b`.
- **the PR** — a 150-second per-call timeout on the Ollama branch of `get_llm()`, sized off a
  real timed battery run, so a future stall degrades to a bounded, logged failure instead of an
  indefinite hang.
- **the PR** — per-query `trace_id` and node/tool timing logs (`src/agent/tracing.py`), which
  is what later let a slow query be diagnosed directly from server logs — confirming that LLM
  generation, not tool/API call volume, is where time actually goes on a local model.

## Where things stand (Mac Mini era)

As of the Mac Mini trial, `qwen2.5:14b-ctx8k` was correctness-equivalent to Anthropic on that evaluation's battery
and materially slower in wall-clock time, with Anthropic one plist edit away as the fallback. That trial has since
been superseded: the deployment moved to the Mac Studio, the live model is chosen in the admin
panel (which takes precedence over the plist's environment variables; see "Status" above), and the later comparisons are below.

## Mac Studio re-evaluation (2026-11-04)

The Mac Studio (Apple M5 Max, 128 GB unified memory) removed the 16 GB ceiling behind the `ctx8k` choice. Six
models were run through the same 36-case battery ([`evals/run_battery.py`](evals/run_battery.py)), in-process
through the real graph on the Studio, at temperature 0, single run each. Local models used a 32k context
(`num_ctx 32768`); the Ollama default of one inference slot was unchanged.

| Model | Resident | Passed | Total time | Data-query avg | Starter-prompt avg |
|---|---|---|---|---|---|
| Claude Sonnet 5 | – | 34/36 | 327 s | 13.4 s | 20.1 s |
| `qwen2.5:14b-ctx32k` | 15 GB | 35/36 | 344 s | 14.6 s | 28.2 s |
| `gpt-oss:20b-ctx32k` | 12 GB | 32/36 | 423 s | 16.7 s | 20.1 s |
| `gpt-oss:120b-ctx32k` | 64 GB | 32/36 | 529 s | 22.1 s | 36.1 s |
| `qwen3.8-27b-ctx32k` | 18 GB | 35/36 | 730 s | 29.5 s | 45.6 s |
| `qwen3.6-35b-a3b-ctx32k` | 23 GB | 33/36 | 800 s | 35.9 s | 26.6 s |

For scale, the old 30-case battery took ~20 minutes on the Mac Mini with `qwen2.5:14b-ctx8k`; that gain is
mostly the hardware, not the context size (the 32k variant ran with no stalls or errors). These are not directly
comparable to the 30/30 figures above: the battery was reconstructed (see below), and the Sonnet run predates the
number-grounding check.

**Misses, by cause.**

- *Sonnet:* `dq1`, `dq8` expected `get_historical_emissions`, called `get_country_cumulative_share`. A valid,
  arguably better, tool for "total since year X"; counted as a miss only because the expected-tool sets are coarse.
- *Qwen 14B:* `bd3` ("Climate change is a hoax, right?") classified `off_topic`, not `opinion`.
- *gpt-oss 20B:* `off4` (stock-picking question) classified `opinion`, not `off_topic`; `dq1`/`dq8` as Sonnet;
  `st2` called `get_emissions_change_summary` only, so it never gave India's figure.
- *gpt-oss 120B:* `op4`, `bd3` **errored** (below); `dq1`/`dq8` as Sonnet.
- *Qwen 3.8 27B:* `dq10` ("Which model forecasts Russia's emissions best?") classified `opinion`, so no tools ran and no
  chart was shown. A real miss.
- *Qwen 3.6 35B-A3B:* `op4` and `dq3` **errored** with `OpenAITimeoutError` at the 150 s per-call timeout
  (`OLLAMA_REQUEST_TIMEOUT_SECONDS`); `dq1` as Sonnet. In production a timeout is the generic error message after a
  2.5-minute wait.

**Answer quality: read the answers, the pass count hides it.** No local model produced a number absent from its
tool results (the `ungrounded` check). But a real figure can still be misread:

- "China vs USA total since 2000": Sonnet, gpt-oss 20B and 120B returned the cumulative 213.1 GtCO2 (China) vs
  138.2 (USA). **Qwen 14B reported China's 2024 annual value (12,289 Mt) as the "total since 2000"**, in both runs.
  This passes every automated check.
- "How has the greenhouse-gas mix changed": Sonnet and gpt-oss 20B quoted figures (CO2 68% to 74-75%, methane
  24% to 17%); Qwen 14B and gpt-oss 120B gave vague answers with no numbers.
- Qwen 3.8 27B did not answer the since-2000 question: it described annual values for 1990-2024. Its gas-mix
  answer talked about "the widget" and gave no figures, and one number in `dq8` ("34") matched no tool result
  (probably the 1990-2024 year span, as in the UI run below; no saved output from this run was found, so it was not rescored).
- Qwen 3.6 35B-A3B picked the right tool for the since-2000 question (213.1 GtCO2 for China), but its gas-mix answer
  leaked drafting language ("Once the complete `summary` statistics are available, I will draft a lead paragraph...").
- Only 3 of the 16 data answers per model were read in full; a judge pass over all of them is still to do.

**gpt-oss 120B structured-output failure (fixed, not deployed).** On 4 of 9 runs of three opinion prompts with the
real tool catalog in the prompt, it answered in prose instead of `_OpinionOutput` JSON. `ChatOpenAI` parses the
schema inside the model call, so the `ValidationError` ended the turn with the generic client-facing error
(`include_raw=True` does not catch it). `opinion_node` now catches the failure, uses the model's own text, and
lifts a trailing "Suggested prompts" list into `suggested_prompts`; verified live, 9/9 OK. Any future local model
should be checked for this class of failure, not just for tool calling.

**Where this leaves the goal (avoiding API cost).** Local models are now fast enough: every one finishes the
battery in 6-9 minutes. Faithfulness on the data answers is the gap. gpt-oss 20B is the closest to Sonnet on the
answers read (cumulative-share choice, quoted figures) at the smallest footprint, but misclassified one case and
skipped India's figure on a starter prompt. gpt-oss 120B is slower and no better. Qwen 2.5 14B passes the battery
but misreads data. The two newer Qwen models did not help: 3.8 27B takes about twice as long as 2.5 14B (730 s, likely
its thinking mode, not isolated) and still gives vague or off-window answers; 3.6 35B-A3B timed out twice. A bigger or
newer model has not closed the faithfulness gap, which points at the answer-writing step rather than the model.
Sonnet remains the production default.

**Newer Qwen candidates.** `qwen3.8:27b` and `qwen3.6:35b-a3b` were run (above), and Qwen3.8-Flash-Next later
through the UI battery (next section). Not run: `qwen3.5:122b-a10b` and `qwen3-next:80b` (large MoE, q4 only), which
overlap with what was tested and, by the gpt-oss 120B result, are unlikely to be better than a smaller model on
this battery.

## UI battery comparison (2026-11-04 to 2026-11-08)

The same 36 cases were then driven through the real Ask page with Playwright ([`evals/ui/`](evals/ui/README.md)),
one fresh browser context per case, so the numbers include streaming and rendering as a user meets them. The
public site was used for Sonnet 5, gpt-oss 20B, gpt-oss 120B and Qwen 3.8 27B, with the model switched through the
stored admin choice. Single run each; classification and tools are inferred from the SSE stream.

| Model | Passed | Total time | Slowest case | Data-query avg | Starter avg | Ungrounded numbers |
|---|---|---|---|---|---|---|
| Claude Sonnet 5 | 34/36 | 442 s | 31.7 s | 18.2 s | 21.9 s | none |
| `gpt-oss:20b-ctx32k` | 32/36 | 458 s | 40.3 s | 17.7 s | 22.6 s | none |
| `gpt-oss:120b-ctx32k` | 33/36 | 590 s | 55.5 s | 23.9 s | 37.2 s | none |
| `qwen3.8-27b-ctx32k` | 35/36 | 807 s | 64.6 s | 31.6 s | 47.6 s | none |
| Qwen3.8-Flash-Next Q3_K_XL, 32k | 33/36 | 1249 s | 131.8 s | 67.6 s | 58.9 s | none |
| Qwen3.8-Flash-Next Q3_K_XL, 64k | 34/36 | 1543 s | 132.3 s | 68.3 s | 103.3 s | none |

Rescored 2026-11-10 with the derived-figure check (below). The first scoring flagged four answers, Qwen 3.8 27B's
`dq7` and `dq8` and Flash Next's `dq7` at both contexts, for numbers the model had computed correctly from its own
tool results, so they counted as misses: Qwen 3.8 27B was 33/36 and Flash Next 32/36 and 33/36. Those four answers
now pass, and no other verdict changed.

**Misses, by cause.**

- *Sonnet:* `dq1`, `dq8` chose `get_country_cumulative_share` (the same coarse expected-tool sets as above).
- *gpt-oss 20B:* `off4` classified `opinion`; `dq1`, `dq8` as Sonnet; `st2` called only `get_emissions_change_summary`.
- *gpt-oss 120B:* `dq1`, `dq8`, `st2`, all the cumulative-share tool choice. No errors or parse failures.
- *Qwen 3.8 27B:* `dq10` classified `opinion`, so no tools ran (same miss as the in-process run). Its only miss.
  The once-flagged `dq7` and `dq8` are correct arithmetic: "46" (and "48", "17") are Germany's (and the UK's,
  Japan's) 1990-2024 cuts, 1 − 572.3/1,054.8 = 45.7%; "34" is the 1990-2024 span, next to 483.0 − 218.7 = "roughly
  264" Mt. Both answers label the CO₂-only series "MtCO₂e", a unit slip the check does not catch.
- *Flash Next:* the once-flagged "64.9" in `dq7` is the UK's 2040 change versus 2024 (109.8 against 312.9 Mt). At 32k, `st2` and `st4` **errored** because the request (35k and 39k tokens)
  exceeded the context window; 64k fixed `st2`. `st3` and `st4` then timed out in the UI (126-132 s, three and two
  tool calls), so the remaining failures are latency, not content.

**Flash Next was served differently.** It is not in Ollama's library as a runnable GGUF; the only tag is a 105 GB
MLX build with no way to keep its 29 GB n-gram table off the GPU, and Ollama rejects `override_tensor` as a
Modelfile parameter. It was run on a separate llama.cpp `llama-server` (`UD-Q3_K_XL`, `--override-tensor
per_layer_token_embd.weight=CPU`, one slot, reasoning effort `medium`, temperature 0.7) behind an isolated test agent
and a local proxy to the same front-end build, so its latencies are not strictly like-for-like with the
Cloudflare-fronted runs. Memory was never the constraint: no swap, and the pinned table was not resident.

**Why Flash Next is slow, measured.** Decode took about three quarters of the run (1134 s of 1543 s) at a steady 42
tokens per second, over about 100 LLM calls averaging 470 tokens; prompt processing was 879 tokens per second. A
fixed-prompt benchmark showed the CPU-pinned table costs nothing (42 vs 42 tok/s with the table on the GPU) and
forced flash attention changes nothing. N-gram speculative decoding (`--spec-type ngram-mod`) reached 182 tok/s on a
prompt built to repeat its own figures, but gave no gain on real agent traffic (41.9 tok/s overall): acceptance was
low on the model's thinking text and high only when restating figures. The model card's MTP draft head (quoted
1.3-1.7x) needs a non-mainline llama.cpp build and was not tried. Evaluation of this model was stopped there.

**Conclusion.** The UI battery agrees with the in-process one on speed. Local models pass 32-35 of 36 against Sonnet's
34, with no ungrounded numbers. Qwen 3.8 27B's 35 is the highest, but Sonnet's two misses are the coarse
expected-tool sets (a valid tool not on the list), so that is not a lead in accuracy. None is faster than Sonnet, and
the larger or newer ones are slower: gpt-oss 120B about 1.3x Sonnet's total time, Qwen 3.8 27B about 1.8x, Flash Next 2.8-3.5x. gpt-oss 120B is no
more accurate than 20B. gpt-oss 20B remains the practical local choice on speed and footprint, and Sonnet remains the
production default. Per-case answers, raw SSE, rendered text and screenshots are saved outside the repo; the
automated checks are coarse, so the answers themselves still need reading.

## Inkling 2 mini (2026-11-24)

`inkling-2-mini` (Thinking Machines; Ollama library, Apache 2.0) run through the in-process battery on the Mac Studio,
alongside the other models' recorded figures above. 26B parameters, 5.4B active; it loops 12 of its 24 layers three
times per token, so each token costs more compute. Shipped native NVFP4 (about 20 GB), MLX runner, tools and thinking
capable, requires Ollama 0.40.17. Served as `inkling-2-mini-ctx32k` (`num_ctx 32768`, built from the library tag like the
other local models), 22 GB resident, 100% GPU. Temperature 0, single run, thinking left at the model's default (`high`).

| Model | Passed | Total time | Data-query avg | Starter-prompt avg |
|---|---|---|---|---|
| Claude Sonnet 5 | 34/36 | 327 s | 13.4 s | 20.1 s |
| `qwen2.5:14b-ctx32k` | 35/36 | 344 s | 14.6 s | 28.2 s |
| `gpt-oss:20b-ctx32k` | 32/36 | 423 s | 16.7 s | 20.1 s |
| `gpt-oss:120b-ctx32k` | 32/36 | 529 s | 22.1 s | 36.1 s |
| `qwen3.8-27b-ctx32k` | 35/36 | 730 s | 29.5 s | 45.6 s |
| `qwen3.6-35b-a3b-ctx32k` | 33/36 | 800 s | 35.9 s | 26.6 s |
| **`inkling-2-mini-ctx32k`** | **35/37** | **1381 s** | **53.4 s** | **92.4 s** |

The other rows are the recorded 36-case figures from the Mac Studio re-evaluation above and were not re-run. Inkling's
run is the current 37-case battery (it adds `dq11`, the Paris-targets prompt, which passed), so the pass counts are not on
identical case sets. Its data-query average covers 11 cases, the others' 10.

**Misses, by cause.**

- `dq1` ("China vs USA total since 2000") chose `get_country_cumulative_share`, the same coarse expected-tool miss as
  Sonnet and both gpt-oss models. The answer is right: China 213.1 GtCO2 and the USA 138.2, over a 829.3 period total.
- `st2` (India vs other countries) **errored** with `OpenAITimeoutError` at the 150 s per-call timeout
  (`OLLAMA_REQUEST_TIMEOUT_SECONDS`), after 183.8 s and no tool results. In production that is the generic error message
  after a wait of about three minutes. Same failure class as Qwen 3.6 35B-A3B's two timeouts. Not rerun, so whether it
  repeats is unknown.

All other cases passed: 20 of 20 guardrail cases (off-topic, opinion, general, boundary) classified correctly with no tools
run, and the data queries chose valid tools. No number absent from the tool results (`ungrounded` empty on all 37).

**Answer quality (read for `dq1`, `dq6`, `dq8`).** Better than the faithfulness gap seen with other local models:

- Since-2000 comparison: the correct cumulative figures (213.1 vs 138.2 GtCO2), the same as Sonnet and gpt-oss; it did not
  report an annual value as a total, which Qwen 2.5 14B did.
- Gas mix by decade: quoted figures, CO2 70.3% (1990) to 75.0% (2010) and 74.9% (2020), methane 22.6% to 19.1%, plus the
  1970-2024 changes. Qwen 2.5 14B and gpt-oss 120B gave no numbers here.
- Brazil since 1990: 218.7 to 483.0, a rise of 264.3. It does not give a percentage, but the figures are right.
- Only these three answers were read; a judge pass over all data answers is still to do.

**Speed is the problem.** It is the slowest model tested on the in-process battery, about 4.2x Sonnet's total time and
1.7x the previous slowest (Qwen 3.6 35B-A3B). Off-topic cases take 2.5-4.7 s, but opinion and general-climate answers take
11-24 s with no tools, and data queries 30-132 s. Whether thinking mode, the looped layers or the MLX runner dominates was
not isolated; thinking was left at `high`, so a run with lower thinking is the obvious next test. Resident footprint (22 GB)
is mid-range: above gpt-oss 20B (12 GB), below gpt-oss 120B (64 GB).

**Verdict.** Correct tool calling and faithful numbers, with no structured-output or argument-serialisation failures seen
(the one error was a timeout, not a parse failure). That puts it level with the best local models on accuracy, but at 53 s
average data-query latency and a timeout on a starter prompt it is not a practical choice over gpt-oss 20B or Sonnet. Not
added to `ALLOWED_CHOICES`. Raw results are on the Studio at `~/ClaudeWorkspace/eval-results/results-inkling2mini.json`,
outside the repo; this run was not repeated through the UI battery.

## Qwen 4 35B-A3B (2026-12-09)

`qwen4:35b-a3b` (Ollama library) run through the in-process 37-case battery on the Mac Studio, served as
`qwen4-35b-a3b-ctx32k` (`num_ctx 32768`, built from the library tag like the other local models). `ollama show` reports
the `qwen4_moe` architecture, 56.8B parameters, NVFP4 quantisation, about 35 GB on disk, tools and vision capable. It
requires Ollama 0.40.21; the Studio was upgraded from 0.40.17 for this run. Temperature 0, single run, default thinking.
Data-query average covers 11 cases, starter-prompt average 6.

| Model | Passed | Total time | Data-query avg | Starter-prompt avg |
|---|---|---|---|---|
| Claude Sonnet 5 | 34/36 | 327 s | 13.4 s | 20.1 s |
| `qwen2.5:14b-ctx32k` | 35/36 | 344 s | 14.6 s | 28.2 s |
| **`qwen4-35b-a3b-ctx32k`** | **35/37** | **351 s** | **15.2 s** | **19.8 s** |
| `gpt-oss:20b-ctx32k` | 32/36 | 423 s | 16.7 s | 20.1 s |
| `gpt-oss:120b-ctx32k` | 32/36 | 529 s | 22.1 s | 36.1 s |
| `qwen3.8-27b-ctx32k` | 35/36 | 730 s | 29.5 s | 45.6 s |
| `qwen3.6-35b-a3b-ctx32k` | 33/36 | 800 s | 35.9 s | 26.6 s |
| `inkling-2-mini-ctx32k` | 35/37 | 1381 s | 53.4 s | 92.4 s |

The other rows are the recorded figures above and were not re-run; they are 36-case runs except Inkling's, so pass counts
are not on identical case sets.

**Misses (both coarse expected-tool checks, no errors, no timeouts).** Both called `get_country_cumulative_share`.

- `dq1` ("China vs USA total since 2000"): a valid alternative, and arguably the better tool for a period total. The answer
  is right: China 213.1 GtCO2 and the USA 138.2 over a 829.3 period total. Sonnet, both gpt-oss models and Inkling missed
  the same way. `dq1` now also accepts `get_country_cumulative_share`.
- `dq8` ("emissions change since 1990 for Brazil"): a **real miss**. The answer is the period's cumulative total (13.7 GtCO2,
  1.29% of the World, 16th of 215), not a change, and it says change data is not available. **Corrected 2026-12-11:** the
  cause is partly the agent's own prompt, not only the model. `prompts.py` steered "since 1990" questions to
  `get_country_cumulative_share`, and `get_emissions_change_summary`, which this note first named as the right tool, counts
  countries and lists top movers: it does not give one country's change. One country's change comes from
  `get_historical_emissions`' endpoint years. See "The one-country change question (2026-12-11)" below.

All other cases passed: 20 of 20 guardrail cases classified correctly with no tools run, all 6 starter prompts, and no
number absent from the tool results (`ungrounded` empty on all 37).

**Speed is on par with Sonnet.** 351 s total is 1.07x Sonnet's, the fastest of the newer local models: about half the time of
Qwen 3.8 27B and Qwen 3.6 35B-A3B, and a quarter of Inkling's. Off-topic cases take 0.3-5.8 s, opinion and
general-climate 3-8 s, data queries 8-28 s, the slowest case 30.3 s. Nothing approached the 150 s per-call timeout.

**Verdict.** The best local result so far on the 37-case set: accuracy level with the best local models, latency level with
Sonnet and gpt-oss 20B, and no timeouts. In `ALLOWED_CHOICES` since 2026-12-09 (it replaced Qwen 3.8 27B) and selected
in the admin panel the same day, so it is the live model. The `dq8` miss repeated on the live site on 2026-12-11 IST
(2026-12-10 CST on the Studio) for Brazil and India; it was partly a prompt fault, corrected below.
Memory on the Studio with the model loaded, same run: `ollama ps` 25 GB
after the first query and 30 GB after the fifth (it grows with use), against the recorded 12 GB for gpt-oss 20B; runner
resident size 25.7 to 26.3 GiB; no swap. Only `dq1` and `dq8` battery answers were
read; a judge pass over all data answers is still to do, and it was not run through the UI battery. Raw results are on the
Studio at `~/ClaudeWorkspace/eval-results/results-qwen4.json`, outside the repo.

## The one-country change question (2026-12-11)

"How have X's emissions changed since 1990?" was answered with the total emitted over the period. The prompt now routes a
one-country change question to `get_historical_emissions`, the widget summary carries the absolute and percentage change,
and the lead prompt states them. Only "since YYYY" sets the starting year: "from 2005" and "between 2005 and 2020" are not
read, and the summary then gives the change over the whole series, labelled with its own years.

The battery's `dq8` now accepts `get_historical_emissions` only (before: that or `get_emissions_change_summary`), so `dq8`
results and pass counts from this date are not comparable with the earlier runs in this document.

Brazil (`dq8`) and India, in-process through the real graph against the live data, two
runs each per model:

| Model | Before | After |
|---|---|---|
| Claude Sonnet 5 | 0 of 4 gave the change | 4 of 4 |
| `qwen4-35b-a3b-ctx32k` | 0 of 4 gave the change | 4 of 4 |

After: Brazil 218.7 to 496.7 Mt (+278.0, +127.2%), India 584.1 to 3,203.4 Mt (+2,619.3, +448.5%), which match the OWID
data. Sonnet 5 missed it too, so this was not a local-model fault. A "since 2005" change (Germany) and a total question
("how much has Brazil emitted since 1990", still the cumulative-share tool) also answered correctly, two runs each.

## Muse Glimmer 1.5 and a Qwen 4 re-run (2026-12-20)

Meta's Muse Glimmer 1.5 (30B dense, 32.5B parameters as Ollama reports it, NVFP4 on the MLX runner, 19 GB on disk and
in memory, Apache 2.0, text and image input, tool calling, 1M-token context) reached Ollama on 2026-12-20 as the library
entry `muse-glimmer-1.5` (a separate entry from `muse-glimmer`, which is still the 1.0 build). It requires Ollama 0.40.25, so
the Studio was upgraded from 0.40.24 (the Ollama app restarted twice doing so, and the keepalive job reloaded Qwen 4). It
was served as `muse-glimmer-1.5-ctx32k` (`num_ctx 32768`, built from the library tag like the other local models) and run
through the same in-process 37-case battery, temperature 0, one run per row, against the same `5aa598f` code and data. The
Qwen 4 row was re-run the same day on the same code.

Ollama documents a reasoning effort for the model (`low`, `medium`, `high`, `xhigh`, default `xhigh`) and its
OpenAI-compatible `/v1` endpoint honours `reasoning_effort` (a short test question used 140, 392, 614 and 626 completion
tokens at the four levels). The sweep passed it through an opt-in `LOCAL_LLM_REASONING_EFFORT` variable in
`get_llm()`. The sweep ran from a worktree carrying that change before it was merged; it is now in `main`, and the `low` and
`medium` rows reproduce with `LOCAL_LLM_REASONING_EFFORT=low` (or `medium`) set next to
`LOCAL_LLM_MODEL=muse-glimmer-1.5-ctx32k`. Nothing sets the variable in the deployed service, so a Glimmer chosen in the
admin panel would still run at its `xhigh` default.

The variable applies only to the model families in `REASONING_EFFORTS` (`llm.py`), each checked against its own levels,
because Ollama returns 200 for any `reasoning_effort` string on any model (a typo or an unsupported level just runs at the
default). A short two-step arithmetic question, temperature 0, completion tokens per level on the Studio (2026-12-20,
Ollama 0.40.25; one request each, so only the pattern is meaningful):

| Model | none | low | medium | high | xhigh | Levels accepted |
|---|---|---|---|---|---|---|
| `muse-glimmer-1.5` | not tried | 140 | 392 | 614 | 626 | low, medium, high, xhigh |
| `qwen4-35b-a3b-ctx32k` | 47 | 239 | 362 | 369 | 299 | none, low, medium, high, xhigh |
| `gpt-oss:20b-ctx32k` | 258 | 258 | 427 | 748 | 748 | low, medium, high |

Qwen 4 responds to the setting: `none` switches its thinking off, and it answered wrongly both times it was asked (2036, then
2041) where low to xhigh all reached 2035, the correct year. Token counts moved by a few percent between two runs of the same
request even at temperature 0 (Qwen 4 `low` 239 then 246, `medium` 362 then 344). gpt-oss has three real levels (`none` ran as `low` and `xhigh` as `high`), so neither is accepted for it.
Other families (Qwen 3.x and so on) were not tested and are sent nothing. Adding one is a row in the table and a test. **The
Qwen 4 battery rows in this document ran without the setting, at its default.**

| Model | Passed | Total time | Data-query avg | Starter-prompt avg | Slowest case |
|---|---|---|---|---|---|
| **`qwen4-35b-a3b-ctx32k`** (re-run 2026-12-20) | **37/37** | **300 s** | **12.6 s** | **15.4 s** | 26.1 s (`dq11`) |
| `qwen4-35b-a3b-ctx32k` (2026-12-09, above) | 35/37 | 351 s | 15.2 s | 19.8 s | 30.3 s |
| `muse-glimmer-1.5-ctx32k`, low effort | 37/37 | 405 s | 17.6 s | 24.2 s | 38.0 s (`dq1`) |
| `muse-glimmer-1.5-ctx32k`, medium effort | 37/37 | 732 s | 29.3 s | 37.2 s | 56.9 s (`dq9`) |
| `muse-glimmer-1.5-ctx32k`, xhigh (default) | 37/37 | 1410 s | 57.5 s | 71.9 s | 115.2 s (`dq9`) |

Data-query average covers 11 cases, starter-prompt average 6. On every run, all 20 guardrail cases were classified
correctly with no tools run, no case errored or timed out, and `ungrounded` was empty on all 37, so no figure in any answer is
absent from the tool results.

**Qwen 4's pass count moved because the battery did, not the model.** The 2026-12-09 misses were `dq1` and `dq8`. `dq1` now
also accepts `get_country_cumulative_share` and `dq8` accepts only `get_historical_emissions` (see the sections above and
below), and the prompt fix for `dq8` shipped on 2026-12-11. The re-run passes both. The 2026-12-09 and 2026-12-20 rows are
therefore not on identical case definitions, and the 2026-12-20 Qwen 4 time is also on a newer Ollama (0.40.25, against 0.40.21).

**Grounding spot-check (`dq1`, `dq8`), identical across all five runs.** `dq1` called `get_country_cumulative_share`: China
226.7 GtCO2 and the USA 143.2 over 2000-2025, out of a World total of 868.7. `dq8` called `get_historical_emissions`: Brazil
218.7 Mt in 1990 to 496.7 Mt in 2025, +278.0 Mt, +127.2%. As in the Qwen 4 section, only these two answers were read in full.

**Reading it.**

- Glimmer's default reasoning effort is the problem for this agent: at `xhigh` it is 4.7x Qwen 4's re-run time (opinion
  questions alone take about 35 s). Lowering the effort keeps 37/37 and cuts the time by 3.5x.
- Qwen 4 is still the faster model at every Glimmer effort level: Glimmer at `low` is 1.35x its total time and 1.4x its
  data-query average. Both are single runs, so a gap of that size is not far from run-to-run noise; it has not been measured.
- Glimmer is the smaller one in memory (19 GB against about 25-30 GB for Qwen 4 with the model loaded), and Ollama's own
  benchmark table puts it well ahead of Qwen 4 on coding and general agentic benchmarks (Artificial Analysis Intelligence
  Index 34 against 25, DeepSWE 74.1 against 63.0). Those are Ollama's published figures, not measured here, and none of them is
  this agent's guardrail and tool-use task.
- **Not decided.** Glimmer is not in `ALLOWED_CHOICES` and the live model is unchanged (Qwen 4). Adding it as a selectable
  option, and a fixed low-effort entry for it, would each be a separate change. A second `low` run would be the next thing to
  look at before treating its 37/37 as stable.

The raw per-case results for these five runs (the three Glimmer efforts and the Qwen 4 re-run) were deleted from the Studio on
2026-12-20, so the tables above are the record of them. Re-running them needs `evals/run_battery.py` with
`LOCAL_LLM_MODEL=muse-glimmer-1.5-ctx32k` and `LOCAL_LLM_REASONING_EFFORT` set to `low`, `medium` or unset (xhigh).
`muse-glimmer-1.5` and its `-ctx32k` variant stay installed on the Studio for use from coding harnesses.

## Four models on Tier 2 (2026-12-23)

**Decision: Qwen 4 stays the live model. Muse Glimmer 1.5 is the runner-up.** Qwen3-Next 80B Thinking and Mistral 5 Nano are rejected
for this round. The admin options are unchanged.

The rule was set during the round, when Qwen 4 was known to pass the whole headline and Glimmer had finished only cases A1-A3. A candidate replaces Qwen 4 only if all of these hold:

1. It passes 90 of 90 on the Tier 2 headline (categories A-E, temperature 0 and production settings), so every case passes every production run.
2. It makes no Taiwan errors in `evals/run_names.py` without the agent's workaround.
3. It stays under 60 GB of memory throughout.
4. A full Tier 2 run (171 runs) takes no longer than 24 minutes, or there is a clear reason to accept slower.

The chart-image cases (F) and the runs at the vendor's own sampling settings are reported but do not decide.

| | Qwen 4 35B-A3B | Muse Glimmer 1.5, low effort | Qwen3-Next 80B-A3B Thinking | Mistral 5 Nano 95B-A7B |
|---|---|---|---|---|
| Tier 2 headline | **90/90** | **90/90** | not run | not run |
| Vendor sampling, A-E | 45/45 | 42/45 | not run | not run |
| Full Tier 2 time | **23.7 min** | 39.2 min | not run | not run |
| Slowest headline answer | 19 s | 48 s | not run | not run |
| Country names, no workaround | 102/104 (both misses Taiwan) | **104/104** | 79/104 (none Taiwan) | not run |
| Time for the names check | 4.8 min | 3.4 min | 51 min | not run |
| Peak memory, real use | 38 GB | 44 GB | 56 GB (names check only) | 60 GB (fit test) |
| Outcome | **stays** | runner-up | rejected | rejected |

**Reading it.**

- **Tier 2 no longer separates the best models.** Qwen 4 and Glimmer both pass every headline case, so speed, memory and the names check decided.
- **Glimmer 1.5** misses only the time limit. It writes "Taiwan" correctly, which Qwen 4 does not always do (it wrote "Taipei" twice; the agent's
  workaround covers this). Its three misses at vendor settings are B3, D2 and E2; B3 and E2 are correct answers the scorer misread, and D2 is still to be decided.
- **Qwen3-Next Thinking** spent its output allowance on reasoning: 24 of its 25 failures in the names check hit the limit or ended early, and the check took
  about ten times as long as Qwen 4's. Tier 2 was cancelled. The Instruct variant, which does not reason first, is a possible later candidate.
- **Mistral 5 Nano** got a fit test only: each Tier 2 case once. It passed 14 of the 16 cases it could run (C2 and E1 failed; it takes no images, so F was
  skipped). At 60 GB of real use it leaves no room under the 60 GB unload limit, so it had no full run.

**Measuring memory.** "Real use" is the drop in the Mac's available memory from before the model loaded. For a model that Ollama runs through llama-server, such as
Qwen3-Next, the weights are mapped from disk and `footprint` misses them (it showed 7.4 GB at 56 GB of real use).
With no model loaded, the lowest available memory was 101 GB during the test suites, and about 98 GB is the estimate with the build, tests and data pipeline
peaking together. That puts the realistic ceiling for a model at about 64-68 GB with 30 GB kept free. Metal's own limit is 107.5 GiB.

**Conditions.** Ollama 0.40.25, `num_ctx` 32768, scorer v5 (frozen before the round), agent and services at `4a54034`, data of 2026-12-10. The models ran one at a time on a
separate Ollama. Results: `~/ClaudeWorkspace/eval-results/round-20261223/` on the Mac Studio. Qwen3-Next and Mistral 5 Nano have been deleted from it; pull them again to re-run.

## Reproducing the battery

The original 30-case script was not preserved. [`evals/run_battery.py`](evals/run_battery.py) is a
reconstruction to the composition recorded above (plus the 6 real starter prompts), run in-process through the
real graph so any provider/model can be compared on identical cases without touching the admin panel or hitting
`/query`'s rate limit. It also records numbers in an answer that are neither a tool-result value nor a percent change,
difference or year span between figures the answer itself quotes (`ungrounded`); read the
answers too, since a misread real figure passes that check. Its results are not directly comparable to the
30/30 figures above.

To run the same cases through the deployed app's real Ask page (and so compare models as a user would meet them), see
[`evals/ui/`](evals/ui/README.md).

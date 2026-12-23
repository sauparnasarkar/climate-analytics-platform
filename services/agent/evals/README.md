# Tier 1 battery

`run_battery.py` is the regression check to run before a change to the agent goes live: 38 cases, all of which must pass. Its header says what each
case checks and how to run it. The harder ranking tier is in [`tier2/`](tier2/README.md), and the browser version in [`ui/`](ui/README.md).

## Run it on a local model

```
cd services/agent
export MCP_SERVER_URL=http://127.0.0.1:8765/mcp LLM_PROVIDER=ollama LOCAL_LLM_MODEL=qwen4-35b-a3b-ctx32k
ollama stop qwen4-35b-a3b-ctx32k   # start with no saved prompts
.venv/bin/python evals/run_battery.py results.json
```

One run is enough: the model grew from about 24 GB to 44 GB over the 37 cases on 2026-12-22, and its limit, saved prompts included, is about 64 GB. Stop a
run if the model reaches 64 GB, or if the Mac has less than 30 GB of memory available. Read the model's size with `footprint`, not `ollama ps`.

The growth is a bug in Ollama's MLX runner ([ollama#19891](https://github.com/ollama/ollama/issues/19891)): saved prompts are never cleared until the model is
unloaded. If a longer run gets near the limit, split it with a range such as `1-13` and run `ollama stop` between the parts. A pass is still all 38 cases.

**38 cases since 2026-12-23.** `nd1` asks for Kosovo's emissions, which the data does not have. It passes only when the answer is the agent's fixed text, with no chart or
table. Results before that date are out of 37.

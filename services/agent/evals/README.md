# Tier 1 battery

`run_battery.py` is the regression check to run before a change to the agent goes live: 37 cases, all of which must pass. Its header says what each
case checks and how to run it. The harder ranking tier is in [`tier2/`](tier2/README.md), and the browser version in [`ui/`](ui/README.md).

## Run it in three parts on a local model

```
cd services/agent
export MCP_SERVER_URL=http://127.0.0.1:8765/mcp LLM_PROVIDER=ollama LOCAL_LLM_MODEL=qwen4-35b-a3b-ctx32k
ok=yes
for part in 1-13 14-25 26-37; do
  .venv/bin/python evals/run_battery.py results-$part.json $part || ok=no
  ollama stop qwen4-35b-a3b-ctx32k
done
echo "all parts passed: $ok"
```

This works around a memory bug in Ollama's MLX runner ([ollama#19891](https://github.com/ollama/ollama/issues/19891)). Saved prompts are never cleared, so
the model grows with every question: from about 24 GB when loaded to 44 GB in one full run on 2026-12-22, which leaves only about half of a 128 GB Mac
free. Unloading the model clears it. The parts are the same 37 cases, and a pass is all 37.

Once the bug is fixed, one run without a range is enough again.

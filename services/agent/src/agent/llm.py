"""LLM provider seam.

`get_llm()` is the single place that constructs the chat model. Every graph-building function
in `graph.py` takes `llm` as an injectable argument defaulting to `get_llm()` -- this keeps the
node-routing/wiring tests (Step 2) free of a real `ANTHROPIC_API_KEY` requirement, matching
`services/mcp-server`'s own test suite, which needs no external credentials. A stub/fake LLM is
injected in those tests instead. Exactly one test (`tests/test_llm_smoke.py`) makes a real call,
and skips itself when `ANTHROPIC_API_KEY` is unset.

`LLM_PROVIDER` / `LOCAL_LLM_MODEL` only set the startup default (Claude Sonnet 5 unless
overridden). On the deployed Mac Mini instance the live provider/model is switched at runtime from
the admin panel (https://climate-analytics.syena.io/admin, SPEC.md §14), which calls `get_llm()`
with an explicit `provider=`/`model=` -- so the `ollama` branch below is a real deployment path,
not just a local experiment seam. `guardrail_router` is this agent's safety boundary for a public
unauthenticated endpoint; a local model misclassifying off-topic input into `data_query` there is
a real problem, so check a candidate model's off-topic classification (see
`OLLAMA_EVALUATION.md`) before making it the live choice. `langchain_openai` is a regular
(non-optional) dependency in `pyproject.toml`, but still imported lazily inside the `ollama`
branch as defense-in-depth: a venv where `pyproject.toml` changed but `pip install` hasn't been
rerun yet shouldn't break the default anthropic path, or any anthropic-path test, just by this
module being imported.

`DEFAULT_OLLAMA_MODEL` is `qwen4-35b-a3b-ctx32k`, one of the admin panel's allow-listed local
models (`settings.ALLOWED_CHOICES`), so an `ollama` provider with no `LOCAL_LLM_MODEL` set
resolves to a model this graph's tool-calling path was evaluated on. It was `llama3.1:8b`
until 2026-12-09, when that model was removed from the Mac Studio; the history of that earlier
choice follows. It was `llama3.1:8b`, not `qwen2.5-coder:7b` -- verified live against the
Mac Mini's real Ollama endpoint (2026-08-19): `qwen2.5-coder:7b`'s `bind_tools()` output doesn't
land in `AIMessage.tool_calls` at all, it comes back as plain text content, and on an off-topic
query it fabricated a call to a tool that was never in the bound tool list. `llama3.1:8b` produced
correct structured `tool_calls` for a real query, correctly abstained (no hallucinated tool) on an
off-topic one, and structured-output classification worked on both. `qwen2.5-coder:7b` stays
usable via `LOCAL_LLM_MODEL` override for whatever it's still good at, but it is not what
`agent_node`'s `bind_tools()` path needs. The deployed instance moved on from `llama3.1:8b` to a
custom `qwen2.5:14b-ctx8k` Ollama model tag (12288-context variant also evaluated) after a live
compound query genuinely stalled under `llama3.1:8b`'s default 4096-token context -- see
`ollama create`'s `num_ctx` parameter, not something this module controls.

`timeout=150` on the Ollama branch bounds a single LLM call, not a full multi-call turn --
`agent_node`/`guardrail_router`/`ui_selection_node`/`compose_response_node` each make their own
separate call, so one query can chain several. Sized off a real 30-case timed battery against
`qwen2.5:14b-ctx12k` (2026-08-19): the slowest *full* multi-call query took 247.9s total, meaning
no single call within it could have taken longer than that -- 150s leaves comfortable headroom
above realistic single-call latency while still turning a genuine stall (like the one that
motivated this: a request sat at ~0.2% CPU for 4+ minutes with zero progress before `llama-server`
was manually killed) into a bounded, known failure instead of an indefinite hang. Not applied to
the Anthropic path -- no comparable stall has been observed there, and this is deliberately
scoped to the problem that was actually seen.

`max_retries=0` on the Ollama branch -- `ChatOpenAI`'s default (`max_retries=2` upstream, this
module previously passed `1`) silently doubles the effective bound the paragraph above just
argued for: a genuine stall isn't a transient network blip, it's the request still sitting in
Ollama's single inference slot (`OLLAMA_EVALUATION.md`) when the client gives up and retries --
the retry queues behind the still-stuck original and stalls too. Reproduced live 2026-08-20: a
real "which countries increased/decreased emissions" query hit exactly this, `agent_node`
reporting `status=error elapsed=300.546s` (2x `OLLAMA_REQUEST_TIMEOUT_SECONDS`, one
`Retrying request` log line from the `openai` SDK in between) instead of the documented ~150s
bound. A retry only helps for a transient connection-level failure, which is far less likely on
this loopback (`127.0.0.1`) connection than on a real remote API -- not worth doubling every
genuine stall's wall-clock cost to hedge against. Not applied to the Anthropic path, which keeps
its client default.
"""

import os

from langchain_anthropic import ChatAnthropic
from langchain_core.language_models.chat_models import BaseChatModel

DEFAULT_MODEL = "claude-sonnet-5"
DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434/v1"
DEFAULT_OLLAMA_MODEL = "qwen4-35b-a3b-ctx32k"
OLLAMA_REQUEST_TIMEOUT_SECONDS = 150
# The most one call may write, thinking included. The longest of about 1,880 calls on 2026-12-22 was 2,975 tokens; five more never stopped and ran into the
# timeout above. At this length a runaway ends in about 40 seconds, as a finish_reason of "length" that graph.py handles (SPEC.md §15.19).
OLLAMA_MAX_OUTPUT_TOKENS = 4096
# Model-name prefix -> the reasoning efforts that model actually distinguishes (measured on the
# Mac Studio, 2026-12-20: completion tokens per level). Adding a model is one row plus a test.
# gpt-oss has three levels: "none" ran as "low" and "xhigh" as "high", so neither is accepted.
REASONING_EFFORTS = {
    "muse-glimmer": ("low", "medium", "high", "xhigh"),
    "qwen4": ("none", "low", "medium", "high", "xhigh"),
    "gpt-oss": ("low", "medium", "high"),
}


def get_llm(model: str | None = None, *, provider: str | None = None) -> BaseChatModel:
    """`provider` is an additive override for the admin-panel settings path (SPEC.md §14) --
    called with no arguments this is byte-for-byte the same as before that feature existed.
    Deliberately still env-var-only otherwise: the settings-store lookup lives in the admin
    code path, never here, so this stays free of any dependency on machine-local state and the
    existing test/hermeticity contract (module docstring above) is unaffected.
    """
    provider = (provider or os.environ.get("LLM_PROVIDER", "anthropic")).lower()

    if provider == "ollama":
        from langchain_openai import ChatOpenAI

        resolved = model or os.environ.get("LOCAL_LLM_MODEL", DEFAULT_OLLAMA_MODEL)
        extra = {}
        # Opt-in reasoning effort, sent as `reasoning_effort` on Ollama's /v1 endpoint. Only for the
        # model families in REASONING_EFFORTS, each checked against its own levels: Ollama accepts
        # any string for any model without error (a typo just runs at the default), so an
        # unchecked value would mislabel a sweep. Unset (the default, and in the deployed service)
        # sends nothing, so every model keeps the request it always had.
        effort = os.environ.get("LOCAL_LLM_REASONING_EFFORT", "").strip().lower()
        levels = next((v for prefix, v in REASONING_EFFORTS.items() if resolved.startswith(prefix)), None)
        if effort and levels is not None:
            if effort not in levels:
                raise ValueError(
                    f"Unknown LOCAL_LLM_REASONING_EFFORT {effort!r} for {resolved!r} -- expected one of {', '.join(levels)}"
                )
            extra["reasoning_effort"] = effort

        return ChatOpenAI(
            base_url=os.environ.get("LOCAL_LLM_URL", DEFAULT_OLLAMA_URL),
            api_key=os.environ.get("LOCAL_LLM_API_KEY", "ollama"),
            model=resolved,
            temperature=0.0,
            max_retries=0,
            timeout=OLLAMA_REQUEST_TIMEOUT_SECONDS,
            max_tokens=OLLAMA_MAX_OUTPUT_TOKENS,
            **extra,
        )

    if provider != "anthropic":
        raise ValueError(f"Unknown LLM_PROVIDER {provider!r} -- expected 'anthropic' or 'ollama'")

    return ChatAnthropic(model=model or os.environ.get("AGENT_LLM_MODEL", DEFAULT_MODEL))

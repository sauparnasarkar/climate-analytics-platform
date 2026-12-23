"""LangGraph node catalog -- SPEC.md §8.

Every LLM-backed node takes `llm` as an injectable argument (via `functools.partial` at graph-
build time) rather than calling `get_llm()` itself, so graph-routing tests can inject a stub and
never require a real `ANTHROPIC_API_KEY` -- see `llm.py`'s module docstring.

Turn-reset fields (SPEC.md §7/§8: "tool_calls/tool_call_count reset at the start of every turn,
before guardrail_router runs") are reset by `guardrail_router_node` itself, since it's the graph's
entry point and the only node guaranteed to run exactly once per turn before anything else. This
matters specifically because of how state persists across turns: `build_graph`'s checkpointer
keeps `AgentState` alive across separate `.invoke()` calls on the same `thread_id`, and invoking
with a *partial* update dict (e.g. `{"current_query": "..."}"`, not a fresh `AgentState(...)`)
is what makes that persistence actually work -- passing a full fresh model instance overwrites
every field, including `tool_cache`, which SPEC.md §7 requires to survive across turns. See
`tests/test_graph.py`'s persistence test for the empirical proof of both halves of this.

Progress events (SPEC.md §5) are read from `graph.astream(..., stream_mode="updates")`, not a
callback baked into `tools_node` at build time -- a callback bound once at graph-construction
time would have every concurrent request's progress interleave into whichever caller's queue
was bound first, since Step 3's server builds and reuses one graph across all requests. Each
`ToolCallRecord` already carries its own `progress_label`, so the `tools` node's per-superstep
update dict is enough on its own; `server.py` does the diffing against what it's already
streamed. This does mean a label surfaces after that tool call finishes, not before it starts
(`stream_mode="updates"` emits post-node) -- acceptable per SPEC.md §5's own "running estimate"
framing, and far simpler than `astream_events`' pre-execution `on_tool_start` hook.
"""

from __future__ import annotations

import functools
import json
import logging
import re
import time
from typing import Any, Literal

from langchain_core.exceptions import OutputParserException
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool
from langchain_core.utils.function_calling import convert_to_openai_tool
from langchain_openai import ChatOpenAI
from openai import LengthFinishReasonError
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import END, StateGraph
from langgraph.graph.state import CompiledStateGraph
from pydantic import BaseModel, ValidationError, field_validator

from .blocs import CountryScopes, bloc_prompt, label_members, look_up, member_notes, named_blocs, needs_several_calls, same_lookup_once, whole_links, widen_calls
from .cache import cache_key
from .caveats import mandatory_notes
from .demand import count, loggable_error, rejected_names, unrecognised_groups
from .follow_up_prompts import follow_up_prompts
from .follow_ups import follow_up_links
from .kpis import build_kpis, scenario_lead
from .data_years import LatestYear, last_year_note, year_prompt
from .llm import get_llm
from .regions import allowed_countries, classification_note, countries_in, keep_region, label_cut, region_fallback, region_label
from .mcp_client import get_mcp_tools
from .payload_cap import cap_for_model, compact_json
from .prompt_limit import estimate_tokens, fit_messages, fit_payload, message_tokens, schema_tokens
from .places import not_covered, not_covered_text, other_errors, with_not_covered, without_places, without_status
from .progress_labels import progress_label
from .prompts import (
    AGENT_SYSTEM_PROMPT,
    COMPOSE_RESPONSE_SYSTEM_PROMPT,
    GENERAL_CLIMATE_SYSTEM_PROMPT,
    GUARDRAIL_SYSTEM_PROMPT,
    OFF_TOPIC_RESPONSE,
    OPINION_SYSTEM_PROMPT,
    UI_SELECTION_COUNTRY_PROFILE_PROMPT,
)
from .spelling import for_model, for_reader, messages_for_model, reply_for_reader
from .state import AgentState, ToolCallRecord, WidgetSpec
from .assumptions import assumption_notes, named_regions, region_note
from .tool_errors import is_crash, triage_failures
from .ui_selection import build_country_profile_widgets, build_widget, historical_chart_covers, is_error_result

logger = logging.getLogger(__name__)

MAX_TOOL_CALLS_PER_TURN = 6  # SPEC.md §10 -- generous headroom, tune after real usage


def _model_name(llm: Any) -> str:
    # `.model` first, not `.model_name` -- ChatAnthropic only has `.model`; ChatOpenAI has both
    # (confirmed empirically), so checking `.model` first works uniformly across both providers.
    return getattr(llm, "model", None) or getattr(llm, "model_name", None) or type(llm).__name__


def _timed_node(name: str, fn, *, model: str | None = None):
    # Wraps an already-`functools.partial`-bound node callable (LangGraph invokes nodes with just
    # `state`), so this only ever needs to accept `state` itself -- node functions and their own
    # direct-call unit tests stay untouched. Logs one line per node execution; see tracing.py's
    # module docstring for how `trace_id` reaches this line with no code here referencing it.
    async def _wrapper(state):
        start = time.monotonic()
        status = "ok"
        try:
            return await fn(state)
        except Exception:
            status = "error"
            raise
        finally:
            logger.info("node=%s model=%s status=%s elapsed=%.3fs", name, model or "-", status, time.monotonic() - start)

    return _wrapper


class _Classification(BaseModel):
    classification: Literal["off_topic", "opinion", "general_climate", "data_query"]


class _OpinionOutput(BaseModel):
    response_text: str
    suggested_prompts: list[str]

    @field_validator("suggested_prompts", mode="before")
    @classmethod
    def _coerce_single_reframe_to_list(cls, v: object) -> object:
        # Confirmed live in production (SPEC.md "Corrections applied" #31): grounding
        # suggested_prompts in the real tool catalog can narrow the model down to a
        # single good reframe, and it sometimes returns that as a bare string instead of a
        # one-element list -- a schema technicality, not a content problem, but one that
        # previously crashed the entire turn (ValidationError -> the generic client-facing
        # "Something went wrong" message, worse than the original ungrounded-suggestion issue
        # this was fixing). Tolerate the shape rather than failing on it.
        return [v] if isinstance(v, str) else v


# Shown only when an opinion reply fails to parse AND carries no usable text -- not a normal path.
OPINION_FALLBACK_TEXT = (
    "I can't take a side on that, but I can show you what the data says. "
    "Try asking how emissions have changed over time, or how countries compare."
)


class _CountryProfileSelection(BaseModel):
    include_chart: bool


class _ComposedResponse(BaseModel):
    response_text: str


def _reset_turn_fields() -> dict[str, Any]:
    return {
        "tool_calls": [],
        "tool_call_count": 0,
        "widgets": [],
        "scope_notes": [],
        "suggested_prompts": [],
        "follow_up_links": [],
        "follow_up_prompts": [],
        "kpis": [],
        "response_text": "",
        "output_cap_hit": False,
    }


async def guardrail_router_node(state: AgentState, *, llm: BaseChatModel) -> dict[str, Any]:
    classifier = llm.with_structured_output(_Classification)
    system_message = SystemMessage(content=GUARDRAIL_SYSTEM_PROMPT)
    result = await classifier.ainvoke(
        [
            system_message,
            *fit_messages(
                messages_for_model([*state.messages, HumanMessage(content=state.current_query)]),
                reserved=message_tokens(system_message) + schema_tokens(_Classification),
            ),
        ]
    )
    count("group", unrecognised_groups(state.current_query))  # SPEC.md §15.23; here because every question passes once
    return {
        **_reset_turn_fields(),
        "classification": result.classification,
        "messages": [HumanMessage(content=state.current_query)],
    }


def route_after_guardrail(state: AgentState) -> Literal["off_topic", "opinion", "general_climate", "agent"]:
    if state.classification == "data_query":
        return "agent"
    return state.classification  # "off_topic" | "opinion" | "general_climate"


async def off_topic_node(state: AgentState) -> dict[str, Any]:
    return {"response_text": OFF_TOPIC_RESPONSE}


def _capability_summary(mcp_tools: list[BaseTool]) -> str:
    """First paragraph of each tool's own docstring, whitespace-collapsed to one line -- every
    tool docstring in services/mcp-server leads with a plain-language summary sentence(s) before
    the IMPORTANT/edge-case detail paragraphs meant for the tool-calling model, not for grounding
    a reframe suggestion (SPEC.md "Corrections applied" #28 already stops user-facing text from
    referencing tool names directly -- this only ever surfaces what each tool is *for*, never its
    name)."""
    lines = []
    for t in mcp_tools:
        first_paragraph = t.description.strip().split("\n\n")[0]
        lines.append(f"- {' '.join(first_paragraph.split())}")
    return "\n".join(lines)


async def opinion_node(state: AgentState, *, llm: BaseChatModel, mcp_tools: list[BaseTool]) -> dict[str, Any]:
    # SPEC.md "Corrections applied" #29: opinion_node used to have zero grounding in the real
    # tool catalog, so its reframe suggestions were plausible-sounding guesses about what a
    # climate-emissions dataset "should" support, not what this one actually does -- confirmed
    # live (suggested a sector-level breakdown reframe when the dataset only tracks gas type).
    structured = llm.with_structured_output(_OpinionOutput)
    system_prompt = OPINION_SYSTEM_PROMPT
    if mcp_tools:
        system_prompt = f"{OPINION_SYSTEM_PROMPT}\n\nCapability summary:\n{_capability_summary(mcp_tools)}"
    system_message = SystemMessage(content=system_prompt)
    try:
        result = await structured.ainvoke(
            [
                system_message,
                *fit_messages(
                    messages_for_model([HumanMessage(content=state.current_query)]),
                    reserved=message_tokens(system_message) + schema_tokens(_OpinionOutput),
                ),
            ]
        )
    except LengthFinishReasonError:
        logger.warning("opinion_node: output limit reached; using the fixed reply")
        return {"response_text": OPINION_FALLBACK_TEXT, "suggested_prompts": [], "output_cap_hit": True}
    except (ValidationError, OutputParserException) as exc:
        # The model answered in plain text instead of the schema. Seen on gpt-oss:120b: 4 of 9 runs of three opinion
        # prompts with the real tool catalog in the prompt (2 of 10 opinion-type cases in the 2026-11-04 battery), e.g.
        # "Do you think carbon taxes are fair?". The failure is raised inside the model call (ChatOpenAI parses the
        # schema itself), so `include_raw=True` cannot catch it; the exception carries the model's text instead. That
        # prose is already a valid opinion-style answer, so use it -- and a trailing "Suggested prompts" list, which these models write unprompted, is lifted back into the real field.
        text, prompts = _split_suggested_prompts(for_reader(_unparsed_text(exc)) or OPINION_FALLBACK_TEXT)
        logger.warning("opinion_node: model did not return the structured schema; using its plain-text reply (%d chars)", len(text))
        return {"response_text": without_status(text), "suggested_prompts": [p for p in prompts if without_status(p) == p]}
    return {"response_text": without_status(for_reader(result.response_text)), "suggested_prompts": [p for p in map(for_reader, result.suggested_prompts) if without_status(p) == p]}


_SUGGESTED_HEADING = re.compile(r"^\s*(?:#+\s*)?\**\s*suggested prompts\s*:?\s*\**\s*:?\s*$", re.IGNORECASE)
_LIST_ITEM = re.compile(r"^\s*(?:\d+[.)]|[-*\u2022])\s+(.+?)\s*$")


def _split_suggested_prompts(text: str) -> tuple[str, list[str]]:
    """Splits a plain-text opinion reply into (answer, reframe prompts) when it ends in a "Suggested prompts" list;
    anything else comes back unchanged with no prompts."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if not _SUGGESTED_HEADING.match(line):
            continue
        prompts = []
        for item in lines[i + 1 :]:
            m = _LIST_ITEM.match(item)
            if m:
                prompts.append(m.group(1).strip().strip("\u201c\u201d\"'").strip())
        body = "\n".join(lines[:i]).strip()
        return (body, prompts) if body and prompts else (text, [])
    return text, []


def _unparsed_text(exc: ValidationError | OutputParserException) -> str:
    """The model's own text out of a structured-output parse failure; "" if it is not a plain string."""
    if isinstance(exc, OutputParserException):
        raw = exc.llm_output
    else:
        errors = exc.errors()
        raw = errors[0].get("input") if errors else None
    return raw.strip() if isinstance(raw, str) else ""


async def general_climate_node(state: AgentState, *, llm: BaseChatModel) -> dict[str, Any]:
    system_message = SystemMessage(content=GENERAL_CLIMATE_SYSTEM_PROMPT)
    messages = [
        system_message,
        *fit_messages(messages_for_model(state.messages), reserved=message_tokens(system_message)),
    ]
    response = reply_for_reader(await llm.ainvoke(messages))
    content = response.content
    # Same unwrap ui_selection_node already does (see _text_from_content_blocks) -- missing here
    # meant AgentState's plain-str response_text field rejected Claude Sonnet 5's real content
    # shape, since Sonnet 5 runs adaptive thinking by default and returns a list of content
    # blocks (a 'thinking' block plus a 'text' block) rather than a plain string whenever thinking
    # isn't explicitly configured off. Reproduced live 2026-08-24: a general_climate_node response
    # crashed finalize with a pydantic ValidationError on response_text.
    text = _text_from_content_blocks(content) if isinstance(content, list) else content
    if _cut_short(response):
        text = _whole_sentences(text or "") or CUT_SHORT_TEXT
    text = without_status(text or "(no response text)")
    widget = WidgetSpec(intent="text", title="Climate context", source_tool_call="general_climate", props={"text": text})
    return {"response_text": text, "widgets": [widget], "output_cap_hit": _cut_short(response)}


CUT_SHORT_TEXT = "I couldn't finish working that one out. Please try asking it another way, for example by naming the countries or years you want."
CUT_SHORT_NOTE = "Working this out took too long and was stopped early, so the answer may not cover the whole question."
SUMMARY_CUT_SHORT_TEXT = "The written summary couldn't be finished. The figures are shown below."


def _cut_short(message: Any) -> bool:
    """The model hit its output limit (`llm.OLLAMA_MAX_OUTPUT_TOKENS`): what it wrote is unfinished, or all of it was thinking and there is no text at all."""
    return (getattr(message, "response_metadata", None) or {}).get("finish_reason") == "length"


def _whole_sentences(text: str) -> str:
    """`text` up to its last finished sentence; "" if it has none."""
    ends = [m.end() for m in re.finditer(r"[.!?](?=\s|$)", text)]
    return text[: ends[-1]].strip() if ends else ""


async def agent_node(state: AgentState, *, llm: BaseChatModel, mcp_tools: list[BaseTool], latest_year: LatestYear | None = None, scopes: CountryScopes | None = None) -> dict[str, Any]:
    bound = llm.bind_tools(mcp_tools)
    # cache_control on the system block caches AGENT_SYSTEM_PROMPT *and* the ~13 MCP tool
    # schemas bound above -- Anthropic's render order is tools -> system -> messages, so one
    # breakpoint here covers both. This is the one call site worth marking: it repeats
    # identically on every agent<->tools loop iteration within a turn (up to
    # MAX_TOOL_CALLS_PER_TURN) and across every user's query, and the tool-schema payload alone
    # measures ~12.5K characters (~3K+ tokens) against the real deployed services/mcp-server --
    # comfortably over Sonnet's 1024-token cache-eligibility floor. The other five LLM nodes
    # each carry a single-shot prompt under that floor; marking them would only add the
    # cache-write premium with no read-side payoff, so this is deliberately not applied there.
    # ChatAnthropic's own top-level `cache_control` kwarg only auto-hoists onto the last
    # eligible block for non-direct transports (e.g. Bedrock) -- confirmed by reading
    # langchain_anthropic's source directly, not assumed -- so the direct API this service uses
    # needs the block-level form below instead.
    # `cache_control` is an Anthropic-only content-block key. Gated on the actual injected `llm`
    # (isinstance check), not the `LLM_PROVIDER` env var -- graph-building functions take `llm` as
    # an argument precisely so it can be swapped independently of env vars (e.g. a caller could
    # inject ChatOpenAI directly without setting LLM_PROVIDER), so the env var isn't authoritative
    # over what was actually passed in. ScriptedChatModel (the fake used in tests) isn't a
    # ChatOpenAI instance, so the unit test pinning this block's presence still exercises it.
    year = await latest_year.get() if latest_year else None
    blocs = named_blocs(state.current_query)
    prompt = AGENT_SYSTEM_PROMPT + (year_prompt(year) if year else "") + (bloc_prompt(blocs) if blocs else "")
    if isinstance(llm, ChatOpenAI):
        system_message = SystemMessage(content=prompt)
    else:
        system_message = SystemMessage(
            content=[{"type": "text", "text": prompt, "cache_control": {"type": "ephemeral"}}]
        )
    reserved = message_tokens(system_message) + sum(
        estimate_tokens(compact_json(convert_to_openai_tool(t))) + 8 for t in mcp_tools
    )
    messages = [system_message, *fit_messages(messages_for_model(state.messages), reserved=reserved)]
    ai_message: AIMessage = await bound.ainvoke(messages)
    if _cut_short(ai_message):  # the same question often finishes normally the next time
        logger.warning("agent_node: output limit reached; trying once more")
        ai_message = await bound.ainvoke(messages)
    if _cut_short(ai_message):
        # Twice. Its text and any tool call in it are unfinished, so neither is used: the answer is written from what this turn has already looked up, if anything.
        logger.warning("agent_node: output limit reached again; ending the turn")
        return {"messages": [AIMessage(content=CUT_SHORT_TEXT)], "scope_notes": [*state.scope_notes, CUT_SHORT_NOTE] if state.tool_calls else state.scope_notes, "output_cap_hit": True}
    if usage := getattr(ai_message, "usage_metadata", None):
        estimate = reserved + sum(message_tokens(m) for m in messages[1:])
        logger.info("prompt_tokens node=agent actual=%s estimate=%d", usage.get("input_tokens"), estimate)
    ai_message = reply_for_reader(ai_message)
    if blocs:  # SPEC.md §15.21: every member is looked up, whichever the model asked for
        ai_message = widen_calls(ai_message, state.current_query, state.tool_calls, await scopes.get() if scopes else None, {t.name for t in mcp_tools})
    return {"messages": [ai_message]}


def route_after_agent(state: AgentState) -> Literal["tools", "call_cap_notice", "ui_selection"]:
    last = state.messages[-1]
    pending = getattr(last, "tool_calls", None)
    if not pending:
        return "ui_selection"
    if state.tool_call_count >= MAX_TOOL_CALLS_PER_TURN:
        return "call_cap_notice"
    return "tools"


async def call_cap_notice_node(state: AgentState) -> dict[str, Any]:
    # A dedicated node, not a write inside route_after_agent -- conditional-edge functions only
    # supply a route, they don't produce channel updates; a state write there is silently
    # discarded. Only reachable when the agent still wanted to call a tool but was blocked, so
    # this never misfires on a turn that finished naturally exactly at the cap.
    note = f"Stopped after {MAX_TOOL_CALLS_PER_TURN} tool calls – this response may be based on partial data."
    return {"scope_notes": [*state.scope_notes, note]}


def _text_from_content_blocks(blocks: list) -> str | None:
    # A real MCP tool's ToolMessage.content arrives as a list of LangChain content blocks
    # (langchain_mcp_adapters' conversion from the MCP wire protocol's CallToolResult), not a
    # plain string -- confirmed against a real services/mcp-server subprocess in
    # tests/test_graph.py's test_data_query_against_real_mcp_server, which a locally-built fake
    # StructuredTool (plain-string content) doesn't reproduce. Joins every text block's `text`;
    # returns None if there are no text blocks (e.g. an image-only result), so the caller can
    # fall back to passing the raw block list through untouched.
    texts = [block.get("text") for block in blocks if isinstance(block, dict) and block.get("type") == "text" and "text" in block]
    return "".join(texts) if texts else None


def _tool_result_from_message(message: ToolMessage) -> Any:
    content = message.content
    if isinstance(content, list):
        text = _text_from_content_blocks(content)
        content = text if text is not None else content
    if message.status == "error":
        return {"error": content}
    if isinstance(content, str):
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            return content
    return content


async def _several_calls(call: dict[str, Any], tools_by_name: dict[str, BaseTool]) -> ToolMessage:
    """A lookup for more countries than its tool takes (SPEC.md §15.21), as the one reply to the model's one call."""

    async def run(name: str, args: dict) -> Any:
        if name not in tools_by_name:
            return {"error": f"Unknown tool: {name}"}
        return _tool_result_from_message(await tools_by_name[name].ainvoke({"name": name, "args": args, "id": call["id"], "type": "tool_call"}))

    result = await look_up(call["name"], call["args"], run)
    failed = is_error_result(result) or not isinstance(result, dict)
    content = str(result["error"] if is_error_result(result) else result) if failed else json.dumps(result)
    return ToolMessage(content=content, tool_call_id=call["id"], name=call["name"], status="error" if failed else "success")


async def tools_node(
    state: AgentState,
    *,
    mcp_tools: list[BaseTool],
) -> dict[str, Any]:
    tools_by_name = {tool.name: tool for tool in mcp_tools}
    last = state.messages[-1]
    pending_calls = getattr(last, "tool_calls", None) or []

    tool_calls = list(state.tool_calls)
    tool_cache = dict(state.tool_cache)
    tool_call_count = state.tool_call_count
    new_messages: list[ToolMessage] = []

    for call in pending_calls:
        # Every tool_use block needs a matching tool_result in the same turn, cap-exhausted or
        # not -- Anthropic 400s the next agent turn otherwise. So a skipped call still gets a
        # (error-status) ToolMessage, it just isn't executed and doesn't consume more budget.
        if tool_call_count >= MAX_TOOL_CALLS_PER_TURN:
            new_messages.append(
                ToolMessage(
                    content="Skipped -- this turn's tool-call budget is exhausted.",
                    tool_call_id=call["id"],
                    status="error",
                )
            )
            continue

        key = cache_key(call["name"], call["args"])
        if key in tool_cache:
            # Note: the record kept here retains its original progress_label (not re-prefixed
            # "Reusing: ..." per SPEC.md §9's pseudocode) -- server.py's SSE progress stream reads
            # labels straight off ToolCallRecord via astream(stream_mode="updates"), with no live
            # callback to decorate per-instance (see this module's docstring). A cache hit's
            # progress event is therefore indistinguishable from a fresh fetch's; the functional
            # guarantee (no re-fetch, still counts toward the §10 cap) is unaffected.
            record = tool_cache[key]
            is_error = isinstance(record.result, dict) and "error" in record.result
            # The model sees the capped view (payload_cap.py); the record keeps the full result.
            content = record.result["error"] if is_error else compact_json(cap_for_model(call["name"], record.result, state.current_query)[0])
            new_messages.append(
                ToolMessage(content=content, tool_call_id=call["id"], status="error" if is_error else "success")
            )
            logger.info(
                "tool_call name=%s cache=hit status=%s elapsed=0.000s",
                call["name"],
                "error" if is_error else "success",
            )
        else:
            tool = tools_by_name.get(call["name"])
            label = progress_label(call["name"], call["args"])
            if tool is None:
                error_text = f"Unknown tool: {call['name']}"
                logger.warning("tools_node: the model called a tool that does not exist")  # its name is the model's own text
                record = ToolCallRecord(
                    tool_name=call["name"], args=call["args"], result={"error": error_text}, progress_label=label
                )
                new_messages.append(ToolMessage(content=error_text, tool_call_id=call["id"], status="error"))
            else:
                start = time.monotonic()
                if needs_several_calls(call["name"], call["args"]):
                    tool_message = await _several_calls(call, tools_by_name)
                else:
                    tool_message = await tool.ainvoke(call)
                elapsed = time.monotonic() - start
                result = _tool_result_from_message(tool_message)
                status = "error" if is_error_result(result) else "success"
                if status == "error":
                    logger.warning("tools_node: %s failed: %s", call["name"], loggable_error(result.get("error"), call["args"]))
                logger.info("tool_call name=%s cache=miss status=%s elapsed=%.3fs", call["name"], status, elapsed)
                record = ToolCallRecord(tool_name=call["name"], args=call["args"], result=result, progress_label=label)
                # SPEC.md §15.4: `record.result` stays full (widget source, thread cache); the model
                # is handed a capped copy when the tool's payload has anything it can't use. Always written as
                # compact JSON, whatever layout the server used.
                model_view, _ = cap_for_model(call["name"], result, state.current_query)
                if status == "success" and isinstance(model_view, (dict, list)):
                    tool_message = ToolMessage(
                        content=compact_json(model_view),
                        tool_call_id=call["id"],
                        status=tool_message.status,
                        name=tool_message.name,
                    )
                new_messages.append(tool_message)
            tool_cache[key] = record

        tool_calls.append(record)
        tool_call_count += 1

    return {
        "tool_calls": tool_calls,
        "tool_cache": tool_cache,
        "tool_call_count": tool_call_count,
        "messages": new_messages,
    }


def _own_answer(state: AgentState) -> str | None:
    """The agent step's own closing text, when that is the answer: the turn called no tool, or only read the list of countries. The answer step sees
    neither that list nor why nothing else was looked up, so for "Kosovo" it offered to try another year."""
    if any(r.tool_name != "list_countries" or is_error_result(r.result) for r in state.tool_calls):
        return None
    last = state.messages[-1] if state.messages else None
    if state.tool_calls and (not isinstance(last, AIMessage) or last.tool_calls):
        return None
    content = getattr(last, "content", "")
    text = (_text_from_content_blocks(content) if isinstance(content, list) else content) or ""
    return text or (None if state.tool_calls else "(no response text)")


async def ui_selection_node(state: AgentState, *, llm: BaseChatModel, latest_year: LatestYear | None = None) -> dict[str, Any]:
    widgets: list[WidgetSpec] = []
    count("rejected", rejected_names(state.tool_calls))
    # SPEC.md §15.18: a question about a region is answered with that region's countries only. `records` is what everything the reader sees is built from.
    regions = named_regions(state.current_query)
    # SPEC.md §15.20: when it names a place the dataset doesn't have, only the others it names are shown: no other country stands in for that place.
    missing = not_covered(state.current_query, state.tool_calls)
    asked = without_places(state.current_query)
    allowed = allowed_countries(regions, asked)
    blocs = named_blocs(state.current_query)
    calls = same_lookup_once(state.tool_calls, cache_key) if blocs else state.tool_calls
    kept = keep_region(calls, allowed, asked) if allowed and (regions or missing) else [] if missing else [(r, False) for r in calls]
    records = [r for r, _ in kept]
    originals = {id(r): next(o for o in state.tool_calls if o.tool_name == r.tool_name and o.args == r.args) for r, was_cut in kept if was_cut}
    for record in records:
        if is_error_result(record.result):
            continue  # no widget from a failed call, and no point spending an LLM call on it
        if record.tool_name == "get_country_profile":
            if historical_chart_covers(record, records):
                # A historical chart for this country is already in the turn: the profile contributes
                # its KPI card only, and the "chart or card?" LLM judgment call is not needed.
                widgets.extend(build_country_profile_widgets(record, include_chart=False))
                continue
            structured = llm.with_structured_output(_CountryProfileSelection)
            start = time.monotonic()
            system_message = SystemMessage(content=UI_SELECTION_COUNTRY_PROFILE_PROMPT)
            try:
                selection = await structured.ainvoke(
                    [
                        system_message,
                        *fit_messages(
                            messages_for_model([HumanMessage(content=state.current_query)]),
                            reserved=message_tokens(system_message) + schema_tokens(_CountryProfileSelection),
                        ),
                    ]
                )
                include_chart = selection.include_chart
            except LengthFinishReasonError:
                logger.warning("ui_selection_node: output limit reached; showing the card only")
                include_chart = False
            logger.info("llm_call node=ui_selection elapsed=%.3fs", time.monotonic() - start)
            widgets.extend(build_country_profile_widgets(record, include_chart=include_chart))
        else:
            widget = build_widget(record, state.current_query)
            if widget is not None:
                if id(record) in originals:
                    label_cut(widget, record, originals[id(record)], region_label(regions, asked))
                elif blocs:
                    label_members(widget, record, state.current_query)
                widgets.append(widget)

    scope_notes = state.scope_notes
    # Only failures with no reason to give: the rest reach compose_response_node as `tool_errors` (SPEC.md §15.17), and a note saying the
    # service failed, or that data couldn't be retrieved, would contradict "Kosovo is not in this dataset".
    _, failed_records = triage_failures(state.tool_calls)
    # Distinguishes "every tool call this turn failed" (a real backend/network problem) from
    # "tools succeeded but nothing matched a widget" -- without this, compose_response_node sees
    # an empty widgets list either way and invents a generic "try rephrasing" apology even when
    # the actual cause was a transient failure, not an ambiguous query.
    if state.tool_calls and len(failed_records) == len(state.tool_calls) and all(is_crash(record) for record in failed_records):
        note = "The underlying data service didn't return results for this query – this looks like a transient failure, not a problem with the question itself."
        logger.warning("ui_selection_node: all %d tool call(s) this turn failed", len(state.tool_calls))
        scope_notes = [*scope_notes, note]
    elif failed_records:
        # Some (not all) calls failed this turn. compose_response_node only ever sees widgets
        # (built from successful calls only) and scope_notes -- a failed call otherwise leaves
        # zero trace anywhere in its payload, so without this note it has no way to know part of
        # the answer is missing and will narrate confidently from only the data it did get. This
        # is a distinctly-worded note (not "transient failure", reserved for the all-failed case
        # above) so it doesn't trip test_partial_tool_failure_does_not_trigger_transient_failure_note.
        # scope_notes reaches the client verbatim (server.py streams it, rendered as an
        # InlineAlert) -- AGENT_SYSTEM_PROMPT explicitly forbids ever naming a tool/function to
        # the user, and list_countries in particular is internal-only and must never surface at
        # all. Uses each record's own progress_label (already the plain-language description
        # tools_node computed, e.g. "Fetching China's emissions profile") instead of tool_name;
        # the raw tool name stays confined to the log line below.
        failed_descriptions = sorted({record.progress_label for record in failed_records})
        note = f"Some of the data needed to fully answer this couldn't be retrieved ({', '.join(failed_descriptions)}) – this response may be based on partial data."
        logger.warning(
            "ui_selection_node: %d of %d tool call(s) this turn failed (%s)",
            len(failed_records),
            len(state.tool_calls),
            ", ".join(sorted({record.tool_name for record in failed_records})),
        )
        scope_notes = [*scope_notes, note]

    # When the deterministic scenario lead already carries the pipeline's reading note, tell the frontend
    # (SPEC.md §15.11): the embedded scenario section would otherwise print the same paragraph a second time
    # as its own "Reading note" panel. Flagged on the widget's summary, only when the note really is in the lead.
    lead = scenario_lead(state.tool_calls, state.current_query)
    # The first scenario call may have failed and been retried successfully; scenario_lead uses the successful result, so the note
    # is taken from a call that actually carries one (an error result has none), not simply the first scenario call.
    reading_note = next(
        (
            r.result["reading_note"]
            for r in state.tool_calls
            if r.tool_name == "get_scenario_temperature"
            and isinstance(r.result, dict)
            and isinstance(r.result.get("reading_note"), str)
            and r.result["reading_note"]
        ),
        None,
    )
    if lead and isinstance(reading_note, str) and reading_note and reading_note in lead:
        for widget in widgets:
            if widget.source_tool_call.startswith("get_scenario_temperature") and widget.summary is not None:
                widget.summary = {**widget.summary, "lead_includes_reading_note": True}

    # SPEC.md §15.3 rule 1: deterministic climate-context statements, appended after the failure
    # notes so the order reads "what went wrong" then "how to read what came back".
    scope_notes = [*scope_notes, *(n for n in mandatory_notes(state.tool_calls, state.current_query) if n not in scope_notes)]

    # SPEC.md §15.18: which country an ambiguous name ("Korea") was taken to mean. First, since the figures depend on it.
    own_answer = _own_answer(state)
    said = [m.content for m in state.messages if isinstance(m, HumanMessage) and isinstance(m.content, str)]
    region = region_note(state.current_query)
    years = last_year_note(state.current_query, await latest_year.get() if latest_year else None, state.tool_calls)
    scope_notes = [*assumption_notes(state.tool_calls, state.current_query, said, own_answer or ""), *(n for n in (region, classification_note(regions), *member_notes(state.current_query, records), years) if n), *scope_notes]

    links = follow_up_links(records, state.current_query)
    result: dict[str, Any] = {
        "widgets": widgets,
        "scope_notes": scope_notes,
        "follow_up_links": whole_links(links, records) if blocs else links,
        "follow_up_prompts": [p for p in follow_up_prompts(records, state.current_query) if not regions or countries_in(p) <= allowed],
        "kpis": build_kpis([r for r, was_cut in kept if not was_cut]),
    }

    if missing and (not allowed or (own_answer is not None and state.tool_calls)):
        # Nothing else was asked about, or only the list of countries was read: the fixed text is the whole answer (SPEC.md §15.20).
        text = not_covered_text(missing)
        widget = WidgetSpec(intent="text", title="Answer", source_tool_call="not_covered", props={"text": text})
        return {"widgets": [widget], "scope_notes": [], "follow_up_links": [], "follow_up_prompts": [], "kpis": [], "response_text": text}

    if own_answer is not None:
        # A data_query turn that made zero tool calls at all -- confirmed reachable (SPEC.md
        # correction #21), and confirmed *correct* model behavior, not a bug: with a substantial
        # prior tool result still in context (e.g. a previous turn's get_historical_emissions),
        # the model can reasonably answer a follow-up directly instead of re-fetching data it
        # already has -- exactly what Claude Desktop's own MCP client does for the same sequence.
        # agent_node's own final message already carries that real, data-grounded answer; route_
        # after_ui_selection sends this turn straight to finalize instead of compose_response_node,
        # which has no widgets to synthesize from and would otherwise invent a misleading "no data"
        # apology that contradicts what the model just said.
        #
        # A widget is built here too (SPEC.md correction #22), not just response_text -- mirroring
        # general_climate_node's own text-only pattern, but with a distinct "context_reuse" tag
        # rather than reusing "general_climate": the two are semantically different (this path
        # reused prior tool data; general_climate never calls a tool at all) even though they
        # render identically. Without a widget, the frontend's `!hasWidgets` check (AgentPage.tsx)
        # -- meant to flag off_topic/opinion's short guardrail text as an InlineAlert -- also
        # caught this path's substantive, often markdown-table-heavy answers, showing them inside
        # an alert box instead of as a normal response. Confirmed live before this fix.
        text = for_reader(own_answer)
        if regions and countries_in(text) - allowed:
            text = region_fallback(_joined(regions))
        text = with_not_covered(text, missing) if missing else text
        text = without_status(text)
        result["response_text"] = text
        result["widgets"] = [WidgetSpec(intent="text", title="Answer", source_tool_call="context_reuse", props={"text": text})]

    return result


def route_after_ui_selection(state: AgentState) -> Literal["compose_response", "finalize"]:
    # Zero tool calls this turn means ui_selection_node already set response_text directly from
    # agent_node's own answer -- compose_response_node has no widgets to synthesize from in that
    # case and would overwrite a good answer with an apology. See ui_selection_node's own comment.
    return "compose_response" if _own_answer(state) is None else "finalize"


async def compose_response_node(state: AgentState, *, llm: BaseChatModel) -> dict[str, Any]:
    structured = llm.with_structured_output(_ComposedResponse)
    missing = not_covered(state.current_query, state.tool_calls)
    if missing and not any(w.source_tool_call != "not_covered" for w in state.widgets):
        return {"response_text": not_covered_text(missing)}  # SPEC.md §15.20
    # SPEC.md §15.11: a scenario-temperature answer's lead is deterministic (one sentence from the
    # result + the pipeline's own reading_note), so it never goes through the LLM.
    lead = scenario_lead(state.tool_calls, state.current_query)
    if lead is not None:
        return {"response_text": with_not_covered(lead, missing) if missing else lead}
    regions = named_regions(state.current_query)
    tool_errors, _ = triage_failures(state.tool_calls)
    if regions and not state.widgets and not tool_errors:
        return {"response_text": region_fallback(_joined(regions))}  # nothing about the region was looked up, so there is nothing to describe
    widgets_summary = []
    for w in state.widgets:
        entry = w.model_dump(exclude={"props", "summary", "source_line", "badge"})
        # Each widget's key figures (WidgetSpec.summary) are what the lead quotes; everything else in
        # props stays excluded to bound context size.
        if w.summary:
            entry["summary"] = w.summary
        widgets_summary.append(entry)
    kpis = [k.model_dump(exclude_none=True) for k in state.kpis]
    payload_fields = {"query": state.current_query, "widgets": widgets_summary, "kpis": kpis, "scope_notes": state.scope_notes}
    if errors := other_errors(tool_errors):
        payload_fields["tool_errors"] = errors
    if missing:
        payload_fields["not_covered"] = missing
    system_message = SystemMessage(content=COMPOSE_RESPONSE_SYSTEM_PROMPT)
    payload = for_model(
        fit_payload(
            payload_fields,
            reserved=message_tokens(system_message) + schema_tokens(_ComposedResponse) + 8,
        )
    )
    logger.info("compose_payload chars=%d", len(payload))
    cut_short = state.output_cap_hit
    try:
        text = (await structured.ainvoke([system_message, HumanMessage(content=payload)])).response_text
        text = for_reader(text)
    except LengthFinishReasonError:
        logger.warning("compose_response_node: output limit reached; using the fixed text")
        text = SUMMARY_CUT_SHORT_TEXT if state.widgets else CUT_SHORT_TEXT
        cut_short = True
    if regions and (outside := countries_in(without_places(text)) - allowed_countries(regions, without_places(state.current_query))):
        logger.warning("compose_response_node: the answer named %d countries outside the region; using the fixed text", len(outside))
        text = region_fallback(_joined(regions))
    text = with_not_covered(text, missing) if missing else text
    return {"response_text": without_status(text), "output_cap_hit": cut_short}


def _joined(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


async def finalize_node(state: AgentState) -> dict[str, Any]:
    # The one place a compact assistant-turn summary is appended to `messages` -- individual
    # path nodes (off_topic/opinion/general_climate/compose_response) deliberately don't append
    # their own raw output, avoiding duplicate/near-duplicate messages across turns. Full widget
    # payloads are never appended, to bound context growth (SPEC.md §8's finalize row).
    #
    # This turn's raw agent<->tools round trip (tool_use AIMessages and ToolMessages) is
    # deliberately left in `state.messages`, not pruned -- SPEC.md correction #21. An earlier draft
    # of this fix pruned it via RemoveMessage on the theory that a large prior tool result (e.g.
    # get_historical_emissions(scope="sovereign")'s ~31KB/215-country payload) left in context was
    # confusing the model into skipping tool calls on a later, unrelated turn. Confirmed wrong: the
    # model's own text for that "skipped" turn was a correct, data-grounded answer reusing the
    # prior tool result already in context -- exactly what Claude Desktop's own MCP client does for
    # the same sequence, not a malfunction. Pruning this history would have silently traded away
    # that reuse capability (forcing a wasteful re-fetch on every follow-up) to paper over a
    # different bug, now fixed properly in ui_selection_node/route_after_ui_selection instead.
    summary = state.response_text[:500] if state.response_text else "(no response text)"
    return {"messages": [AIMessage(content=summary)]}


def _default_checkpointer() -> MemorySaver:
    # allowed_msgpack_modules is required, not cosmetic: without it, langgraph's default serde
    # logs "Deserializing unregistered type ... will be blocked in a future version" every time
    # tool_cache (dict[str, ToolCallRecord]) round-trips through a checkpoint, and a future
    # langgraph version turns that into a hard failure. Confirmed empirically that both
    # ToolCallRecord and WidgetSpec need registering -- both flow through persisted state.
    serde = JsonPlusSerializer(
        allowed_msgpack_modules=[
            ("agent.state", "ToolCallRecord"),
            ("agent.state", "WidgetSpec"),
            ("agent.state", "FollowUpLink"),
            ("agent.state", "Kpi"),
        ]
    )
    return MemorySaver(serde=serde)


async def build_graph(
    llm: BaseChatModel | None = None,
    mcp_tools: list[BaseTool] | None = None,
    checkpointer: BaseCheckpointSaver | None = None,
) -> CompiledStateGraph:
    """Builds and compiles the full graph. `mcp_tools` is fetched once here (async, hence this
    factory is async too) rather than inside `agent_node`/`tools_node` per invocation -- fetching
    per node call would refetch the tool list on every single turn and every loop iteration.

    A checkpointer is required for SPEC.md §7's thread-scoped `tool_cache`/`messages`
    persistence to actually work across turns -- defaults to an in-process `MemorySaver` (this
    service runs as a single, unreplicated process; losing in-flight conversations on restart is
    acceptable, matching this project's "no server-side caching beyond what's explicit" bias).
    Callers must invoke the compiled graph with a partial update dict (e.g.
    `{"current_query": "..."}"`) under a stable `config={"configurable": {"thread_id": ...}}`,
    not a fresh `AgentState(...)` instance -- see this module's docstring.
    """
    llm = llm or get_llm()
    if mcp_tools is None:
        mcp_tools = await get_mcp_tools()
    latest_year = LatestYear(mcp_tools)

    graph: StateGraph[AgentState] = StateGraph(AgentState)
    model = _model_name(llm)
    graph.add_node("guardrail_router", _timed_node("guardrail_router", functools.partial(guardrail_router_node, llm=llm), model=model))
    graph.add_node("off_topic", off_topic_node)
    graph.add_node("opinion", _timed_node("opinion", functools.partial(opinion_node, llm=llm, mcp_tools=mcp_tools), model=model))
    graph.add_node("general_climate", _timed_node("general_climate", functools.partial(general_climate_node, llm=llm), model=model))
    graph.add_node("agent", _timed_node("agent", functools.partial(agent_node, llm=llm, mcp_tools=mcp_tools, latest_year=latest_year, scopes=CountryScopes(mcp_tools)), model=model))
    graph.add_node("tools", _timed_node("tools", functools.partial(tools_node, mcp_tools=mcp_tools)))
    graph.add_node("call_cap_notice", call_cap_notice_node)
    graph.add_node("ui_selection", _timed_node("ui_selection", functools.partial(ui_selection_node, llm=llm, latest_year=latest_year), model=model))
    graph.add_node("compose_response", _timed_node("compose_response", functools.partial(compose_response_node, llm=llm), model=model))
    graph.add_node("finalize", finalize_node)

    graph.set_entry_point("guardrail_router")
    graph.add_conditional_edges(
        "guardrail_router",
        route_after_guardrail,
        {"off_topic": "off_topic", "opinion": "opinion", "general_climate": "general_climate", "agent": "agent"},
    )
    graph.add_conditional_edges(
        "agent",
        route_after_agent,
        {"tools": "tools", "call_cap_notice": "call_cap_notice", "ui_selection": "ui_selection"},
    )
    graph.add_edge("tools", "agent")
    graph.add_edge("call_cap_notice", "ui_selection")
    graph.add_conditional_edges(
        "ui_selection",
        route_after_ui_selection,
        {"compose_response": "compose_response", "finalize": "finalize"},
    )
    graph.add_edge("compose_response", "finalize")
    graph.add_edge("off_topic", "finalize")
    graph.add_edge("opinion", "finalize")
    graph.add_edge("general_climate", "finalize")
    graph.add_edge("finalize", END)

    return graph.compile(checkpointer=checkpointer or _default_checkpointer())

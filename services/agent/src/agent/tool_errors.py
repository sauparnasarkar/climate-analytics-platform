"""Why this turn's failed tool calls failed, in words the answer step can use -- SPEC.md §15.17.

`services/mcp-server` returns `Error executing tool <name>: <reason>` for a failure it anticipated and the bare
`Error executing tool <name>` for a crash. Only the first kind can be explained to a visitor.
"""

from __future__ import annotations

import re

from .assumptions import asked_countries, country_key, named_countries, returned_countries
from .state import ToolCallRecord
from .ui_selection import is_error_result

_NOT_IN_DATASET = "is not among the countries in this dataset."
_AMBIGUOUS = "could mean more than one country in this dataset"
_MODEL_INSTRUCTION = " Call list_countries to see which countries are covered."

# The only reasons a visitor is told, each as (the server's message, what the answer step gets): what the data covers. Everything else the server
# rejects a call for is advice to the model that names parameters and scopes ("`limit` applies to a ranking only; omit it when passing
# `countries`"), so it is an allow-list: a message added to the server later stays inside unless it is added here.
_COVERAGE = [
    (re.compile(rf"('.+' {re.escape(_NOT_IN_DATASET)}){re.escape(_MODEL_INSTRUCTION)}"), r"\1"),
    (re.compile(rf"('.+' {re.escape(_NOT_IN_DATASET)}){re.escape(_MODEL_INSTRUCTION)}( Closest name in the dataset: .+\.)"), r"\1\2"),
    (re.compile(rf"('.+' {re.escape(_AMBIGUOUS)})\. Ask for the one intended by its full name: (.+\.)"), r"\1: \2"),
    (re.compile(r"(No data for year \d+\. Available years: \d+-\d+\.)"), r"\1"),
    (re.compile(r"(No country shares are published for \d+), the year before since_year; see the coverage in the response notes\."), r"\1."),
]
_SUGGESTED = re.compile(r"(?:Closest name in the dataset|by its full name): (.+)\.$")


def _for_visitors(reason: str) -> str | None:
    for pattern, wording in _COVERAGE:
        if m := pattern.fullmatch(reason):
            return m.expand(wording)
    return None


def _reason(record: ToolCallRecord) -> str | None:
    text = record.result["error"]
    prefix = f"Error executing tool {record.tool_name}: "
    return text[len(prefix):].strip() or None if isinstance(text, str) and text.startswith(prefix) else None


def _suggested(reason: str) -> set[str]:
    m = _SUGGESTED.search(reason)
    return {country_key(name) for name in m.group(1).split(", ")} if m else set()


def _request(record: ToolCallRecord) -> tuple[str, dict]:
    """What a call asked for apart from its countries. A default sent explicitly is the same request as one left out."""
    args = {k: v for k, v in record.args.items() if k not in ("country", "countries", "scope") and v is not None}
    if args.get("gas") == "co2":
        del args["gas"]
    return record.tool_name, args


def is_crash(record: ToolCallRecord) -> bool:
    """A failure with no reason at all, as opposed to a rejected call."""
    return is_error_result(record.result) and _reason(record) is None


def triage_failures(tool_calls: list[ToolCallRecord]) -> tuple[list[str], list[ToolCallRecord]]:
    """(reasons for the answer step, failures nothing explains). A call the server rejected with a reason and a later call of the same tool put
    right is in neither. A not-in-dataset reason is put right only by a later call that names a country it suggested: "compare Kosovo and Serbia" is
    retried with Serbia alone, and so is "compare Korea and Serbia"."""
    reasons: list[str] = []
    unexplained: list[ToolCallRecord] = []
    for i, record in enumerate(tool_calls):
        if not is_error_result(record.result):
            continue
        reason = _reason(record)
        if reason is None:
            unexplained.append(record)
            continue
        later_calls = [later for later in tool_calls[i + 1 :] if not is_error_result(later.result)]
        if _NOT_IN_DATASET in reason or _AMBIGUOUS in reason:
            # The name is settled once any later call uses a suggested country, but the data is back only if the same request (tool, gas, years)
            # then covered the other countries too: not for "Korea and Japan" retried with South Korea alone, or methane followed by a CO₂ profile.
            put_right = any(named_countries(later) & _suggested(reason) for later in later_calls)
            found = set().union(*(returned_countries(later) for later in later_calls if _request(later) == _request(record)))
            others = {country_key(n) for n in asked_countries(record)} - {country_key(reason.split("'")[1])}
            if put_right and not (found & _suggested(reason) and others <= found):
                unexplained.append(record)
                continue
        else:
            put_right = any(later.tool_name == record.tool_name for later in later_calls)
        if put_right:
            continue
        shown = _for_visitors(reason)
        if shown is None:
            unexplained.append(record)
        elif shown not in reasons:
            reasons.append(shown)
    return reasons, unexplained

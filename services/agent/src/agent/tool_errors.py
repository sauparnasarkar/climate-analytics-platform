"""Why this turn's failed tool calls failed, in words the answer step can use -- SPEC.md §15.17.

`services/mcp-server` returns `Error executing tool <name>: <reason>` for a failure it anticipated and the bare
`Error executing tool <name>` for a crash. Only the first kind can be explained to a visitor.
"""

from __future__ import annotations

import re

from .state import ToolCallRecord
from .ui_selection import is_error_result

# pydantic's text for arguments that don't fit the tool's schema: written for the model.
_ARGUMENT_VALIDATION = re.compile(r"\d+ validation errors? for ")
_NOT_IN_DATASET = "is not among the countries in this dataset."
# The not-in-dataset message's instruction to the model. It names a tool, which a user must never see.
_MODEL_INSTRUCTION = " Call list_countries to see which countries are covered."


def _reason(record: ToolCallRecord) -> str | None:
    text = record.result["error"]
    prefix = f"Error executing tool {record.tool_name}: "
    return text[len(prefix):].strip() or None if isinstance(text, str) and text.startswith(prefix) else None


def is_crash(record: ToolCallRecord) -> bool:
    """A failure with no reason at all, as opposed to a rejected call."""
    return is_error_result(record.result) and _reason(record) is None


def triage_failures(tool_calls: list[ToolCallRecord]) -> tuple[list[str], list[ToolCallRecord]]:
    """(reasons for the answer step, failures nothing explains). A call the server rejected with a reason and a later call of the same tool put
    right is in neither. A not-in-dataset reason with no suggestion always stays: no retry can fix it, and "compare Kosovo and Serbia" is retried
    with Serbia alone."""
    reasons: list[str] = []
    unexplained: list[ToolCallRecord] = []
    for i, record in enumerate(tool_calls):
        if not is_error_result(record.result):
            continue
        reason = _reason(record)
        if reason is None:
            unexplained.append(record)
            continue
        unfixable = reason.endswith(_NOT_IN_DATASET + _MODEL_INSTRUCTION)
        put_right = any(later.tool_name == record.tool_name and not is_error_result(later.result) for later in tool_calls[i + 1 :])
        if put_right and not unfixable:
            continue
        if _ARGUMENT_VALIDATION.match(reason):
            unexplained.append(record)
            continue
        reason = reason.replace(_MODEL_INSTRUCTION, "")
        if reason not in reasons:
            reasons.append(reason)
    return reasons, unexplained

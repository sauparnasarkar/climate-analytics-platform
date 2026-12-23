"""One country name the local model cannot copy -- SPEC.md §15.19.

Qwen 4 (35B) writes "Taiwan" as "Taiwain" or "Taiw an", or stops at "Taiw" and ends the answer there, even when asked directly with none of this
service involved (Mac Studio, 2026-12-22). In a tool call it asked for China instead. It copies "TAIWAN" correctly, so every step gives it that, and
its answers and tool calls are put back before anything uses them. `get_llm()` is left alone: evals/run_names.py tests the model without this.
"""

from __future__ import annotations

import re
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage

_BROKEN = re.compile(r"\b(?:TAIWAN|Taiwain|Taiw(?: a|-a)n)\b")


def for_model(text: str) -> str:
    return text.replace("Taiwan", "TAIWAN")


def for_reader(text: str) -> str:
    return _BROKEN.sub("Taiwan", text)


def _each(value: Any, change) -> Any:
    if isinstance(value, str):
        return change(value)
    if isinstance(value, list):
        return [_each(v, change) for v in value]
    return {k: _each(v, change) for k, v in value.items()} if isinstance(value, dict) else value


def _content(content: Any, change) -> Any:
    """Text only: a thinking block is signed, and must go back to Anthropic exactly as it came."""
    if isinstance(content, str):
        return change(content)
    return [change(b) if isinstance(b, str) else b | {"text": change(b["text"])} if isinstance(b, dict) and b.get("type") == "text" else b for b in content]


def messages_for_model(messages: list[BaseMessage]) -> list[BaseMessage]:
    """Copies: the thread's own history keeps the proper spelling."""
    return [m.model_copy(update={"content": _content(m.content, for_model)}) for m in messages]


def reply_for_reader(message: AIMessage) -> AIMessage:
    calls = [c | {"args": _each(c["args"], for_reader)} for c in message.tool_calls]
    return message.model_copy(update={"content": _content(message.content, for_reader), "tool_calls": calls})

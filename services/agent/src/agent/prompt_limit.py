"""A hard ceiling on the size of every prompt -- SPEC.md §15.4.

Nothing else stops a long one: Ollama processes a 98,000-token prompt in full although the model is named for a 32K context (seen 2026-12-22), and
each keeps several GB of the host's memory. The endpoint is public, so a visitor's question can cause one.
"""

from __future__ import annotations

import json
import logging
import math
import os
import re
from typing import Any

from langchain_core.messages import BaseMessage, HumanMessage, ToolMessage
from pydantic import BaseModel

from .payload_cap import compact_json

logger = logging.getLogger(__name__)

DEFAULT_MAX_PROMPT_TOKENS = 28_000  # leaves about 4,700 of a 32K context for the answer
OLD_RESULT = "Omitted to keep this conversation within its size limit. Call the tool again if this data is needed."
BIG_RESULT = (
    "This result was retrieved, and the user is shown it, but it is too large for you to read. Do not repeat the call. If you need its figures to "
    "answer, ask for fewer countries; otherwise stop calling tools."
)
_PIECES = re.compile(r"(?P<digit>\d)|(?P<line>\s*\n\s*)|(?P<word>[^\W\d_]+)|(?P<other>[^\w\s]|_)")


class PromptTooLargeError(RuntimeError):
    """Nothing left to leave out. The prompt is not sent."""


def max_prompt_tokens() -> int:
    raw = os.environ.get("AGENT_MAX_PROMPT_TOKENS", "").strip()
    return int(raw) if raw.isdigit() and int(raw) > 0 else DEFAULT_MAX_PROMPT_TOKENS


def estimate_tokens(text: str) -> int:
    """An estimate meant to be high, with no tokenizer to depend on. Qwen spends a token on every digit and nearly every mark, so characters / 4 is
    less than half the real count for a table of figures. Compared with Ollama's own counts on 2026-12-22 (SPEC.md §15.4)."""
    n = 0.0
    for m in _PIECES.finditer(text):
        kind = m.lastgroup
        n += 2 if kind == "line" else max(1, len(m.group()) / 5) if kind == "word" else 1
    return math.ceil(n * 1.1)


def _text(message: BaseMessage) -> str:
    content = message.content if isinstance(message.content, str) else "\n".join(b if isinstance(b, str) else str(b.get("text", "")) if b.get("type") == "text" else json.dumps(b) for b in message.content)
    calls = getattr(message, "tool_calls", None)
    return content + (json.dumps([{"name": c["name"], "args": c["args"]} for c in calls]) if calls else "")


def message_tokens(message: BaseMessage) -> int:
    return estimate_tokens(_text(message)) + 8  # the role and turn markers


def schema_tokens(schema: type[BaseModel]) -> int:
    """Estimated tokens for the JSON schema sent by a structured-output call."""
    return estimate_tokens(compact_json(schema.model_json_schema())) + 8


def _stub(message: ToolMessage, text: str) -> ToolMessage:
    return message.model_copy(update={"content": text})


def fit_messages(messages: list[BaseMessage], *, reserved: int = 0) -> list[BaseMessage]:
    """`messages` cut to the ceiling, never changing the input. `reserved` is what else goes in the prompt (system text, tool schemas). In order: earlier
    turns' tool results, oldest first; earlier turns, oldest first; this turn's tool results, largest first. A result is replaced, not removed:
    every tool call needs one. Raises PromptTooLargeError if that is not enough."""
    limit = max_prompt_tokens() - reserved
    sizes = [message_tokens(m) for m in messages]
    before = sum(sizes)
    if before <= limit:
        return messages
    out = list(messages)
    turn = max((i for i, m in enumerate(out) if isinstance(m, HumanMessage)), default=0)

    def replace(i: int, text: str) -> None:
        stub = _stub(out[i], text)
        if (size := message_tokens(stub)) < sizes[i]:
            out[i], sizes[i] = stub, size

    for i in range(turn):
        if sum(sizes) > limit and isinstance(out[i], ToolMessage):
            replace(i, OLD_RESULT)
    while sum(sizes) > limit and turn > 0:
        end = next(i for i in range(1, turn + 1) if isinstance(out[i], HumanMessage))
        del out[:end], sizes[:end]
        turn -= end
    for i in sorted((i for i, m in enumerate(out) if isinstance(m, ToolMessage)), key=lambda i: -sizes[i]):
        if sum(sizes) > limit:
            replace(i, BIG_RESULT)
    after = sum(sizes)
    logger.warning("prompt cut from about %d to %d tokens (limit %d, %d messages to %d)", before + reserved, after + reserved, limit + reserved, len(messages), len(out))
    if after > limit:
        raise PromptTooLargeError(f"about {after + reserved} tokens, limit {limit + reserved}")
    return out


def fit_payload(payload: dict[str, Any], *, reserved: int = 0) -> str:
    """The answer step's payload as JSON within the ceiling: the largest widget summaries go first, each leaving a note."""
    limit = max_prompt_tokens() - reserved
    text = compact_json(payload)
    if estimate_tokens(text) <= limit:
        return text
    payload = {**payload, "widgets": [dict(w) for w in payload.get("widgets") or []]}
    for widget in sorted(payload["widgets"], key=lambda w: -len(json.dumps(w.get("summary")))):
        if widget.get("summary"):
            widget["summary"] = "Too large to include: say the figures are in the chart."
            text = compact_json(payload)
            if estimate_tokens(text) <= limit:
                logger.warning("answer payload cut to the prompt limit (%d)", limit + reserved)
                return text
    raise PromptTooLargeError(f"answer payload about {estimate_tokens(text) + reserved} tokens, limit {limit + reserved}")

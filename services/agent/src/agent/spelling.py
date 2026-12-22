"""One country name the local model cannot copy -- SPEC.md §15.19.

Qwen 4 (35B) writes "Taiwan" as "Taiwain" or "Taiw an", or stops at "Taiw" and ends the answer there, even when asked directly with none of this
service involved (Mac Studio, 2026-12-22). It copies "TAIWAN" correctly, so the answer step is given that and the answer is put back.
"""

from __future__ import annotations

import re

_BROKEN = re.compile(r"\b(?:TAIWAN|Taiwain|Taiw(?: a|-a)n)\b")


def for_model(text: str) -> str:
    return text.replace("Taiwan", "TAIWAN")


def for_reader(text: str) -> str:
    return _BROKEN.sub("Taiwan", text)

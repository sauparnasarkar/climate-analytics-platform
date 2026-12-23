"""The latest year with emissions data, read from the data -- SPEC.md §15.19.

"Last year" is a question about that year and the one before it. A model left to guess tried 2023 to 2025, or ranked the biggest emitters instead.
"""

from __future__ import annotations

import json
import logging
import re
import time

from .state import ToolCallRecord

logger = logging.getLogger(__name__)

TOOL = "get_emissions_change_summary"
# The results the sentence can describe: yearly emissions. Not the country list, notes on method, or a temperature series, which has its own latest year.
_YEARLY = (TOOL, "get_top_emitters", "get_historical_emissions", "get_country_profile", "get_country_cumulative_share")
TTL_SECONDS = 3600  # the data is refreshed monthly, while the agent keeps running
RETRY_SECONDS = 60
_LAST_YEAR = re.compile(r"\b(?:(last|past|previous|this) year)\b(?! (?:of|in|with|for) )", re.I)


class LatestYear:
    """`await get()` -> the year, or None when it cannot be read: the prompt then says nothing, and the answer is as it was before."""

    def __init__(self, mcp_tools: list):
        self._tool = next((t for t in mcp_tools if t.name == TOOL), None)
        self._year: int | None = None
        self._until = 0.0

    async def get(self) -> int | None:
        if self._tool is None or time.monotonic() < self._until:
            return self._year
        try:
            content = await self._tool.ainvoke({"scope": "featured", "top_n": 1})
            if isinstance(content, list):
                content = "".join(b.get("text", "") for b in content if isinstance(b, dict))
            year = (json.loads(content) if isinstance(content, str) else content).get("latest_year")
            self._year = year if isinstance(year, int) else self._year
        except Exception:
            logger.warning("could not read the latest data year", exc_info=True)
        self._until = time.monotonic() + (TTL_SECONDS if self._year else RETRY_SECONDS)
        return self._year


def year_prompt(year: int) -> str:
    return (
        f"\n\nThe latest year with emissions data is {year}, and the year before it is {year - 1}. \"Last year\", \"this year\" and \"the latest year\" all mean {year}. "
        f"For which countries' emissions rose or fell last year, or which rose or fell most, call {TOOL} with start_year={year - 1} and no other start year; "
        "a ranking of the biggest emitters does not answer that."
    )


def last_year_note(query: str, year: int | None, records: list[ToolCallRecord]) -> str | None:
    """The fixed sentence saying which years "last year" was read as."""
    m = _LAST_YEAR.search(query)
    ok = [r for r in records if r.tool_name in _YEARLY and isinstance(r.result, dict) and "error" not in r.result]
    starts = [r.result.get("baseline_year") for r in ok if r.tool_name == TOOL]
    if m is None or year is None or not ok or (starts and year - 1 not in starts) or any(isinstance(r.result.get("year"), int) and r.result["year"] != year for r in ok):
        return None  # the last two: what was looked up is from other years, so this sentence would not describe it
    compared = bool(starts)
    return f"“{m.group().capitalize()}” is taken as {year}, the latest year in the data{f', compared with {year - 1}' if compared else ''}."

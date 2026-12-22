"""Country names that could mean more than one country -- SPEC.md §15.18.

`services/mcp-server` refuses such a name, but a model often picks one before calling anything ("Korea" is sent as "South Korea"), so the server
never sees it. These compare what the user wrote with what was looked up; the statement is fixed text, so no model can leave it out.
"""

from __future__ import annotations

import re

from .state import ToolCallRecord
from .ui_selection import is_error_result

# What the user wrote -> {the dataset's name: the name to show}. The pattern matches the bare name only, not "South Korea" or "DR Congo".
_AMBIGUOUS = [
    (
        "Korea",
        re.compile(r"(?<!north )(?<!south )(?<!n\. )(?<!s\. )(?<!republic of )\bkorean?\b(?!,? (?:north|south|republic|rep\b|dem))", re.I),
        {"North Korea": "North Korea", "South Korea": "South Korea"},
    ),
    (
        "Congo",
        re.compile(r"(?<!republic of )(?<!republic of the )(?<!dr )(?<!d\.r\. )(?<!democratic )\bcongo(?:lese)?\b(?!,? ?[-(]?(?:brazzaville|kinshasa|republic|rep\b|dem))", re.I),
        {"Congo": "the Republic of the Congo", "Democratic Republic of Congo": "the Democratic Republic of Congo"},
    ),
]
# Full names a user or model may write for a dataset name that is itself ambiguous.
_SAME_COUNTRY = {
    "republic of the congo": "congo", "the republic of the congo": "congo", "republic of congo": "congo", "congo-brazzaville": "congo",
    "democratic republic of the congo": "democratic republic of congo", "the democratic republic of congo": "democratic republic of congo",
    "drc": "democratic republic of congo", "dr congo": "democratic republic of congo",
}
_CHOICES = re.compile(r"'(.+?)' could mean more than one country in this dataset\. Ask for the one intended by its full name: (.+)\.$")


def country_key(name: str) -> str:
    key = name.strip().casefold()
    return _SAME_COUNTRY.get(key, key)


def named_countries(record: ToolCallRecord) -> set[str]:
    """Keys of the countries a successful call asked for by name, as sent and as the server resolved them. Empty for a scope or ranking call: it
    returns many countries, which says nothing about which one was meant."""
    if is_error_result(record.result):
        return set()
    asked = [v for k in ("country", "countries") for v in ([record.args[k]] if isinstance(record.args.get(k), str) else record.args.get(k) or [])]
    if not asked:
        return set()
    r = record.result if isinstance(record.result, dict) else {}
    got = [s.get("name") for s in r.get("series") or [] if isinstance(s, dict)] + [r.get("country")]
    return {country_key(n) for n in [*asked, *got] if isinstance(n, str)}


def _join(names: list[str], word: str) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} {word} {names[-1]}"


def _note(written: str, choices: list[str], used: list[str]) -> str:
    return f"“{written}” could mean {_join(choices, 'or')}. This answer assumes {_join(used, 'and')}."


def assumption_notes(records: list[ToolCallRecord], query: str, said_before: list[str], answer: str = "") -> list[str]:
    """One statement per ambiguous name for which some, but not all, of the countries it could mean were used. `said_before`: the user's
    messages, where a full name settles what the short one means. `answer`: the text of a turn that called no tool."""
    used = set().union(*(named_countries(r) for r in records)) if records else set()
    notes: dict[str, str] = {}
    for written, bare, choices in _AMBIGUOUS:
        if not bare.search(query):
            continue
        if not records:
            used_here = [n for n in choices if _full_name(n).search(answer)]
        else:
            used_here = [n for n in choices if country_key(n) in used]
        settled = any(_full_name(n).search(text) for n in used_here for text in said_before)
        if used_here and len(used_here) < len(choices) and not settled:
            notes[written.casefold()] = _note(written, list(choices.values()), [choices[n] for n in used_here])
    # Any other name the server refused as ambiguous, where a later call picked one.
    for i, record in enumerate(records):
        m = _CHOICES.search(str(record.result["error"])) if is_error_result(record.result) else None
        if m is None or m.group(1).casefold() in notes or any(w.casefold() == m.group(1).casefold() for w, _, _ in _AMBIGUOUS):
            continue
        choices_seen = m.group(2).split(", ")
        later = set().union(*(named_countries(r) for r in records[i + 1 :])) if records[i + 1 :] else set()
        picked = [c for c in choices_seen if country_key(c) in later]
        if picked and len(picked) < len(choices_seen):
            notes[m.group(1).casefold()] = _note(m.group(1), choices_seen, picked)
    return list(notes.values())


def _full_name(dataset_name: str) -> re.Pattern:
    if dataset_name == "Congo":
        return re.compile(r"(?<!democratic )\brepublic of (?:the )?congo\b|\bcongo[- (]+brazzaville", re.I)
    if dataset_name == "Democratic Republic of Congo":
        return re.compile(r"\bdemocratic republic of (?:the )?congo\b|\bdr congo\b|\bdrc\b|\bcongo[- (]+kinshasa", re.I)
    return re.compile(rf"\b{re.escape(dataset_name)}\b", re.I)

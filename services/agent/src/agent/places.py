"""Places a visitor names that the dataset does not have, and the rule that no answer describes a place's political status -- SPEC.md §15.20.

Asked about Tibet, the model said it was "an autonomous region of China rather than a country in its own right" and offered China's figures
(live tests, 2026-12-22). What a visitor is told about such a place is now fixed text. The prompts carry the rule too, and a sentence that breaks it
about a listed place is taken out.
"""

from __future__ import annotations

import re

from .assumptions import named_regions
from .regions import countries_in
from .state import ToolCallRecord
from .tool_errors import triage_failures

# Not in the dataset, and likely to be asked about. Being here says nothing about a place except that. Any other name is caught when a tool
# rejects it; these are caught even when the model looks nothing up, or looks up another country instead.
_NAMES = {
    "Tibet": r"tibet(?:an)?s?", "Xinjiang": r"xinjiang", "Inner Mongolia": r"inner mongolia", "Kosovo": r"kosov[oa]|kosovars?", "Crimea": r"crimean?", "Donbas": r"donbass?",
    "Donetsk": r"donetsk", "Luhansk": r"l[uo][hg]ansk", "Chechnya": r"chechnya", "Western Sahara": r"western sahara", "Somaliland": r"somaliland",
    "Northern Cyprus": r"north(?:ern)? cyprus", "Transnistria": r"transnistria", "Abkhazia": r"abkhazia", "South Ossetia": r"south ossetia",
    "Nagorno-Karabakh": r"nagorno[- ]karabakh|artsakh", "Kashmir": r"(?:jammu and )?kashmir", "Kurdistan": r"(?:iraqi )?kurdistan", "Gaza": r"gaza(?: strip)?",
    "the West Bank": r"(?:the )?west bank", "the Golan Heights": r"(?:the )?golan heights", "the Falkland Islands": r"(?:the )?falklands?(?: islands)?|(?:las )?malvinas",
    "Gibraltar": r"gibraltar", "Puerto Rico": r"puerto rico", "Guam": r"guam", "American Samoa": r"american samoa", "the US Virgin Islands": r"(?:the )?u\.?s\.? virgin islands",
    "Scotland": r"scotland", "Wales": r"(?<!south )wales", "Northern Ireland": r"northern ireland", "England": r"(?<!new )england", "Catalonia": r"catalonia",
}
_KNOWN = re.compile(rf"(?<!\w)(?:{'|'.join(f'(?P<p{i}>{p})' for i, p in enumerate(_NAMES.values()))})(?!\w)", re.I)
_REJECTED = re.compile(r"'(.+)' is not among the countries in this dataset\.")
_PLAIN_NAME = re.compile(r"[^\W\d_][\w .,'’()-]{0,39}")

# In the dataset, with a status people dispute.
_DISPUTED = {"Taiwan", "Hong Kong", "Macao", "Palestine", "Israel", "Greenland", "New Caledonia", "Ukraine"}
_STATUS = re.compile(
    r"\b(?:provinces?|autonomous|autonomy|(?<!countries and )territor(?:y|ies|ial)|sovereignty|sovereign (?:state|nation)|independen(?:t|ce)|disputed|contested|breakaway|separatist|secession\w*|occupied|occupation|"
    r"annex\w*|self-(?:govern|rul)\w*|de facto|de jure|statehood|special administrative region|one[- ]china|mainland|(?:un|partially )?recogni[sz]ed (?:as|by|state)|recogni[sz]es?|in its own right|"
    r"(?:not|isn['’]t) (?:a|an|considered a) (?:\w+ )?(?:country|state|nation)|(?:is|as) (?:a|an) (?:\w+ )?(?:country|state|nation)|political status|"
    r"(?:part|region|area) of (?:the )?(?:people['’]s republic of )?(?:china|serbia|morocco|russia|ukraine|somalia|israel|georgia|moldova|azerbaijan|cyprus|india|denmark|france))\b",
    re.I,
)
_BREAK = re.compile(r"((?<=[.!?])[ \t]+(?=[A-Z\"“*])|\n+)")
# A figure, as opposed to a bare year ("self-governing since 1949").
_FIGURE = re.compile(r"(?<![\w.,])(?!(?:1[5-9]|20|21)\d\d(?![\d.,%]*\d|%| ?(?:Mt|Gt|t|kg|ppm|tonnes|million|billion)\b))\d")
NO_POSITION_TEXT = "I can show emissions figures for places in the dataset, but I don't describe the political status of any place."


def _known(text: str) -> list[str]:
    names = list(_NAMES)
    return list(dict.fromkeys(names[int(m.lastgroup[1:])] for m in _KNOWN.finditer(text)))


def listed_places(text: str) -> list[str]:
    """The names on the list above that `text` contains, as the list writes them."""
    return _known(text)


def not_covered(query: str, records: list[ToolCallRecord]) -> list[str]:
    """The places this turn asked for that the dataset does not have, as they are shown to the reader: the listed ones in the question, then any
    other name a tool rejected and no later call put right. A region is not one of them (`named_regions` has its own fixed text)."""
    names = _known(query)
    for reason in triage_failures(records)[0]:
        if (m := _REJECTED.search(reason)) and not named_regions(m[1]):
            names += _known(m[1]) or ([m[1]] if _PLAIN_NAME.fullmatch(m[1]) and not countries_in(m[1]) else [])
    return list(dict.fromkeys(names))


def without_places(query: str) -> str:
    """The question without the listed names, so that "Northern Cyprus" is not read as Cyprus."""
    return _KNOWN.sub(" ", query)


def other_errors(reasons: list[str]) -> list[str]:
    return [r for r in reasons if not _REJECTED.search(r) or named_regions(_REJECTED.search(r)[1])]


def not_covered_text(names: list[str], alone: bool = True) -> str:
    joined = names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"
    joined = joined[0].upper() + joined[1:]
    text = f"{joined} is not in this dataset, so there is no figure for it here." if len(names) == 1 else f"{joined} are not in this dataset, so there are no figures for them here."
    return text + (" Tell me which other places you are interested in, and I can show figures for those it covers." if alone else "")


def _keep(text: str, unwanted) -> str:
    parts = _BREAK.split(text)
    kept = "".join(p + gap for p, gap in zip(parts[::2], [*parts[1::2], ""]) if not unwanted(p))
    return re.sub(r"\n{3,}", "\n\n", kept).strip()


def _describes_status(sentence: str) -> bool:
    return bool(_STATUS.search(sentence) and (_known(sentence) or countries_in(sentence) & _DISPUTED))


def _trim(sentence: str) -> str:
    """`sentence` without its comma-separated parts that are about status and hold no figure: "Hong Kong, a special administrative region, emitted 30.4 Mt"."""
    parts = re.split(r"(, )", sentence)
    keep = [i for i in range(0, len(parts), 2) if _FIGURE.search(parts[i]) or not _STATUS.search(parts[i])]
    out = ""
    for n, i in enumerate(keep):
        # Cutting an aside takes both of its commas: subject and verb are joined by a space.
        out += parts[i] if n == 0 else (parts[i - 1] if keep[n - 1] == i - 2 else " ") + parts[i]
    return out if out[-1:] in ".!?" or sentence[-1:] not in ".!?" else out + sentence[-1]


def without_status(text: str) -> str:
    """`text` without descriptions of the status of a listed or disputed place. A sentence with no figure is taken out whole. One with a figure is never
    taken out: only the part about status goes, and if that part holds the figure the sentence stays as it is."""
    if not _STATUS.search(text):
        return text
    parts = _BREAK.split(text)
    parts[::2] = [_trim(p) if _describes_status(p) and _FIGURE.search(p) else p for p in parts[::2]]
    return _keep("".join(parts), lambda s: _describes_status(s) and not _FIGURE.search(s)) or NO_POSITION_TEXT


def with_not_covered(text: str, names: list[str]) -> str:
    """The fixed sentence, then what `text` says about the other places in the question."""
    named = re.compile("|".join(rf"(?<!\w){re.escape(n.removeprefix('the '))}(?!\w)" for n in names), re.I)
    rest = _keep(text, lambda s: named.search(s) or _known(s))
    return f"{not_covered_text(names, alone=False)} {rest}" if rest else not_covered_text(names)

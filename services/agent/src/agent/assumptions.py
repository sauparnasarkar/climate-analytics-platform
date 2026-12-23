"""Country names that could mean more than one country, and regions -- SPEC.md §15.18.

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
        re.compile(r"(?<!north[ -])(?<!south[ -])(?<!n\. )(?<!s\. )(?<!republic of )\bkorean?\b(?!,? (?:north|south|republic|rep\b|dem))", re.I),
        {"North Korea": "North Korea", "South Korea": "South Korea"},
    ),
    (
        "Congo",
        re.compile(r"(?<!republic of )(?<!republic of the )(?<!dr )(?<!d\.r\. )(?<!democratic )\bcongo(?:lese)?\b(?!,? ?[-(]?(?:brazzaville|kinshasa|republic|rep\b|dem))", re.I),
        {"Congo": "the Republic of the Congo", "Democratic Republic of Congo": "the Democratic Republic of Congo"},
    ),
]
_AND = r"(?:'s)?(?: emissions)?,? ?(?:and|or|&|/|,|vs\.?|versus|with|to|against|than)(?: the)? "
# Both named without two full names: "North and South Korea", "the two Congos".
_BOTH = {
    "Korea": re.compile(rf"\b(?:north|south){_AND}(?:north|south) korea|\b(?:north|south) korea{_AND}(?:north|south)\b|\bkoreas\b", re.I),
    "Congo": re.compile(r"\bcongos\b", re.I),
}
# Other names a model may switch between when it retries a call.
_SAME_COUNTRY = {
    "republic of the congo": "congo", "republic of congo": "congo", "congo-brazzaville": "congo",
    "democratic republic of the congo": "democratic republic of congo",
    "republic of korea": "south korea", "rok": "south korea",
    "dprk": "north korea", "democratic people's republic of korea": "north korea",
    "usa": "united states", "us": "united states", "united states of america": "united states", "uk": "united kingdom",
    "drc": "democratic republic of congo", "dr congo": "democratic republic of congo",
}
_CHOICES = re.compile(r"'(.+?)' could mean more than one country in this dataset\. Ask for the one intended by its full name: (.+)\.$")


# Regions and blocs a visitor may name, with their adjectives -> the name to show. Longest first, so "North Africa" is not read as "Africa". The
# first alternative is the countries whose names contain one. The world is not here: the tools do give a world total.
_COUNTRY_NAMED_LIKE_A_REGION = r"south[ -]africa(?:ns?)?|central african republic"
_REGIONS = {
    r"sub-?\s?saharan africa": "Sub-Saharan Africa", r"north(?:ern)? africa": "North Africa", r"west(?:ern)? africa": "West Africa", r"east(?:ern)? africa": "East Africa",
    r"central africa": "Central Africa", r"southern africa": "Southern Africa", r"african?s?": "Africa",
    r"south-?\s?east(?:ern)? asian?": "Southeast Asia", r"south(?:ern)? asian?": "South Asia", r"central asian?": "Central Asia", r"east(?:ern)? asian?": "East Asia", r"asian?s?": "Asia",
    r"european union|e\.u\.|eu": "the European Union", r"(?:western|eastern|northern|southern|central) europe(?:an)?": None, r"europe(?:an)?s?": "Europe",
    r"north american?": "North America", r"south american?": "South America", r"latin american?": "Latin America", r"central american?": "Central America",
    r"(?:the )?middle east(?:ern)?": "the Middle East", r"(?:the )?caribbean": "the Caribbean", r"scandinavian?": "Scandinavia", r"oceania": "Oceania",
    r"g-?7": "the G7", r"g-?20": "the G20", r"brics": "BRICS", r"oecd": "the OECD", r"asean": "ASEAN",
}
_REGION = re.compile(rf"\b(?:(?P<country>{_COUNTRY_NAMED_LIKE_A_REGION})|{'|'.join(f'(?P<r{i}>{p})' for i, p in enumerate(_REGIONS))})(?!\w)", re.I)

_OUTSIDE = re.compile(r"\b(?:non[- ]|(?:outside|not in|except|excluding)(?: of)?(?: the)? )$", re.I)  # "non-EU countries" is not a question about the EU


def named_regions(query: str) -> list[str]:
    names: list[str] = []
    text = " ".join(query.split())
    for m in _REGION.finditer(text):
        if m.lastgroup == "country" or _OUTSIDE.search(text[: m.start()]):
            continue
        name = list(_REGIONS.values())[int(m.lastgroup[1:])] or m.group().title().replace("European", "Europe")
        if name not in names:
            names.append(name)
    return names


def region_note(query: str) -> str | None:
    """The fixed sentence for a question that names a region: no tool has a total for one."""
    names = named_regions(query)
    return f"The dataset has no regional total for {_join(names, 'or')}: it has figures for individual countries only." if names else None


def country_key(name: str) -> str:
    key = name.strip().casefold().removeprefix("the ").replace(".", "").replace("’", "'").strip()
    return _SAME_COUNTRY.get(key, key)


def asked_countries(record: ToolCallRecord) -> list[str]:
    values = [record.args.get(k) for k in ("country", "countries")]
    return [n for v in values for n in ([v] if isinstance(v, str) else v or []) if isinstance(n, str)]


def named_countries(record: ToolCallRecord) -> set[str]:
    """Keys of the countries a successful call asked for by name, as sent and as the server resolved them. Empty for a scope or ranking call: it
    returns many countries, which says nothing about which one was meant."""
    if is_error_result(record.result):
        return set()
    asked = asked_countries(record)
    if not asked:
        return set()
    r = record.result if isinstance(record.result, dict) else {}
    got = [s.get("name") for s in r.get("series") or [] if isinstance(s, dict)] + [r.get("country")]
    return {country_key(n) for n in [*asked, *got] if n}


def returned_countries(record: ToolCallRecord) -> set[str]:
    """Keys of the countries a successful call by name brought back. A tool can leave out one with no data, so what was asked for counts only when the
    result has no list of countries to check."""
    r = record.result if isinstance(record.result, dict) else {}
    named = named_countries(record)
    for key, label in (("series", "name"), ("forecasts", "country")):
        if named and isinstance(r.get(key), list):
            return {country_key(row[label]) for row in r[key] if isinstance(row, dict) and isinstance(row.get(label), str)}
    return named


def _join(names: list[str], word: str) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} {word} {names[-1]}"


def _note(written: str, choices: list[str], used: list[str]) -> str:
    return f"“{written}” could mean {_join(choices, 'or')}. This answer assumes {_join(used, 'and')}."


def assumption_notes(records: list[ToolCallRecord], query: str, said_before: list[str], answer: str = "") -> list[str]:
    """One statement per ambiguous name for which some, but not all, of the countries it could mean were used: which one was assumed, or, when the
    question names them all, which one the answer covers. `said_before`: the user's
    messages, where a full name settles what the short one means. `answer`: the text of a turn that called no tool."""
    query = " ".join(query.split())
    used = set().union(*(named_countries(r) for r in records)) if records else set()
    notes: dict[str, str] = {}
    for written, bare, choices in _AMBIGUOUS:
        named_all = _names_all(written, bare, choices, query)
        if not named_all and not bare.search(query):
            continue
        if not records:
            used_here = [n for n in choices if _full_name(n).search(answer)]
        else:
            used_here = [n for n in choices if country_key(n) in used]
        if named_all:
            if used_here and len(used_here) < len(choices):
                missing = [label for n, label in choices.items() if n not in used_here]
                notes[written.casefold()] = f"This answer covers {_join([choices[n] for n in used_here], 'and')} only, not {_join(missing, 'or')}."
            continue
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


def _names_all(written: str, bare: re.Pattern, choices: dict[str, str], query: str) -> bool:
    """The question names every country the short name could mean: in full, together ("both Koreas"), or as the short name beside the other's full
    one ("Congo and DR Congo")."""
    if _BOTH[written].search(query) or all(_full_name(n).search(query) for n in choices):
        return True
    return any(
        re.search(f"(?:{a}){_AND}(?:{b})", query, re.I)
        for full in (_full_name(n).pattern for n in choices)
        for a, b in ((bare.pattern, full), (full, bare.pattern))
    )


def _full_name(dataset_name: str) -> re.Pattern:
    if dataset_name == "Congo":
        return re.compile(r"(?<!democratic )\brepublic of (?:the )?congo\b|\bcongo[- (]+brazzaville", re.I)
    if dataset_name == "Democratic Republic of Congo":
        return re.compile(r"\bdemocratic republic of (?:the )?congo\b|\bdr congo\b|\bdrc\b|\bcongo[- (]+kinshasa", re.I)
    if dataset_name == "South Korea":
        return re.compile(r"\bsouth korea\b|(?<!people's )(?<!people’s )(?<!peoples )(?<!democratic )\brepublic of korea\b|\brok\b", re.I)
    if dataset_name == "North Korea":
        return re.compile(r"\bnorth korea\b|\bdemocratic people['’]?s republic of korea\b|\bdprk\b|\bd\.p\.r\.k\b", re.I)
    return re.compile(rf"\b{re.escape(dataset_name)}\b", re.I)

"""Country identifier resolution guard (SPEC.md §3.1).

The wrapped API takes plain OWID-canonical country-name strings and silently drops anything
that doesn't match -- fine for a chart with an empty series, worse for an LLM agent that has
no way to notice the drop. This module gives every tool that accepts a country/countries
argument a chance to self-correct instead: exact match (ignoring case) or a common other name,
then a confident fuzzy match, then an explicit "not among the countries in this dataset" error,
with a suggestion only where one is plausible, then (distinct from all of these) a "real country,
wrong scope" error once a resolved name turns out to sit outside the tool's scope.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from mcp.server.mcpserver.exceptions import ToolError
from rapidfuzz import fuzz, process
from rapidfuzz.distance import OSA

from .client import get_client

# A fuzzy score (0-100) must be ABOVE this to auto-resolve without asking. Not "at least": WRatio gives exactly 90
# to any name that is merely contained in a longer one, so "Africa" resolved to Central African Republic and
# "Korea" to North Korea, silently, while this was inclusive.
AUTO_RESOLVE_THRESHOLD = 90

# Other names in everyday use that no spelling comparison can connect to OWID's name. Without them the error below would tell a
# visitor that the USA is not in the dataset. One unambiguous country each ("America" and "Korea" are not here); a target missing from the
# pool being searched is ignored.
ALIASES = {
    "usa": "United States",
    "us": "United States",
    "u.s.": "United States",
    "u.s.a.": "United States",
    "united states of america": "United States",
    "uk": "United Kingdom",
    "u.k.": "United Kingdom",
    "britain": "United Kingdom",
    "great britain": "United Kingdom",
    "uae": "United Arab Emirates",
    "russian federation": "Russia",
    "czech republic": "Czechia",
    "holland": "Netherlands",
    "the netherlands": "Netherlands",
    "burma": "Myanmar",
    "ivory coast": "Cote d'Ivoire",
    "côte d'ivoire": "Cote d'Ivoire",
    "swaziland": "Eswatini",
    "türkiye": "Turkey",
    "turkiye": "Turkey",
    "viet nam": "Vietnam",
    "timor-leste": "East Timor",
    "drc": "Democratic Republic of Congo",
    "dr congo": "Democratic Republic of Congo",
    "democratic republic of the congo": "Democratic Republic of Congo",
    "congo-kinshasa": "Democratic Republic of Congo",
    "republic of the congo": "Congo",
    "republic of congo": "Congo",
    "congo republic": "Congo",
    "congo-brazzaville": "Congo",
    "republic of korea": "South Korea",
    "rok": "South Korea",
    "democratic people's republic of korea": "North Korea",
    "democratic people’s republic of korea": "North Korea",
    "dprk": "North Korea",
    "micronesia": "Micronesia (country)",
}

# A dataset name that people also use for another country: {what was sent: {full name to ask for: dataset name}}. The full names are ALIASES or
# dataset names, so a retry with one resolves.
AMBIGUOUS = {
    "congo": {"Republic of the Congo": "Congo", "Democratic Republic of Congo": "Democratic Republic of Congo"},
}

# Regions and blocs: out of scope for every tool, and never worth a suggestion ("Africa" is not a misspelling of South Africa).
REGIONS = {
    "africa", "sub-saharan africa", "north africa", "asia", "southeast asia", "south asia", "central asia", "europe", "european union", "eu", "oceania",
    "north america", "south america", "latin america", "central america", "middle east", "the middle east", "caribbean", "scandinavia", "world", "the world",
}
_FILLER = {"the", "of", "republic", "and"}

# Longest `countries` list accepted, mirroring api/params.py's MAX_LIST_VALUES. Bounds the fuzzy
# matching here and the one-request-per-country fan-out in get_forecast_comparison.
MAX_COUNTRIES = 250

# Most names a not-in-dataset error lists; a word shared by more countries than this identifies none of them.
MAX_SUGGESTIONS = 4


class CountryResolutionError(ToolError):
    """Raised when a country argument can't be confidently resolved, or resolves to a real
    country outside the requested/tool's scope. The message is meant to be read directly by
    the calling agent, per SPEC.md §3.1 -- it should always suggest a next step. A ToolError
    because the SDK withholds the message of any other exception from the model."""


@dataclass(frozen=True)
class CountryLists:
    """The three scopes list_countries returns (SPEC.md §5), wrapped for resolution use."""

    featured: list[str]
    expanded: list[str]
    sovereign: list[str]

    def pool(self, scope: str) -> list[str]:
        try:
            return {"featured": self.featured, "expanded": self.expanded, "sovereign": self.sovereign}[scope]
        except KeyError:
            raise CountryResolutionError(f"Unknown scope '{scope}' -- use 'featured', 'expanded' or 'sovereign'.") from None


def check_country_count(names: list[str]) -> None:
    """Refuse an over-long `countries` list before any name in it is resolved."""
    if len(names) > MAX_COUNTRIES:
        raise CountryResolutionError(
            f"`countries` has {len(names)} entries; the most allowed is {MAX_COUNTRIES}. "
            "Name fewer countries, or omit the argument."
        )


def resolve_countries(names: list[str], lists: CountryLists, scope: str | None = None) -> list[str]:
    """resolve_country applied to each item of an explicit countries list. The wrapped API
    silently drops any country outside its scoped pool (e.g. a real, out-of-scope country
    filtered out before it ever reaches the response) -- resolving with `scope` set catches
    that case as an explicit case-4 error instead of a silently empty result for that
    country (SPEC.md §3.1, §3.2's "explicit list is never silently trimmed" rule).

    An explicit EMPTY list is rejected too (SPEC.md §3.1 case 5): the wrapped API treats an empty
    `countries` as "not given" and substitutes its own default pool (5 featured countries on
    /historical/timeseries, the whole scope pool on /decade-composition), so passing it through
    would return confident, unrequested data -- and with no scope_note on the explicit-list path.
    Omitting the argument is how a caller asks for a scope pool.

    A list longer than MAX_COUNTRIES is refused before any name is resolved, and the result
    is de-duplicated after resolution in first-seen order, so "United State" and "United States"
    count once (SPEC.md §3.1 case 6)."""
    if not names:
        raise CountryResolutionError(
            "`countries` is an empty list. Omit the argument to use a scope's default pool, "
            "or name at least one country."
        )
    check_country_count(names)
    return list(dict.fromkeys(resolve_country(name, lists, scope=scope, beside=names) for name in names))


def _suggestions(name: str, universe: list[str]) -> list[str]:
    """Names `name` could plausibly stand for: every name that contains all its words ("Korea" -> both Koreas), else the nearest within one
    typing slip (two for a name of six letters or more). Edit distance, not a similarity score: a score rates "South America" closer to South
    Africa (88) than "Chnia" to China (80)."""
    key = name.strip().casefold()
    if key in REGIONS:
        return []
    words = set(re.findall(r"\w+", key)) - _FILLER
    containing = [c for c in universe if words and words <= set(re.findall(r"\w+", c.casefold()))]
    if containing:
        return containing if len(containing) <= MAX_SUGGESTIONS else []
    limit = 2 if len(key) >= 6 else 1
    near = [(d, c) for c in universe if (d := OSA.distance(key, c.casefold())) <= limit]
    best = min((d for d, _ in near), default=None)
    return [c for d, c in near if d == best][:MAX_SUGGESTIONS]


def _not_in_dataset(name: str) -> str:
    return f"'{name}' is not among the countries in this dataset. Call list_countries to see which countries are covered."


def _which_one(name: str, meanings: list[str]) -> str:
    return f"'{name}' could mean more than one country in this dataset. Ask for the one intended by its full name: {', '.join(meanings)}."


def _plain(name: str) -> str:
    return name.strip().casefold().removeprefix("the ").replace(".", "").strip()


def _ambiguous(key: str, universe: list[str], beside: list[str]) -> list[str]:
    """The full names an AMBIGUOUS name could mean; empty when the same list also names the other country ("Congo" beside "Democratic Republic of
    Congo", as in a list copied from list_countries): then it can only be the first."""
    meanings = AMBIGUOUS.get(key, {})
    if not all(target in universe for target in meanings.values()):
        return []
    others = {ALIASES.get(k, k).casefold() for n in beside if (k := _plain(n)) != key}
    return [] if any(t.casefold() in others for t in meanings.values() if t.casefold() != key) else list(meanings)


def match_country(name: str, universe: list[str], beside: list[str] | None = None) -> str:
    """`name` as spelled in `universe`, or a CountryResolutionError. `beside` is the whole list it came in, if any. The error says
    the name is not in the dataset, or could mean several countries, never that the place does not exist: the model repeats it to visitors."""
    key = name.strip().casefold()
    by_key = {c.casefold(): c for c in universe}
    # "The Republic of Korea", "D.P.R.K.", "The Bahamas", "Congo."
    plain = _plain(name)
    if meanings := _ambiguous(plain, universe, beside or []):
        raise CountryResolutionError(_which_one(name, meanings))
    if name in universe:
        return name
    if key in by_key:
        return by_key[key]
    for k in (key, plain):
        if ALIASES.get(k) in universe:
            return ALIASES[k]
    if plain in by_key:
        return by_key[plain]
    if key not in REGIONS:
        match = process.extractOne(name, universe, scorer=fuzz.WRatio)
        if match is not None and match[1] > AUTO_RESOLVE_THRESHOLD:
            return match[0]
    found = _suggestions(name, universe)
    if len(found) > 1:
        raise CountryResolutionError(_which_one(name, found))
    raise CountryResolutionError(_not_in_dataset(name) + (f" Closest name in the dataset: {found[0]}." if found else ""))


async def fetch_country_lists() -> CountryLists:
    """Fetch the current country lists (list_countries' own data source) for tools that
    need to resolve a country argument. No caching -- one HTTP round trip per call, matching
    this server's stateless V1 design (SPEC.md §6.2)."""
    client = get_client()
    data = await client.get("/countries")
    return CountryLists(
        featured=data["featured"],
        expanded=data["expanded"],
        sovereign=data["sovereign"],
    )


def resolve_country(name: str, lists: CountryLists, scope: str | None = None, beside: list[str] | None = None) -> str:
    """Resolve a user-provided country name against the canonical lists.

    Always matches against the full sovereign list first (the widest pool), so a real but
    out-of-scope country reaches the case-4 error below instead of a plain "not found" --
    even for tools with no `scope` argument at all (they still pass one here, fixed to
    whichever pool they search; see get_country_profile/get_forecast in tools/countries.py
    and tools/forecasts.py).
    """
    universe = lists.sovereign or sorted({*lists.expanded, *lists.featured})

    resolved = match_country(name, universe, beside)

    if scope is not None:
        pool = lists.pool(scope)
        if resolved not in pool:
            raise CountryResolutionError(
                f"'{resolved}' exists but is outside '{scope}' scope — retry with a broader scope."
            )

    return resolved

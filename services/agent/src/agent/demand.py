"""Counts of what visitors ask for that the service doesn't have: groups it doesn't recognise, and place names a lookup rejected -- SPEC.md §15.23.

No question text is kept: every name logged comes from a fixed list in this code, never from the visitor's words. What a lookup rejected can be any
phrase the model passed on, and no pattern tells a place from a person's name, so a rejected name on no list is counted as "(other)". This module's logger is deliberately not in tracing.py's list, so a line
carries no trace id.
"""

from __future__ import annotations

import logging
import re

from .assumptions import named_regions
from .places import _REJECTED, listed_places
from .state import ToolCallRecord

logger = logging.getLogger(__name__)

# Groups with no member list in regions.py: the name logged -> how it is written. One that gets a list there comes off this one (a test checks).
GROUPS = {
    "OPEC": r"(?i:opec(?!\+| ?plus))", "OPEC+": r"(?i:opec(?:\+| ?plus))", "NATO": r"NATO|Nato|nato", "African Union": r"(?i:african union)", "Arab League": r"(?i:arab league)",
    "GCC": r"GCC|(?i:gulf (?:states|countries|cooperation council))", "APEC": r"(?i:apec)", "Mercosur": r"(?i:mercosur|mercosul)", "Commonwealth": r"(?i:commonwealth(?! of independent))",
    "CIS": r"CIS|(?i:commonwealth of independent states)", "SCO": r"SCO|(?i:shanghai cooperation organi[sz]ation)", "SAARC": r"(?i:saarc)", "ECOWAS": r"(?i:ecowas)", "USMCA": r"(?i:usmca|nafta)",
    "EEA or EFTA": r"EEA|(?i:efta)", "Eurozone": r"(?i:euro ?zone|euro area)", "Nordic countries": r"(?i:nordics?)", "Baltic states": r"(?i:baltics?)", "Benelux": r"(?i:benelux)", "Visegrad": r"(?i:visegr[aá]d)",
    "Balkans": r"(?i:balkans?)", "Quad": r"(?i:the quad)", "G77": r"(?i:g-?77)", "G8": r"(?i:g-?8)", "BASIC": r"BASIC", "Annex I": r"(?i:(?:non-)?annex (?:i|1|one))",
    "Small island states": r"AOSIS|SIDS|(?i:small island (?:developing )?(?:states|nations|countries))", "Least developed countries": r"LDCs?|(?i:least[- ]developed countries)",
    "Developing countries": r"(?i:(?<!least )(?<!least-)(?<!island )developing (?:countries|nations|world|economies)|global south)", "Developed countries": r"(?i:(?<!least )(?<!least-)developed (?:countries|nations|world|economies)|global north)",
    "Income groups": r"(?i:(?:high|low|middle)[- ]income (?:countries|nations|economies))",
}
# Places the dataset lacks, besides those in places.py. Used only to name them in the log.
PLACES = (
    "Alaska", "California", "Czechoslovakia", "Dubai", "Florida", "Guernsey", "Hawaii", "Isle of Man", "Jersey", "London", "New York",
    "Northern Mariana Islands", "Ontario", "Quebec", "Soviet Union", "Texas", "USSR", "Yugoslavia",
)
_PLACE = {name: re.compile(rf"(?<!\w){name}(?!\w)", re.I) for name in PLACES}
_GROUP = {name: re.compile(rf"(?<!\w)(?:{pattern})(?!\w)") for name, pattern in GROUPS.items()}


def unrecognised_groups(query: str) -> list[str]:
    text = " ".join(query.split())
    return [name for name, pattern in _GROUP.items() if pattern.search(text)]


def rejected_names(records: list[ToolCallRecord]) -> list[str]:
    errors = [str(r.result["error"]) for r in records if isinstance(r.result, dict) and "error" in r.result]
    names = [m[1] for e in errors if (m := _REJECTED.search(e))]
    return list(dict.fromkeys(label for n in names for label in _listed(n) or ["(other)"]))


def _listed(name: str) -> list[str]:
    return listed_places(name) + [p for p, pattern in _PLACE.items() if pattern.search(name)] + unrecognised_groups(name) + list(named_regions(name))


def count(kind: str, names: list[str]) -> None:
    """One line per name per question: `grep -oh "demand .*" <log> | sort | uniq -c | sort -rn` gives the totals."""
    for name in names:
        logger.info("demand kind=%s name=%s", kind, name)

"""Which countries belong to a region a visitor names, and keeping an answer about one inside it -- SPEC.md §15.18.

No tool knows regions, so a model asked about Africa tends to call a world ranking and list China and India. Here a result is cut to the region's
countries before anything is built from it, and an answer that still names a country outside is replaced.

Subregions are the UN Statistics Division's (M49), under the dataset's own names; checked on 2026-12-22 against the published table for every country in the
dataset. The UN places neither Taiwan nor Antarctica: here Taiwan is in East Asia and Antarctica in no region. Blocs are their member countries at
the date beside each list and have to be kept up by hand. A country is in one continent only, the UN's: Egypt in Africa, Russia in Europe, Turkey, Cyprus and
the Caucasus in Asia. "The Middle East", "Central Europe" and "Scandinavia" are not M49 regions; they are separate groups, this file's own choice.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from .assumptions import _SAME_COUNTRY
from .state import ToolCallRecord, WidgetSpec

_SUBREGIONS = {
    "North Africa": "Algeria, Egypt, Libya, Morocco, Sudan, Tunisia",
    "West Africa": "Benin, Burkina Faso, Cape Verde, Cote d'Ivoire, Gambia, Ghana, Guinea, Guinea-Bissau, Liberia, Mali, Mauritania, Niger, Nigeria, Saint Helena, Senegal, Sierra Leone, Togo",
    "East Africa": "Burundi, Comoros, Djibouti, Eritrea, Ethiopia, Kenya, Madagascar, Malawi, Mauritius, Mayotte, Mozambique, Reunion, Rwanda, Seychelles, Somalia, South Sudan, Tanzania, Uganda, Zambia, Zimbabwe",
    "Central Africa": "Angola, Cameroon, Central African Republic, Chad, Congo, Democratic Republic of Congo, Equatorial Guinea, Gabon, Sao Tome and Principe",
    "Southern Africa": "Botswana, Eswatini, Lesotho, Namibia, South Africa",
    "North America": "Bermuda, Canada, Greenland, Saint Pierre and Miquelon, United States",
    "Central America": "Belize, Costa Rica, El Salvador, Guatemala, Honduras, Mexico, Nicaragua, Panama",
    "the Caribbean": "Anguilla, Antigua and Barbuda, Aruba, Bahamas, Barbados, Bonaire Sint Eustatius and Saba, British Virgin Islands, Cuba, Curacao, Dominica, Dominican Republic, Grenada, Guadeloupe, Haiti, Jamaica, Martinique, Montserrat, Saint Kitts and Nevis, Saint Lucia, Saint Vincent and the Grenadines, Sint Maarten (Dutch part), Trinidad and Tobago, Turks and Caicos Islands",
    "South America": "Argentina, Bolivia, Brazil, Chile, Colombia, Ecuador, French Guiana, Guyana, Paraguay, Peru, Suriname, Uruguay, Venezuela",
    "Central Asia": "Kazakhstan, Kyrgyzstan, Tajikistan, Turkmenistan, Uzbekistan",
    "East Asia": "China, Hong Kong, Japan, Macao, Mongolia, North Korea, South Korea, Taiwan",
    "Southeast Asia": "Brunei, Cambodia, East Timor, Indonesia, Laos, Malaysia, Myanmar, Philippines, Singapore, Thailand, Vietnam",
    "South Asia": "Afghanistan, Bangladesh, Bhutan, India, Iran, Maldives, Nepal, Pakistan, Sri Lanka",
    "Western Asia": "Armenia, Azerbaijan, Bahrain, Cyprus, Georgia, Iraq, Israel, Jordan, Kuwait, Lebanon, Oman, Palestine, Qatar, Saudi Arabia, Syria, Turkey, United Arab Emirates, Yemen",
    "Eastern Europe": "Belarus, Bulgaria, Czechia, Hungary, Moldova, Poland, Romania, Russia, Slovakia, Ukraine",
    "Northern Europe": "Denmark, Estonia, Faroe Islands, Finland, Iceland, Ireland, Latvia, Lithuania, Norway, Sweden, United Kingdom",
    "Southern Europe": "Albania, Andorra, Bosnia and Herzegovina, Croatia, Greece, Italy, Malta, Montenegro, North Macedonia, Portugal, San Marino, Serbia, Slovenia, Spain, Vatican",
    "Western Europe": "Austria, Belgium, France, Germany, Liechtenstein, Luxembourg, Monaco, Netherlands, Switzerland",
    "Oceania": "Australia, Christmas Island, Cook Islands, Fiji, French Polynesia, Kiribati, Marshall Islands, Micronesia (country), Nauru, New Caledonia, New Zealand, Niue, Palau, Papua New Guinea, Samoa, Solomon Islands, Tonga, Tuvalu, Vanuatu, Wallis and Futuna",
    "Antarctica": "Antarctica",
}
_SUB = {k: frozenset(v.split(", ")) for k, v in _SUBREGIONS.items()}


def _of(*names: str, extra: str = "") -> frozenset[str]:
    return frozenset().union(*(_SUB[n] for n in names)) | (frozenset(extra.split(", ")) if extra else frozenset())


_AFRICA = _of("North Africa", "West Africa", "East Africa", "Central Africa", "Southern Africa")
_EUROPE = _of("Eastern Europe", "Northern Europe", "Southern Europe", "Western Europe")
_EU = "Austria, Belgium, Bulgaria, Croatia, Cyprus, Czechia, Denmark, Estonia, Finland, France, Germany, Greece, Hungary, Ireland, Italy, Latvia, Lithuania, Luxembourg, Malta, Netherlands, Poland, Portugal, Romania, Slovakia, Slovenia, Spain, Sweden"
_G7 = "Canada, France, Germany, Italy, Japan, United Kingdom, United States"
# Bloc -> (when its list was last checked, the member countries the dataset has). Confirmed members only: Saudi Arabia was invited to BRICS and is
# counted by some of its presidencies, but had not confirmed joining. The G20's other two members, the EU and the African Union, are not countries.
BLOCS: dict[str, tuple[str, frozenset[str]]] = {
    "the European Union": ("2026-12-22", frozenset(_EU.split(", "))),
    "the G7": ("2026-12-22", frozenset(_G7.split(", "))),
    "the G20": ("2026-12-22", frozenset(f"{_G7}, Argentina, Australia, Brazil, China, India, Indonesia, Mexico, Russia, Saudi Arabia, South Africa, South Korea, Turkey".split(", "))),
    "BRICS": ("2026-12-22", frozenset("Brazil, Russia, India, China, South Africa, Egypt, Ethiopia, Indonesia, Iran, United Arab Emirates".split(", "))),
    "the OECD": (
        "2026-12-22",
        frozenset(
            f"{_G7}, Australia, Austria, Belgium, Chile, Colombia, Costa Rica, Czechia, Denmark, Estonia, Finland, Greece, Hungary, Iceland, Ireland, Israel, Latvia, Lithuania, Luxembourg, Mexico, "
            "Netherlands, New Zealand, Norway, Poland, Portugal, Slovakia, Slovenia, South Korea, Spain, Sweden, Switzerland, Turkey".split(", ")
        ),
    ),
    "ASEAN": ("2026-12-22", _of("Southeast Asia")),
}
MEMBERS: dict[str, frozenset[str]] = {
    **{k: v for k, v in _SUB.items() if k not in ("Western Asia", "Antarctica")},
    "Sub-Saharan Africa": _AFRICA - _of("North Africa"),
    "Africa": _AFRICA,
    "Asia": _of("Central Asia", "East Asia", "Southeast Asia", "South Asia", "Western Asia"),
    "Europe": _EUROPE,
    "Central Europe": frozenset("Austria, Croatia, Czechia, Germany, Hungary, Liechtenstein, Poland, Slovakia, Slovenia, Switzerland".split(", ")),
    "North America": _of("North America", "Central America", "the Caribbean"),
    "Latin America": _of("Central America", "the Caribbean", "South America"),
    "the Middle East": _of("Western Asia", extra="Egypt, Iran") - {"Armenia", "Azerbaijan", "Georgia"},
    "Scandinavia": frozenset({"Denmark", "Finland", "Iceland", "Norway", "Sweden", "Faroe Islands"}),
    **{name: members for name, (_, members) in BLOCS.items()},
}
COUNTRIES = frozenset().union(*_SUB.values())
_OWN = ("the Middle East", "Central Europe", "Scandinavia")  # not UN regions: see the top of this file
_ALIASES = {
    "usa": "United States", "u.s.": "United States", "united states of america": "United States", "uk": "United Kingdom", "u.k.": "United Kingdom", "britain": "United Kingdom",
    "czech republic": "Czechia", "ivory coast": "Cote d'Ivoire", "côte d'ivoire": "Cote d'Ivoire", "dr congo": "Democratic Republic of Congo", "drc": "Democratic Republic of Congo",
    "democratic republic of the congo": "Democratic Republic of Congo", "republic of the congo": "Congo", "swaziland": "Eswatini", "türkiye": "Turkey", "burma": "Myanmar",
    "cabo verde": "Cape Verde", "timor-leste": "East Timor", "uae": "United Arab Emirates", "macau": "Macao", "holland": "Netherlands", "u.s.a.": "United States", "d.p.r.k.": "North Korea", "r.o.k.": "South Korea", "d.r. congo": "Democratic Republic of Congo",
}
_BY_NAME = {c.casefold(): c for c in COUNTRIES}
# "us" is left to _US below, which needs capitals: "tell us".
_BY_NAME |= _ALIASES | {alias: _BY_NAME[name] for alias, name in _SAME_COUNTRY.items() if alias != "us"}
_NAME = re.compile(rf"(?<!\w)(?:{'|'.join(re.escape(n) for n in sorted(_BY_NAME, key=len, reverse=True))})(?!\w)", re.I)
_US = re.compile(r"(?<!\w)US(?!\w)")  # capitals only: "tell us"
_ROW_NAME = ("country", "name", "entity")
# A world ranking still says something true once cut to a region: who in it is among the biggest. Any other result that mixes in outsiders is left out whole,
# since its totals and shares were worked out with them.
_RANKINGS = ("get_top_emitters", "get_emissions_change_summary")
_CUTTABLE = (*_RANKINGS, "get_historical_emissions")
# About the planet or the method, and labelled so: fine beside a region's figures. Any other result that names no country is a total over some set of
# countries (the gas mix of all sovereign countries, a scenario for the featured ten), which a reader would take for the region's.
_WORLDWIDE = (
    "get_co2_concentration", "get_temperature_anomaly", "get_emissions_temperature_relationship", "get_scenario_temperature", "get_correlation_metadata", "get_methodology_notes", "list_countries",
)
_WORLD = re.compile(r"\b(?:world|global)", re.I)


def countries_in(text: str) -> set[str]:
    found = {_BY_NAME[m.group().casefold()] for m in _NAME.finditer(text.replace("’", "'"))}
    return found | ({"United States"} if _US.search(text) else set())


def _country(value: Any) -> str | None:
    """The dataset's name for a string that is a country's name: call arguments may hold "USA"."""
    if not isinstance(value, str):
        return None
    key = value.strip().casefold().replace("’", "'").removeprefix("the ")
    return "United States" if key == "us" else _BY_NAME.get(key)


def allowed_countries(regions: list[str], query: str) -> frozenset[str]:
    """The named regions' countries, and any the visitor named themselves ("compare Africa with China")."""
    return frozenset().union(*(MEMBERS[r] for r in regions)) | countries_in(query)


def region_label(regions: list[str], query: str) -> str:
    """What a cut result covers, in words: the regions, then any country outside them that the visitor named."""
    names = [*regions, *sorted(countries_in(query) - frozenset().union(*(MEMBERS[r] for r in regions)))]
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _names_a_country(value: Any) -> bool:
    if isinstance(value, dict):
        return any(_country(k) or _names_a_country(v) for k, v in value.items())
    if isinstance(value, list):
        return any(_names_a_country(v) for v in value)
    return _country(value) is not None


def _row_country(row: Any) -> str | None:
    if isinstance(row, dict):
        for key in _ROW_NAME:
            if isinstance(row.get(key), str) and row[key] in COUNTRIES:
                return row[key]
    return None


def _outsiders(value: Any, allowed: frozenset[str]) -> bool:
    if isinstance(value, dict):
        return any(_outsiders(v, allowed) or _outsiders(k, allowed) for k, v in value.items())
    if isinstance(value, list):
        return any(_outsiders(v, allowed) for v in value)
    return (_country(value) or next(iter(allowed))) not in allowed


def keep_region(records: list[ToolCallRecord], allowed: frozenset[str], query: str = "") -> list[tuple[ToolCallRecord, bool]]:
    """`records` without the countries outside `allowed`, each with whether it was cut. A result with nothing left is dropped. Never changes the input."""
    kept = []
    for record in records:
        failed = isinstance(record.result, dict) and "error" in record.result
        if not failed and record.tool_name not in _WORLDWIDE and not _WORLD.search(query) and not _names_a_country([record.result, record.args]):
            continue
        if not isinstance(record.result, dict) or failed or not _outsiders([record.result, record.args], allowed):
            kept.append((record, False))
            continue
        if record.tool_name not in _CUTTABLE:
            continue
        rows_left = 0
        result = dict(record.result)
        for key, rows in record.result.items():
            if isinstance(rows, list) and any(_row_country(r) for r in rows):
                result[key] = [r for r in rows if _row_country(r) is None or _row_country(r) in allowed]
                rows_left += sum(_row_country(r) is not None for r in result[key])
        if rows_left:
            kept.append((record.model_copy(update={"result": result}), True))
    return kept


def label_cut(widget: WidgetSpec, record: ToolCallRecord, original: ToolCallRecord, region: str) -> None:
    """Title and summary of a widget whose countries were cut to a region: the tool's own ones describe the whole world."""
    r = record.result
    if record.tool_name == "get_top_emitters":
        widget.title = f"{region}: countries among the world's top {len(original.result.get('emitters') or [])} emitters ({r.get('year')})"
    elif record.tool_name == "get_emissions_change_summary":
        n = sum(len(original.result.get(k) or []) for k in ("top_increases", "top_decreases"))
        widget.title = f"{region}: countries among the world's {n} biggest movers since {r.get('baseline_year')}"
    else:
        widget.title = f"Historical emissions – {region}"
    if widget.summary and record.tool_name in _RANKINGS:
        world = ("n_ranked", "top_n_share_pct", "total_mt", "top_n", "countries_with_data", "increased_count", "decreased_count")
        widget.summary = {k: v for k, v in widget.summary.items() if k not in world} | {
            "covers": f"{region}, and only the countries that are among the world's biggest; other countries in the region are not shown"
        }


def classification_note(regions: list[str]) -> str | None:
    """The fixed sentence saying whose list of countries a region answer uses. The UN has no list for the Middle East, Central Europe or Scandinavia, and a
    bloc is its members, so for those it says so instead."""
    blocs = [r for r in regions if r in BLOCS]
    own = [r for r in regions if r in _OWN]
    out = ["Regions follow the UN's geographic classification (M49)."] if len(blocs) + len(own) < len(regions) else []
    out += [f"The UN classification has no region called {r[4:] if r.startswith('the ') else r}: the countries counted in it are this service's own choice." for r in own]
    for r in blocs:
        checked = date.fromisoformat(BLOCS[r][0])
        out.append(f"{r[0].upper()}{r[1:]}: member countries as of {checked.day} {checked:%B %Y}.")
    return " ".join(out) or None


def region_fallback(region: str) -> str:
    return f"There is no single figure for {region} here, only figures for individual countries. Tell me which countries in {region} you are interested in, and I can show theirs."

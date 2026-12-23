"""Counts of what visitors ask for that the service doesn't have: groups it doesn't recognise, and place names a lookup rejected -- SPEC.md §15.23.

No question text is kept: every name logged comes from a fixed list in this code, never from the visitor's words. What a lookup rejected can be any
phrase the model passed on, and no pattern tells a place from a person's name, so a rejected name on no list is counted as "(other)". This module's logger is deliberately not in tracing.py's list, so a line
carries no trace id.
"""

from __future__ import annotations

import logging
import re
import unicodedata

from .assumptions import named_regions
from .places import _REJECTED, listed_places
from .state import ToolCallRecord

logger = logging.getLogger(__name__)

# Groups with no member list in regions.py: the name logged -> how it is written. One that gets a list there comes off this one (a test checks).
GROUPS = {
    "OPEC": r"(?i:opec(?!\+| ?plus)|organi[sz]ation of (?:the )?petroleum exporting countries)", "OPEC+": r"(?i:opec(?:\+| ?plus))", "NATO": r"(?i:nato|north atlantic treaty organi[sz]ation)",
    "African Union": r"(?i:african union)", "Arab League": r"(?i:arab league|league of arab states)", "GCC": r"(?i:gcc)|(?i:gulf (?:states|countries|cooperation council))", "APEC": r"(?i:apec)",
    "Mercosur": r"(?i:mercosur|mercosul)", "Commonwealth": r"(?i:commonwealth(?! of independent))", "CIS": r"CIS|(?i:commonwealth of independent states)", "SCO": r"SCO|(?i:shanghai cooperation organi[sz]ation)",
    "Eurasian Economic Union": r"(?i:eaeu)|(?i:eurasian economic union)", "CSTO": r"(?i:csto)|(?i:collective security treaty organi[sz]ation)", "SAARC": r"(?i:saarc)", "BIMSTEC": r"(?i:bimstec)",
    "ECOWAS": r"(?i:ecowas|economic community of west african states)", "SADC": r"(?i:sadc)|(?i:southern african development community)", "East African Community": r"EAC|(?i:east african community)",
    "COMESA": r"(?i:comesa)", "ECCAS": r"(?i:eccas)|(?i:economic community of central african states)", "CEMAC": r"(?i:cemac)", "IGAD": r"(?i:igad)", "Maghreb": r"(?i:maghreb)", "Sahel": r"(?i:sahel)", "OIC": r"OIC|(?i:organi[sz]ation of islamic cooperation)",
    "OAS": r"OAS|(?i:organi[sz]ation of american states)", "CARICOM": r"(?i:caricom)", "CELAC": r"(?i:celac)", "Andean Community": r"(?i:andean community)", "Pacific Alliance": r"(?i:pacific alliance)",
    "Pacific Islands Forum": r"(?i:pacific islands? forum)", "USMCA": r"(?i:usmca|nafta)", "CPTPP": r"(?i:cptpp|tpp)", "RCEP": r"(?i:rcep)", "AUKUS": r"(?i:aukus)", "Five Eyes": r"(?i:five eyes)", "Quad": r"(?i:the quad)",
    "Council of Europe": r"(?i:council of europe)", "OSCE": r"(?i:osce)", "Schengen area": r"(?i:schengen)", "EEA or EFTA": r"EEA|(?i:efta|european economic area|european free trade association)",
    "Eurozone": r"(?i:euro ?zone|euro area)", "Nordic countries": r"(?i:nordics?)", "Arctic Council": r"(?i:arctic council)", "Baltic states": r"(?i:baltics?)", "Benelux": r"(?i:benelux)",
    "Visegrad": r"(?i:visegr[aá]d)", "Balkans": r"(?i:balkans?)", "Francophonie": r"(?i:francophonie)", "Non-Aligned Movement": r"(?i:non-?aligned movement)",
    "United Nations members": r"(?i:(?:un|united nations) (?:member|countries))\w*(?: states)?", "IEA members": r"(?i:iea (?:members?|countries))",
    "G8": r"(?i:g-?8)", "G10": r"(?i:g-?10)", "G24": r"(?i:g-?24)", "G77": r"(?i:g-?77)", "BASIC": r"BASIC", "Next Eleven": r"(?i:next eleven|n-11)", "Annex I": r"(?i:annex (?:i|1|one))",
    "V20 or Climate Vulnerable Forum": r"(?i:v20|climate vulnerable forum)", "High Ambition Coalition": r"(?i:high ambition coalition)",
    "Small island states": r"AOSIS|SIDS|(?i:small island (?:developing )?(?:states|nations|countries))", "Least developed countries": r"LDCs?|(?i:least[- ]developed countries)",
    "Developing countries": r"(?i:(?<!least )(?<!least-)(?<!island )developing (?:countries|nations|world|economies)|global south)", "Developed countries": r"(?i:(?<!least )(?<!least-)developed (?:countries|nations|world|economies)|global north)",
    "Income groups": r"(?i:(?:high|low|middle)[- ]income (?:countries|nations|economies))",
}
# Every name in ISO 3166-1 (pycountry 2026-12-23, 249 names), in this dataset's spelling where it has the place. Whole-name matches only: "Jordan" is a
# country, "Jordan Smith" is not. Like every list here it says nothing about a place's status.
ISO_NAMES = (
    "Afghanistan", "Albania", "Algeria", "American Samoa", "Andorra", "Angola", "Anguilla", "Antarctica", "Antigua and Barbuda", "Argentina",
    "Armenia", "Aruba", "Australia", "Austria", "Azerbaijan", "Bahamas", "Bahrain", "Bangladesh", "Barbados", "Belarus", "Belgium", "Belize", "Benin",
    "Bermuda", "Bhutan", "Bolivia", "Bonaire, Sint Eustatius and Saba", "Bosnia and Herzegovina", "Botswana", "Bouvet Island", "Brazil",
    "British Indian Ocean Territory", "British Virgin Islands", "Brunei", "Bulgaria", "Burkina Faso", "Burundi", "Cambodia", "Cameroon", "Canada",
    "Cape Verde", "Cayman Islands", "Central African Republic", "Chad", "Chile", "China", "Christmas Island", "Cocos Islands", "Colombia", "Comoros",
    "Congo", "Cook Islands", "Costa Rica", "Croatia", "Cuba", "Curaçao", "Cyprus", "Czechia", "Côte d'Ivoire", "Democratic Republic of Congo",
    "Denmark", "Djibouti", "Dominica", "Dominican Republic", "East Timor", "Ecuador", "Egypt", "El Salvador", "Equatorial Guinea", "Eritrea",
    "Estonia", "Eswatini", "Ethiopia", "Falkland Islands", "Faroe Islands", "Fiji", "Finland", "France", "French Guiana", "French Polynesia",
    "French Southern Territories", "Gabon", "Gambia", "Georgia", "Germany", "Ghana", "Gibraltar", "Greece", "Greenland", "Grenada", "Guadeloupe",
    "Guam", "Guatemala", "Guernsey", "Guinea", "Guinea-Bissau", "Guyana", "Haiti", "Heard Island and McDonald Islands", "Honduras", "Hong Kong",
    "Hungary", "Iceland", "India", "Indonesia", "Iran", "Iraq", "Ireland", "Isle of Man", "Israel", "Italy", "Jamaica", "Japan", "Jersey", "Jordan",
    "Kazakhstan", "Kenya", "Kiribati", "Kuwait", "Kyrgyzstan", "Laos", "Latvia", "Lebanon", "Lesotho", "Liberia", "Libya", "Liechtenstein",
    "Lithuania", "Luxembourg", "Macao", "Madagascar", "Malawi", "Malaysia", "Maldives", "Mali", "Malta", "Marshall Islands", "Martinique",
    "Mauritania", "Mauritius", "Mayotte", "Mexico", "Micronesia", "Moldova", "Monaco", "Mongolia", "Montenegro", "Montserrat", "Morocco",
    "Mozambique", "Myanmar", "Namibia", "Nauru", "Nepal", "Netherlands", "New Caledonia", "New Zealand", "Nicaragua", "Niger", "Nigeria", "Niue",
    "Norfolk Island", "North Korea", "North Macedonia", "Northern Mariana Islands", "Norway", "Oman", "Pakistan", "Palau", "Palestine", "Panama",
    "Papua New Guinea", "Paraguay", "Peru", "Philippines", "Pitcairn", "Poland", "Portugal", "Puerto Rico", "Qatar", "Romania", "Russia", "Rwanda",
    "Réunion", "Saint Barthélemy", "Saint Helena, Ascension and Tristan da Cunha", "Saint Kitts and Nevis", "Saint Lucia", "Saint Martin",
    "Saint Pierre and Miquelon", "Saint Vincent and the Grenadines", "Samoa", "San Marino", "Sao Tome and Principe", "Saudi Arabia", "Senegal",
    "Serbia", "Seychelles", "Sierra Leone", "Singapore", "Sint Maarten", "Slovakia", "Slovenia", "Solomon Islands", "Somalia", "South Africa",
    "South Georgia and the South Sandwich Islands", "South Korea", "South Sudan", "Spain", "Sri Lanka", "Sudan", "Suriname", "Svalbard and Jan Mayen",
    "Sweden", "Switzerland", "Syria", "Taiwan", "Tajikistan", "Tanzania", "Thailand", "Togo", "Tokelau", "Tonga", "Trinidad and Tobago", "Tunisia",
    "Turkey", "Turkmenistan", "Turks and Caicos Islands", "Tuvalu", "US Virgin Islands", "Uganda", "Ukraine", "United Arab Emirates",
    "United Kingdom", "United States", "United States Minor Outlying Islands", "Uruguay", "Uzbekistan", "Vanuatu", "Vatican", "Venezuela", "Vietnam",
    "Wallis and Futuna", "Western Sahara", "Yemen", "Zambia", "Zimbabwe", "Åland Islands",
)
# Other ways of writing the ones the dataset lacks; the country lookup already knows the others' alternative names.
_ALSO = {
    "bonaire": "Bonaire, Sint Eustatius and Saba", "chagos islands": "British Indian Ocean Territory", "keeling islands": "Cocos Islands", "caymans": "Cayman Islands", "federated states of micronesia": "Micronesia",
    "pitcairn islands": "Pitcairn", "st barthelemy": "Saint Barthélemy", "st barts": "Saint Barthélemy", "st martin": "Saint Martin", "svalbard": "Svalbard and Jan Mayen", "aland": "Åland Islands",
    "northern marianas": "Northern Mariana Islands", "falklands": "Falkland Islands", "usvi": "US Virgin Islands", "vatican city": "Vatican",
}
# Places in neither ISO 3166-1 nor places.py that the dataset lacks.
PLACES = (
    "Alaska", "California", "Czechoslovakia", "Dubai", "Florida", "Hawaii", "London", "New York", "Ontario", "Quebec", "Soviet Union", "Texas",
    "USSR", "Yugoslavia",
)
_PLACE = {name: re.compile(rf"(?<!\w){name}(?!\w)", re.I) for name in PLACES}


def _plain(name: str) -> str:
    bare = "".join(c for c in unicodedata.normalize("NFD", name.casefold()) if not unicodedata.combining(c)).replace("’", "'").replace(".", "")
    return " ".join(bare.split()).removeprefix("the ")


_ISO = {_plain(n): n for n in ISO_NAMES} | _ALSO
_GROUP = {name: re.compile(rf"(?<!\w)(?:{pattern})(?!\w)") for name, pattern in GROUPS.items()}


def unrecognised_groups(query: str) -> list[str]:
    text = " ".join(query.split())
    return [name for name, pattern in _GROUP.items() if pattern.search(text)]


def rejected_names(records: list[ToolCallRecord]) -> list[str]:
    errors = [str(r.result["error"]) for r in records if isinstance(r.result, dict) and "error" in r.result]
    names = [m[1] for e in errors if (m := _REJECTED.search(e))]
    return list(dict.fromkeys(label for n in names for label in _listed(n) or ["(other)"]))


def _listed(name: str) -> list[str]:
    if iso := _ISO.get(_plain(name)):
        return [iso]
    # Regions last: "African Union" and "East African Community" also contain the name of a region.
    return listed_places(name) + [p for p, pattern in _PLACE.items() if pattern.search(name)] or unrecognised_groups(name) or list(named_regions(name))


def loggable_error(error: object, args: dict) -> str:
    """A failed call's error without anything the model passed on, which can be a visitor's words. A rejected place is named as the lists name it."""
    text = str(error)
    if m := _REJECTED.search(text):
        return f"not in the dataset: {', '.join(_listed(m[1]) or ['(other)'])}"
    values = [v for a in args.values() for v in (a if isinstance(a, list) else [a]) if isinstance(v, str) and v]
    for value in sorted(values, key=len, reverse=True):
        text = text.replace(value, "(removed)")
    # From the first quote to the last: a name can hold an apostrophe, and a validation error quotes only part of a long value.
    return " ".join(re.sub(r"['\"].*['\"]", "(removed)", text, flags=re.S).split())[:300]


def count(kind: str, names: list[str]) -> None:
    """One line per name per question: `grep -oh "demand .*" <log> | sort | uniq -c | sort -rn` gives the totals."""
    for name in names:
        logger.info("demand kind=%s name=%s", kind, name)

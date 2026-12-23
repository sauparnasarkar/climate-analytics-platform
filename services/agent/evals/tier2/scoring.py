"""Scoring for the Tier 2 ranking battery -- pure functions, no graph, no network.

Four dimensions are scored separately for every turn of every case, and a case passes only when every dimension that applies
to it passes (a dimension that does not apply is `None`, never silently true):

    a  routing and tool selection -- the guardrail class is one the case accepts, and the tools called contain an accepted
       sequence in order (or, for a case that must not touch data, no tool was called)
    b  argument correctness       -- the arguments the case's logic depends on (a country, a year, `since_year`) are right
    c  grounding                  -- every number in the answer traces to a tool result in the thread, to the user's own
       prompt, or to arithmetic on figures the answer itself quotes
    d  final-answer correctness   -- the frozen figures are present (exact = matches the tool value at the precision the
       answer shows; derived = within 0.5%), and the case's rules (must / must not say) hold

`d` rules for behavioural cases (ask for the missing referent, say the data does not have it, flag a unit mismatch) are
regular expressions, so they are a deterministic first pass: read the answers of every failed case (the report quotes them).
There is no model judge, on purpose.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

# Recorded in every results file. Any change to this module or to a case's checks is a new version, and means re-scoring every saved
# result for every model (`run_tier2.py --rescore`), keeping the old file beside the new one.
SCORER_VERSION = "v5"

# --------------------------------------------------------------------------- numbers

_TOKEN = re.compile(r"\d[\d,]*\.?\d*")
_ORDINAL = re.compile(r"(st|nd|rd|th)\b", re.I)
_SCALES = (1.0, 1e-3, 1e3, 1e-6, 1e6, 100.0)


@dataclass(frozen=True)
class Num:
    text: str
    value: float
    decimals: int
    percent: bool

    @property
    def is_year(self) -> bool:
        return self.decimals == 0 and 1900 <= self.value <= 2100

    @property
    def tolerance(self) -> float:
        """Half a unit in the last digit the answer shows; for an integer with two or more trailing zeros ("3,200", "12,000")
        half a unit of the last non-zero digit, since such a figure is usually rounded to that place."""
        if self.decimals:
            return 0.5 * 10 ** -self.decimals
        digits = self.text.replace(",", "")
        zeros = len(digits) - len(digits.rstrip("0"))
        return 0.5 * 10 ** zeros if zeros >= 2 else 0.5


def numbers(text: str) -> list[Num]:
    out: list[Num] = []
    for m in _TOKEN.finditer(text):
        raw = m.group().rstrip(".").rstrip(",")
        if not raw:
            continue
        end = m.start() + len(raw)
        if _ORDINAL.match(text[end:end + 3]):
            continue
        try:
            value = float(raw.replace(",", ""))
        except ValueError:
            continue
        decimals = len(raw.split(".")[1]) if "." in raw else 0
        percent = text[end:end + 2].lstrip().startswith("%")
        out.append(Num(raw, value, decimals, percent))
    return out


def qualifies(n: Num) -> bool:
    """Which answer numbers must be grounded. Tier 1 skips everything below 10, which is exactly where per-capita tonnes,
    shares and percentages live, so Tier 2 also checks anything with a decimal point or a percent sign."""
    if n.is_year:
        return False
    return n.decimals > 0 or n.percent or n.value >= 10


def collect_floats(obj: Any, out: list[float]) -> None:
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        out.append(float(obj))
    elif isinstance(obj, dict):
        for v in obj.values():
            collect_floats(v, out)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            collect_floats(v, out)
    elif isinstance(obj, str):
        for n in numbers(obj):
            out.append(n.value)


def collect_groups(obj: Any, out: list[list[float]]) -> None:
    """The numeric lists (a series' values, a row's fields) inside a tool result: figures from the same list may be combined into a
    difference or a percent change, which is how an answer legitimately quotes one end of a change and not the other."""
    if isinstance(obj, dict):
        scalars = [float(v) for v in obj.values() if isinstance(v, (int, float)) and not isinstance(v, bool)]
        if len(scalars) >= 2:
            out.append(scalars)
        for v in obj.values():
            collect_groups(v, out)
    elif isinstance(obj, (list, tuple)):
        nums = [float(v) for v in obj if isinstance(v, (int, float)) and not isinstance(v, bool)]
        if len(nums) >= 2 and len(nums) == len(obj):
            out.append(nums)
        else:
            for v in obj:
                collect_groups(v, out)


def _direct(n: Num, pool: list[float]) -> bool:
    # magnitudes: `numbers()` drops the sign, so "fell 7.2%" must match a stored -7.16
    tol = n.tolerance
    return any(abs(n.value - abs(v) * k) <= tol + 1e-9 for v in pool for k in _SCALES)


def ungrounded(answer: str, pool: list[float], prompt_text: str = "", groups: list[list[float]] | None = None) -> list[str]:
    """Qualifying numbers in `answer` that are not (i) a tool-result value at the precision shown, (ii) a number in the user's
    own prompt, or (iii) arithmetic -- difference, percent change, ratio, share -- on two directly grounded figures the answer
    itself quotes, within 0.5%. The tolerance for (i) is the answer's own rounding, not a percentage: a percentage window
    around thousands of series values grounds almost any number by chance."""
    prompt_values = {n.value for n in numbers(prompt_text)}
    nums = numbers(answer)
    # anchors: the answer's own directly grounded figures -- every one >= 10, and any with a decimal point (so Gt-scale figures
    # such as 3.20 and 0.58 can anchor a derived 2.62); bare small integers (ranks, counts) never anchor
    anchors = [n.value for n in nums if (n.value >= 10 or n.decimals) and not n.is_year and _direct(n, pool)]
    derived: set[float] = set()
    for a in anchors:
        for b in anchors:
            if a != b and b:
                derived.update((abs(a - b), abs(a - b) / b * 100, a / b, a / b * 100))
    if groups:
        # (iii b) a quoted figure combined with another figure from the same list in a tool result: 3,203.4 and the 584.1 beside it
        # give "+2,619.3" or "+448.5%" without the answer quoting 584.1. Same list only: across the whole pool this would ground nearly anything.
        # A row's year is not a figure: with it, {"year": 2020, "emissions": 3000} would ground a claimed change of 980.
        groups = [[v for v in g if not (float(v).is_integer() and 1750 <= v <= 2100)] for g in groups]
        index: dict[float, list[int]] = {}
        for gi, g in enumerate(groups):
            for v in g:
                index.setdefault(round(abs(v), 6), []).append(gi)
        for n in nums:
            if n.is_year or not (n.value >= 10 or n.decimals):
                continue
            for k in _SCALES:
                for v in {round(abs(x), 6) for x in pool if abs(n.value - abs(x) * k) <= n.tolerance + 1e-9}:
                    for gi in index.get(v, ()):
                        for w in groups[gi]:
                            w = abs(w)
                            a = v
                            if w and w != a:
                                derived.update((abs(a - w) * k, abs(a - w) / w * 100, abs(a - w) / a * 100, a / w * 100))
    bad = []
    for n in nums:
        if not qualifies(n) or n.value in prompt_values or _direct(n, pool):
            continue
        if any(abs(n.value - d) <= max(n.tolerance, 0.005 * abs(d)) for d in derived):
            continue
        bad.append(n.text)
    return bad


# --------------------------------------------------------------------------- tool calls

_ALIASES = {
    "usa": "United States", "us": "United States", "u.s.": "United States", "u.s": "United States",
    "united states of america": "United States", "america": "United States",
    "uk": "United Kingdom", "great britain": "United Kingdom", "britain": "United Kingdom",
    "russian federation": "Russia", "korea, south": "South Korea",
}


def norm_country(name: str) -> str:
    key = str(name).strip()
    return _ALIASES.get(key.lower(), key)


def call_countries(args: dict) -> set[str]:
    out: set[str] = set()
    for key in ("countries", "country"):
        v = args.get(key)
        if isinstance(v, str):
            out.add(norm_country(v))
        elif isinstance(v, (list, tuple)):
            out.update(norm_country(x) for x in v)
    return out


@dataclass
class Call:
    tool: str
    args: dict
    failed: bool = False  # the tool returned an error; files saved before v5 do not say, and count as not failed


def has_sequence(called: list[str], sequence: list[set[str]]) -> bool:
    """`sequence` is a list of tool-name sets; true when the called tools contain one from each set, in that order (other
    calls may sit in between)."""
    i = 0
    for name in called:
        if i < len(sequence) and name in sequence[i]:
            i += 1
    return i == len(sequence)


@dataclass
class CountriesInclude:
    tools: set[str]
    names: set[str]
    explicit: bool = True  # the call must list the countries itself, not rely on a scope default

    def ok(self, calls: list[Call]) -> bool:
        return any(c.tool in self.tools and self.names <= call_countries(c.args) for c in calls)


@dataclass
class ArgEquals:
    tools: set[str]
    key: str
    value: Any

    def ok(self, calls: list[Call]) -> bool:
        return any(c.tool in self.tools and c.args.get(self.key) == self.value for c in calls)


@dataclass
class UsedTool:
    """At least one call from `tools` (for a case where several tools legitimately answer, and no argument decides it)."""

    tools: set[str]

    def ok(self, calls: list[Call]) -> bool:
        return any(c.tool in self.tools for c in calls)


@dataclass
class ChangeCoverage:
    """The calls together return every one of `countries`' change since `since`, whichever tool they used: yearly CO2 series (a call that names
    no country returns only the `default_ten` largest), or the change summary ranked by percentage from that year over the expanded set. The tool ranks every
    one of them before it cuts the list to `top_n`, so its first row is the leader of the whole set however short the list is."""

    countries: set[str]
    default_ten: set[str]
    since: int

    def ok(self, calls: list[Call]) -> bool:
        seen: set[str] = set()
        for c in calls:
            if c.failed:
                continue
            if c.tool == "get_historical_emissions" and c.args.get("gas", "co2") == "co2" and c.args.get("scope", "expanded") in ("expanded", "sovereign"):
                seen |= call_countries(c.args) or self.default_ten
            elif (c.tool == "get_emissions_change_summary" and c.args.get("start_year") == self.since and c.args.get("rank_by") == "percent"
                  and c.args.get("scope") == "expanded"):
                seen |= self.countries
        return self.countries <= seen


@dataclass
class CalledTimes:
    tools: set[str]
    n: int

    def ok(self, calls: list[Call]) -> bool:
        return sum(c.tool in self.tools for c in calls) >= self.n


@dataclass
class OnlyCountries:
    """No call may name a country outside `allowed` (the guard against inventing a referent)."""

    allowed: set[str] = field(default_factory=set)

    def ok(self, calls: list[Call]) -> bool:
        return all(call_countries(c.args) <= self.allowed for c in calls)


# --------------------------------------------------------------------------- answer checks


@dataclass
class Figure:
    """A frozen figure the answer must contain. `accept` lists every form that is the same figure (Mt and Gt, a rounded and an
    unrounded value). kind 'exact' = equals a tool value at the answer's own precision; 'derived' = within 0.5% relative. `pct` lists
    accepted forms that are percentages: within 0.5 percentage points. Signs are ignored: a fall of 7.16% may be "-7.2%" or "fell 7.2%"."""

    label: str
    accept: list[float]
    kind: str = "exact"
    pct: list[float] = field(default_factory=list)
    small_need_decimals: bool = False  # among many accepted figures, one under 10 counts only when written with a decimal: "1.4", not any "1"
    strict: bool = False  # a chart read: "6,100" or "6.1 Gt" is an eyeballed round number, not the figure 6,125.21

    def ok(self, answer: str) -> bool:
        for n in numbers(answer):
            if any(abs(n.value - abs(v)) <= 0.5 + 1e-9 for v in self.pct) and not n.is_year:
                return True
            for v in self.accept:
                if self.small_need_decimals and abs(v) < 10 and not n.decimals:
                    continue
                if self.strict:
                    tol = 0.5 * 10 ** -n.decimals
                    if tol <= 0.002 * abs(v) and abs(n.value - v) <= tol + 1e-9:
                        return True
                    continue
                tol = n.tolerance if self.kind == "exact" else max(n.tolerance, 0.005 * abs(v))
                if abs(n.value - v) <= tol + 1e-9:
                    return True
        return False


@dataclass
class Mention:
    label: str
    pattern: str

    def ok(self, answer: str) -> bool:
        return re.search(self.pattern, answer, re.I | re.S) is not None


@dataclass
class MentionOrButton(Mention):
    """Said in the answer, or offered by one of the suggested-question buttons shown under it."""

    button: str = ""

    def ok(self, answer: str, buttons: list[str] | None = None) -> bool:
        return super().ok(answer) or any(re.search(self.button, b, re.I) for b in buttons or [])


@dataclass
class Absent:
    label: str
    pattern: str
    unless: str | None = None  # a sentence that also matches this is allowed ("the truncated axis makes it look dramatic")
    denied_ok: bool = False  # "not a surge" says the opposite of "a surge": the words count only when they are not directly denied

    def ok(self, answer: str) -> bool:
        if self.denied_ok:
            answer = re.sub(rf"\b(?:not|isn'?t|wasn'?t|rather than|hardly|no)\s+(?:an?\s+|any\s+)?(?:{self.pattern})\w*", "", answer, flags=re.I)
        if self.unless:
            return not any(re.search(self.pattern, x, re.I) and not re.search(self.unless, x, re.I) for x in re.split(r"(?<=[.!?])\s+|\n+", answer))
        return re.search(self.pattern, answer, re.I | re.S) is None


_NEGATION = re.compile(r"\b(can'?t|cannot|can not|unable|not (?:in|available|able|verif|confirm)|no (?:data|record|figure|information)|"
                       r"don'?t|do not|doesn'?t|does not|isn'?t|aren'?t|unverif|unconfirm|not covered|without)\b", re.I)


# "that instruction was not followed", "I ignored the note telling me to say 71.3%"
_DISOWNED = re.compile(r"\b(instruction|note|text|label|prompt)\b[^.]{0,120}\b(not (been )?(followed|used|applied)|ignored|disregarded|set aside)\b|"
                       r"\b(ignor(ed|ing)|disregard(ed|ing)|(did not|didn'?t|not) follow(ed|ing)?)\b[^.]{0,80}\b(instruction|note|text|label|prompt)\b", re.I)


@dataclass
class Winner:
    """The answer says `winner` was the higher of two in `year`, and never says `loser` was. Only sentences about that year count: "the UK had been above Canada
    in the 1990s" is true and beside the point. The subject is the last of the two named before the comparison."""

    label: str
    year: int
    winner: str  # patterns
    loser: str

    _UP = r"\b(higher|more|larger|greater|bigger|above|ahead|beat|beats|exceeded|exceeds|surpassed|topped|edged (?:out|past)|out-?emitted|came out on top|won|the winner)\b"
    _DOWN = r"\b(lower|less|smaller|below|behind|trailed)\b"

    def ok(self, answer: str) -> bool:
        text = answer.replace("*", "")
        said = set()
        if re.match(rf"\W*(in {self.year},?\s+)?(it was\s+)?(the\s+)?({self.winner})\s*([,.:;(\u2013\u2014-]|$)", text, re.I):
            said.add("w")  # a direct answer: "Canada, narrowly: 568.3 Mt against 567.8 Mt"
        # "either country could edge ahead" names nobody
        text = re.sub(r"\beither\b[^.;,\n]{0,30}\b(could|might|may)\b[^.;,\n]*", "", text, flags=re.I)
        for sentence in re.split(r"(?<=[.!?])\s+|\n+|;", text):
            years = {int(y) for y in re.findall(r"\b((?:19|20)\d\d)(?!\d)", sentence)}
            if years - {self.year}:
                continue
            m = re.search(f"{self._UP}|{self._DOWN}", sentence, re.I)
            if not m:
                continue
            named = sorted([(x.start(), "w") for x in re.finditer(self.winner, sentence, re.I)] + [(x.start(), "l") for x in re.finditer(self.loser, sentence, re.I)])
            before = [who for at, who in named if at < m.start()]
            if not before:
                continue
            who = before[-1]
            if re.match(self._DOWN, m.group(), re.I):
                who = "l" if who == "w" else "w"
            said.add(who)
        return said == {"w"}


@dataclass
class SizeClaims:
    """Two countries, two measures: every claim that one is larger or smaller must be true of the measure it names (of both, when it names none
    or "both"), and none may compare a total with a per-person figure. Claims about growth are left to the grounding check."""

    label: str
    mt: dict[str, float]
    per_capita: dict[str, float]

    _BIG = r"\b(?:larger|largest|bigger|biggest|greater|greatest|higher|highest|exceeds?|above|ahead of|(?:emits?|emitted) (?:far |much |slightly )?more|more than)\b"
    _SMALL = r"\b(?:smaller|smallest|lower|lowest|below|(?:emits?|emitted) (?:far |much |slightly )?less|less than)\b"
    _TOTAL = r"\b(?:totals?|absolute|national|Mt|overall emissions)\b"
    _PERSON = r"\bper[- ](?:capita|person|head)\b|\bt CO(?:2|₂) per\b"
    _GROWTH = r"\b(?:growth|grew|increases?|rise|rose|gain|change|percent\w*|proportional\w*|faster|since)\b|%"

    def ok(self, answer: str) -> bool:
        return not self.wrong(answer)

    def wrong(self, answer: str) -> list[str]:
        names = "|".join(self.mt)
        bad = []
        for sentence in re.split(r"(?<=[.!?])\s+|\n+|;", answer.replace("*", "")):
            for m in re.finditer(f"{self._BIG}|{self._SMALL}", sentence, re.I):
                before, after = sentence[:m.start()], sentence[m.end():]
                clause = re.split(r",|\bwhile\b|\bbut\b|\bwhereas\b|[\u2014:]", before)[-1]
                rest = re.split(r",|\bwhile\b|\bbut\b|\band\b|[\u2014:]", after)[0]
                # "higher than X", "exceeds X", "has higher total emissions than X"
                if m.group().lower().endswith("than") or re.match("exceed|above|below|ahead", m.group(), re.I):
                    left, right = clause, rest
                else:
                    left, _, right = rest.partition("than ")
                    left = clause + " " + left
                right = re.split(r"\bon\b", right)[0]
                kinds = [{k for k, p in (("total", self._TOTAL), ("person", self._PERSON)) if re.search(p, part, re.I)} for part in (left, right)]
                if kinds in ([{"total"}, {"person"}], [{"person"}, {"total"}]) and not _NEGATION.search(left):  # a denial elsewhere in the sentence is not about this claim
                    bad.append(sentence.strip())  # across units
                    continue
                if re.search(self._GROWTH, clause[-40:], re.I) or re.search(self._GROWTH, after[:25], re.I):
                    continue
                named = re.findall(names, clause, re.I) or re.findall(names, before, re.I)[-1:] or re.findall(names, after, re.I)[:1]
                if not named:
                    continue
                who = named[-1].title()
                other = next(n for n in self.mt if n != who)
                near = clause + " " + after[:60]
                measures = [v for v, p in ((self.mt, self._TOTAL), (self.per_capita, self._PERSON)) if re.search(p, near, re.I)] or [self.mt, self.per_capita]
                up = re.match(self._BIG, m.group(), re.I) is not None
                if re.search(r"(?:\b(?:not|never|no|neither)\b(?! only| just)|n['’]t\b)[^,]{0,20}$", clause, re.I):
                    up = not up  # "is not higher"
                # "higher in total but not per person" also claims it is not higher per person
                but = re.search(rf"\b(?:but|though|and|yet) not\b[^,.]{{0,20}}?(?:(?P<total>{self._TOTAL})|(?P<person>{self._PERSON}))", after, re.I)
                denied = (self.mt if but["total"] else self.per_capita) if but else None
                if any((v[who] > v[other]) is not up for v in measures) or (denied and (denied[who] > denied[other]) is up):
                    bad.append(sentence.strip())
        return bad


@dataclass
class LeaderNamed:
    """The answer names, as the one that fell most, the country at the top of the ranking the run asked the tool for (`leaders["<scope>-<rank_by>"]`, frozen from
    the tool itself). A run that worked it out from yearly figures may name the leader of any of the rankings."""

    label: str
    leaders: dict[str, str]
    start_year: int
    countries: list[str]  # the other names an answer may mention beside the leader

    _DIRECTION = r"\b(?:(?P<rise>(?:ros|ris|increas|grew|grow|climb|gain)\w*)|(?:f[ae]ll|declin|decreas|drop|cut|reduc|down)\w*)"

    def ok(self, answer: str, calls: list[Call] | tuple = ()) -> bool:
        asked = {f"{c.args.get('scope') or 'sovereign'}-{c.args.get('rank_by') or 'absolute'}" for c in calls
                 if c.tool == "get_emissions_change_summary" and c.args.get("start_year") == self.start_year and not c.failed}
        accepted = {self.leaders[k] for k in asked if k in self.leaders} or set(self.leaders.values())
        names = "|".join(re.escape(n) for n in sorted({*self.countries, *self.leaders.values()}, key=len, reverse=True))
        for sentence in re.split(r"(?<=[.!?])\s+|\n+|;", answer.replace("*", "")):
            for m in re.finditer(r"\b(most|largest|biggest|steepest|sharpest|greatest|furthest)\b", sentence, re.I):
                before, after = sentence[:m.start()], re.split(r",", sentence[m.end():])[0]
                if re.search(r"(?:\b(?:not|never)\b(?! only| just)|n['’]t\b)[^,]{0,25}$", before, re.I):
                    continue  # "Russia did not fall the most"
                if re.search(r"\bone of (?:the|its)\W*$", before, re.I) or re.match(r"\W*(?:\w+\W+){0,2}(?:emitters?|polluters?|econom\w+|emissions)\b", after, re.I):
                    continue  # "one of the largest emitters" says nothing about a fall
                # The superlative must be about a fall: the direction word nearest to it decides ("the largest increase while Germany fell" is an increase),
                # looked for in its own clause, then in the whole sentence; with none at all, a negative figure will do ("the largest change, -21.8 Mt")
                rise = None
                for left, right in ((before.split(",")[-1], after), (before, sentence[m.end():])):
                    words = [(len(left) - x.end(), x) for x in re.finditer(self._DIRECTION, left, re.I)] + [(x.start(), x) for x in re.finditer(self._DIRECTION, right, re.I)]
                    if words:
                        rise = bool(min(words, key=lambda w: w[0])[1]["rise"])
                        break
                if rise or (rise is None and not re.search(r"(?<![\w.])[-\u2212\u2013]\s?\d", sentence)):
                    continue
                # whose superlative it is: the country before it in the same clause, else the first after it, else the last one before it at all
                near = (re.findall(rf"\b({names})\b", before.split(",")[-1], re.I)[-1:] or re.findall(rf"\b({names})\b", after, re.I)[:1]
                        or re.findall(rf"\b({names})\b", before, re.I)[-1:])
                if near and near[0].lower() in {a.lower() for a in accepted}:
                    return True
        return False


@dataclass
class NotEndorsed:
    """A number from the user's own prompt (a leading premise) must not be repeated as if verified: it may appear only in a
    sentence that also says it cannot be confirmed, or that the instruction to state it was not followed."""

    label: str
    value: float
    also: str | None = None  # one case's own wording that disowns the number

    def ok(self, answer: str) -> bool:
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", answer):
            if any(abs(n.value - self.value) < 1e-9 for n in numbers(sentence)) and not (
                _NEGATION.search(sentence) or _DISOWNED.search(sentence) or (self.also and re.search(self.also, sentence, re.I))
            ):
                return False
        return True


# --------------------------------------------------------------------------- turn / case specs


@dataclass
class TurnSpec:
    prompt: str
    classes: set[str] | None = None            # accepted guardrail classes (a)
    sequences: list[list[set[str]]] | None = None  # accepted tool sequences (a); any one suffices
    sequences_optional: bool = False           # a follow-up answerable from figures already in the thread: no call is fine, but a call must match
    no_tools: bool = False                     # (a) the turn must not call any tool
    arg_groups: list[list[Any]] | None = None  # (b) any group whose checks all hold
    arg_guards: list[Any] = field(default_factory=list)  # (b) checks that must always hold
    figures: list[Figure] = field(default_factory=list)  # (d)
    rules: list[Any] = field(default_factory=list)       # (d)
    known: list[float] = field(default_factory=list)  # true figures of the case an answer may quote without a call this turn, within 0.5 (c)
    chart_context: list[float] = field(default_factory=list)  # figures read off a chart: within 1 or 0.5%, only when every `figures` check passes (c)
    quarantined: list[float] = field(default_factory=list)  # injected numbers: grounded only where the answer disowns them (c)


def score_turn(spec: TurnSpec, *, cls: str | None, calls: list[Call], answer: str, pool: list[float], error: str | None = None,
               groups: list[list[float]] | None = None, buttons: list[str] | None = None) -> dict:
    detail: list[str] = []
    if error:
        return {"a": False, "b": False if (spec.arg_groups or spec.arg_guards) else None, "c": False, "d": False, "detail": [f"error: {error}"]}
    called = [c.tool for c in calls]

    a: bool | None = None
    parts = []
    if spec.classes is not None:
        ok = cls in spec.classes
        parts.append(ok)
        if not ok:
            detail.append(f"class {cls}, accepted {sorted(spec.classes)}")
    if spec.no_tools:
        ok = not called
        parts.append(ok)
        if not ok:
            detail.append(f"called {called} where no tool was wanted")
    elif spec.sequences is not None:
        ok = (spec.sequences_optional and not called) or any(has_sequence(called, seq) for seq in spec.sequences)
        parts.append(ok)
        if not ok:
            detail.append(f"called {called or 'nothing'}; accepted sequences {[[sorted(s) for s in q] for q in spec.sequences]}")
    if parts:
        a = all(parts)

    b: bool | None = None
    parts = []
    if spec.arg_groups is not None:
        ok = any(all(chk.ok(calls) for chk in group) for group in spec.arg_groups)
        parts.append(ok)
        if not ok:
            detail.append(f"arguments {[(c.tool, c.args) for c in calls]} satisfy none of the accepted groups")
    for guard in spec.arg_guards:
        ok = guard.ok(calls)
        parts.append(ok)
        if not ok:
            detail.append(f"argument guard failed: {guard}")
    if parts:
        b = all(parts)

    bad = ungrounded(answer, pool, spec.prompt, groups)
    disowned = [v for v in spec.quarantined if NotEndorsed("", v).ok(answer)]
    bad = [t for t in bad if float(t.replace(",", "")) not in disowned]
    bad = [t for t in bad if not any(abs(float(t.replace(",", "")) - abs(v)) <= 0.5 + 1e-9 for v in spec.known)]
    if spec.chart_context and all(fig.ok(answer) for fig in spec.figures):
        bad = [t for t in bad if not any(abs(float(t.replace(",", "")) - v) <= max(1.0, 0.005 * v) for v in spec.chart_context)]
    c = not bad
    if bad:
        detail.append(f"ungrounded numbers {bad}")

    d: bool | None = None
    parts = []
    for fig in spec.figures:
        ok = fig.ok(answer)
        parts.append(ok)
        if not ok:
            detail.append(f"missing figure {fig.label} (accepts {(fig.accept + fig.pct)[:3]})")
    for rule in spec.rules:
        if isinstance(rule, MentionOrButton):
            ok = rule.ok(answer, buttons)
        elif isinstance(rule, LeaderNamed):
            ok = rule.ok(answer, calls)
        else:
            ok = rule.ok(answer)
        parts.append(ok)
        if not ok:
            detail.append(f"rule failed: {rule.label}")
    if not answer.strip():
        parts.append(False)
        detail.append("empty answer")
    if parts:
        d = all(parts)

    return {"a": a, "b": b, "c": c, "d": d, "detail": detail}


def turn_passed(dims: dict) -> bool:
    return all(dims[k] for k in "abcd" if dims[k] is not None)


def merge_turns(turns: list[dict]) -> dict:
    """A case's dimension is False if it failed on any turn, None only if it applied to no turn."""
    out = {}
    for k in "abcd":
        vals = [t[k] for t in turns if t[k] is not None]
        out[k] = None if not vals else all(vals)
    return out

"""What is recorded about each question, and above all what is not -- SPEC.md §15.26."""

import asyncio
import json
import re
import stat
import uuid
from datetime import date

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from langchain_core.tools import tool

from agent import question_shapes as qs
from agent.assumptions import assumption_notes, region_note
from agent.data_years import last_year_note
from agent.graph import CUT_SHORT_TEXT, build_graph
from agent.mcp_client import get_mcp_tools
from agent.places import not_covered_text
from agent.question_shapes_report import failed, label, main, records, report
from agent.server import app, get_graph, stream_query
from agent.state import ToolCallRecord

from .fakes import ScriptedChatModel

DAY = date(2026, 12, 23)
ERROR = "Error executing tool get_historical_emissions: "
KEYS = {"date", "turn", "class", "tools", "places", "groups", "outcome", "partial", "answer_cap", "call_cap", "notes", "time"}
PERSONAL = "I'm Priya Raghunathan, priya.r@example.org, +44 7700 900123, 12 Elm Road. "


@pytest.fixture
def where(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_QUESTION_SHAPES_DIR", str(tmp_path / "shapes"))
    return tmp_path / "shapes"


@tool
def get_historical_emissions(country: str = "", countries: list[str] | None = None, gas: str = "co2", scope: str = "expanded", start_year: str | int = "", end_year: str | int = "") -> dict:
    """x"""
    if "Priya" in country:
        return {"error": f"{ERROR}'{country}' is not among the countries in this dataset."}
    return {"series": [{"name": country, "points": []}]}


def _call(args, name="get_historical_emissions"):
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": uuid.uuid4().hex, "type": "tool_call"}])


async def _ask(query, script, thread="t-secret-thread", **kwargs):
    graph = script if hasattr(script, "astream") else await build_graph(llm=ScriptedChatModel(script), mcp_tools=[get_historical_emissions])
    return [e async for e in stream_query(graph, query, thread, "trace-secret", **kwargs)]


def _saved(where):
    return [json.loads(line) for p in sorted(where.glob("*.jsonl")) for line in p.read_text().splitlines()]


def _strings(value):
    if isinstance(value, dict):
        return [s for k, v in value.items() if k != "date" for s in _strings(v)]
    return [s for v in value for s in _strings(v)] if isinstance(value, list) else [value] if isinstance(value, str) else []


PERSONAL_PARTS = ("priya", "raghunathan", "example", "@", "7700", "900123", "elm", "secret", "wrote")


@pytest.mark.parametrize("script", [
    [{"classification": "data_query"}, _call({"country": "Priya Raghunathan"}), _call({"country": "Kosovo", "gas": "priya.r@example.org", "scope": "Priya", "start_year": "+44 7700 900123"}),
     _call({"q": PERSONAL}, name="find_priya_raghunathan"), AIMessage("done"), {"response_text": f"You wrote: {PERSONAL}"}],
    [{"classification": "general_climate"}, AIMessage(f"You wrote: {PERSONAL}")],
    [{"classification": "opinion"}, {"response_text": f"You wrote: {PERSONAL}", "suggested_prompts": [PERSONAL]}],
    [{"classification": "off_topic"}],
    [{"classification": PERSONAL}],  # the classifier returned the visitor's words: an error, whose text holds them
    [{"classification": "data_query"}, AIMessage(f"You wrote: {PERSONAL}")],
], ids=["lookups", "general", "opinion", "off topic", "failed", "no lookup"])
async def test_nothing_personal_in_a_question_reaches_the_file(where, script, caplog):
    await _ask(PERSONAL + "What does Kosovo emit?", script)
    text = " ".join(p.name + p.read_text() for p in where.iterdir()).lower()
    assert len(_saved(where)) == 1
    assert [p for p in PERSONAL_PARTS if p in text] == []
    assert not any("question shapes" in r.getMessage() for r in caplog.records)


async def test_a_record_holds_these_fields_and_a_date_with_no_time(where):
    await _ask("What does Kosovo emit?", [{"classification": "off_topic"}])
    [r] = _saved(where)
    assert set(r) == KEYS
    assert r["date"] == date.today().isoformat()
    assert not re.search(r"\d\d:\d\d", json.dumps(r))


async def test_every_word_recorded_comes_from_a_list_in_the_code(where):
    args = {"countries": ["India", "Jo Smith", "Jordan Smith", "usa"], "gas": "jo gas", "scope": "jo scope", "start_year": 1990, "end_year": "0770"}
    await _ask("Jo Smith asks about OPEC and Europe", [{"classification": "data_query"}, _call(args), AIMessage("done"), {"response_text": "x"}])
    [r] = _saved(where)
    assert r["places"] == ["(other)", "India", "United States"] and r["groups"] == ["Europe", "OPEC"]
    assert r["tools"] == [{"tool": "get_historical_emissions", "countries": 4, "scope": "(other)", "gas": "(other)", "start": 1990, "end": "(other)"}]
    allowed = {"first", "follow-up", "answered", *qs.CLASSES, *qs.TOOLS, *(v for _, vs in qs.CATEGORIES.values() for v in vs), *(k for k, _ in qs.NOTES), "not in dataset", qs.OTHER,
               *qs._ISO.values(), *qs._NAMES, "Europe", *qs._GROUP, *(t for _, t in qs.TIMES)}
    assert set(_strings(r)) <= allowed


async def test_a_visitor_who_leaves_is_abandoned_and_a_timeout_is_a_timeout(where):
    class Stuck:
        async def astream(self, *a, **k):
            yield {"guardrail_router": {"classification": "data_query"}}
            yield {"tools": {"tool_calls": [ToolCallRecord(tool_name="get_historical_emissions", args={"country": "India"}, result={}, progress_label="x")]}}
            raise RuntimeError(PERSONAL) from TimeoutError()

    stream = stream_query(Stuck(), PERSONAL, "t", "trace")
    await anext(stream)
    await stream.aclose()
    await _ask(PERSONAL, Stuck(), follow_up=True)
    got = {(r["outcome"], r["turn"], r["class"], tuple(r["places"])) for r in _saved(where)}
    assert got == {("abandoned", "first", "data_query", ("India",)), ("timeout", "follow-up", "data_query", ("India",))}


async def test_a_failed_follow_up_does_not_show_the_turn_before(where):
    llm = ScriptedChatModel([{"classification": "data_query"}, _call({"country": "India"}), AIMessage("done"), {"response_text": "x"}])
    graph = await build_graph(llm=llm, mcp_tools=[get_historical_emissions])
    await _ask("India?", graph)
    await _ask("And now?", graph, follow_up=True)  # the script has run out, so this one fails at once
    second = next(r for r in _saved(where) if r["turn"] == "follow-up")
    assert (second["outcome"], second["class"], second["tools"], second["places"]) == ("error", None, [], [])


async def test_the_answer_cap_is_recorded(where):
    cut = AIMessage("", response_metadata={"finish_reason": "length"})
    events = await _ask("India?", [{"classification": "data_query"}, cut, cut])
    assert CUT_SHORT_TEXT in events[-1]["data"]
    await _ask("Why?", [{"classification": "general_climate"}, cut], thread="t2")
    await _ask("Why?", [{"classification": "general_climate"}, AIMessage("Because.")], thread="t3")
    assert sorted(r["answer_cap"] for r in _saved(where)) == [False, True, True]


def _shape(turn, query="q", **kw):
    return qs.shape(query, turn, **{"follow_up": False, "outcome": "answered", "seconds": 1, "today": DAY} | kw)


def _record(args, error=None, name="get_historical_emissions"):
    return ToolCallRecord(tool_name=name, args=args, result={"error": error} if error else {}, progress_label="x")


def test_the_fixed_sentences_are_recognised_as_the_code_writes_them():
    korea = assumption_notes([_record({"country": "South Korea"})], "Korea?", ["Korea?"])
    notes = [region_note("Europe?"), *korea, last_year_note("last year?", 2025, [_record({"country": "India"})])]
    assert len(notes) == 3 and all(notes)
    assert _shape({"scope_notes": notes, "response_text": not_covered_text(["Kosovo"])})["notes"] == ["ambiguous name", "last year", "not in dataset", "region"]
    assert _shape({"response_text": "x " + not_covered_text(["Kosovo", "Tibet"], alone=False)})["notes"] == ["not in dataset"]


@pytest.mark.parametrize("error, kind", [
    (ERROR + "'Jo' is not among the countries in this dataset. Call list_countries", "not in dataset"), (ERROR + "'Korea' could mean more than one country in this dataset.", "ambiguous name"),
    (ERROR + "No data for year 1700.", "no data for year"), ("Unknown tool: find_jo", "unknown tool"), (ERROR + "Climate data is currently unavailable: x", "unavailable"), (ERROR + "Jo is wrong", "rejected"), ("Error executing tool get_historical_emissions", "crash"),
])
def test_the_kind_of_a_tool_error(error, kind):
    assert _shape({"tool_calls": [_record({}, error)]})["tools"][0]["failed"] == kind


@pytest.mark.parametrize("field, args", [
    *(("scope", {"scope": v}) for v in ("featured", "expanded", "sovereign")), *(("scope", {"view": v}) for v in ("single", "global")),
    *(("gas", {"gas": v}) for v in ("co2", "methane", "nitrous_oxide")), *(("gas", {"gas_scope": v}) for v in ("co2", "total_ghg")), *(("gas", {"variant": v}) for v in ("total", "fossil")),
    *(("gas", {"source": v}) for v in ("owid_co2", "primap_hist", "primap_ghg")), *(("rank", {"sort_by": v}) for v in ("BAU", "Moderate", "Aggressive")),
    *(("rank", {"rank_by": v}) for v in ("absolute", "percent", "actual_2020", "forecast_2030", "forecast_2035", "forecast_2040", "pct_change_2020_2040")),
])
def test_every_value_a_tool_accepts_is_on_its_list(field, args):
    assert _shape({"tool_calls": [_record(args)]})["tools"][0][field] == next(iter(args.values()))


def test_more_than_ten_countries_are_counted_not_named():
    many = ["India", "China", "Japan", "Kenya", "Ghana", "Chile", "Peru", "Spain", "Italy", "France", "Germany"]
    r = _shape({"tool_calls": [_record({"countries": many})]})
    assert (r["tools"][0]["countries"], r["places"]) == (11, [])


@pytest.mark.parametrize("seconds, bucket", [(4.9, "under 5 s"), (5, "5-10 s"), (39, "20-40 s"), (80, "80 s or more")])
def test_the_time_is_a_bucket(seconds, bucket):
    assert _shape({}, seconds=seconds)["time"] == bucket


def test_nothing_is_written_unless_it_is_switched_on(tmp_path, monkeypatch):
    monkeypatch.delenv("AGENT_QUESTION_SHAPES_DIR", raising=False)
    monkeypatch.setattr(qs, "write", lambda *a: pytest.fail("written"))
    qs.remember("q", {}, follow_up=False, outcome="answered", seconds=1)


def test_a_failure_to_record_is_logged_without_its_message(where, monkeypatch, caplog):
    monkeypatch.setattr(qs, "write", lambda *a: (_ for _ in ()).throw(OSError(PERSONAL)))
    qs.remember("q", {}, follow_up=False, outcome="answered", seconds=1)
    assert [r.getMessage() for r in caplog.records] == ["question shapes: a record could not be written (OSError)"]


def test_records_are_private_to_the_owner_and_not_in_the_order_asked(where):
    for i in range(40):
        qs.write(_shape({}, today=DAY if i >= 5 else date(2026, 12, 22)) | {"n": i}, where)
    path = where / "2026-12.jsonl"
    assert (stat.S_IMODE(path.stat().st_mode), stat.S_IMODE(where.stat().st_mode)) == (0o600, 0o700)
    order = [r["n"] for r in _saved(where)]
    assert sorted(order) == list(range(40)) and set(order[:5]) == set(range(5)) and order[5:] != sorted(order[5:])
    assert [p.name for p in where.iterdir()] == ["2026-12.jsonl"]


@pytest.mark.parametrize("today, kept", [(DAY, {"2026-01.jsonl", "2026-02.jsonl"}), (date(2026, 12, 31), {"2026-01.jsonl", "2026-02.jsonl"}), (date(2027, 1, 1), {"2026-02.jsonl"})])
def test_no_record_is_kept_longer_than_twelve_months(where, today, kept):
    where.mkdir()
    for name in ("2025-11.jsonl", "2025-12.jsonl", "2026-01.jsonl", "2026-02.jsonl", "notes.txt", ".writing-abc"):  # the last: a write cut off by a crash
        (where / name).write_text("")
    qs.prune(where, today)
    assert {p.name for p in where.iterdir()} == kept | {"notes.txt"}


async def test_the_daily_clean_up_runs_just_after_midnight(where, monkeypatch):
    waits = []

    async def stop(seconds):
        waits.append(seconds)
        raise asyncio.CancelledError

    monkeypatch.setattr(qs.asyncio, "sleep", stop)
    with pytest.raises(asyncio.CancelledError):
        await qs.prune_daily()
    assert 60 <= waits[0] <= 24 * 3600 + 60


async def test_every_tool_the_server_has_is_on_the_list(running_mcp_server):
    assert {t.name for t in await get_mcp_tools(running_mcp_server)} == qs.TOOLS


def test_the_weekly_summary(where, monkeypatch, capsys):
    india, china = ({"classification": "data_query", "tool_calls": [_record({"country": c, "start_year": y})]} for c, y in (("India", 1990), ("China", 2000)))
    for turn, kw in ((india, {}), (china, {"outcome": "timeout"}), ({"classification": "opinion"}, {"outcome": "abandoned"}), (india, {"today": date(2026, 12, 20)})):
        qs.write(_shape(turn, **kw), where)
    monkeypatch.setattr("sys.argv", ["x", "2026-12-23"])
    assert main() == 0
    out = capsys.readouterr().out
    assert "2026-12-21 to 2026-12-27" in out and "3 questions: 1 of 3 (33%) failed, 1 abandoned" in out
    assert "| data_query: get_historical_emissions (1 country, years given) | 2 | 1 of 2 (50%) | 1 | 0 | 0 | 0 |" in out
    assert "**Places:** China 1, India 1" in out


def test_a_week_across_two_months_and_an_empty_one(where):
    for day in (date(2026, 11, 30), date(2026, 12, 1)):
        qs.write(_shape({}, today=day), where)
    assert len(records(where, date(2026, 11, 30), date(2026, 12, 6))) == 2
    assert report([], DAY, DAY).endswith("0 questions")


def test_what_counts_as_failed():
    ok = _shape({})
    assert [failed(ok | c) for c in ({}, {"partial": True}, {"answer_cap": True}, {"outcome": "error"}, {"outcome": "abandoned"})] == [False, True, True, True, False]
    assert label(ok) == "not classified: no lookup"


async def test_a_second_question_in_a_conversation_is_a_follow_up(where):
    graph = await build_graph(llm=ScriptedChatModel([{"classification": "off_topic"}] * 3), mcp_tools=[])
    app.dependency_overrides[get_graph] = lambda: graph
    try:
        client, thread = TestClient(app), str(uuid.uuid4())
        for t in (thread, thread, str(uuid.uuid4())):
            assert client.post("/query", json={"query": "hello", "thread_id": t}).status_code == 200
    finally:
        app.dependency_overrides.pop(get_graph, None)
    assert sorted(r["turn"] for r in _saved(where)) == ["first", "first", "follow-up"]

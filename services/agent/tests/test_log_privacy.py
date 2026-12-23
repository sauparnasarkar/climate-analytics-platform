"""What the log may hold, and for how long -- SPEC.md §15.25."""

import io
import logging
import os
import subprocess
import sys
import threading
import time
from datetime import date

import pytest
from langchain_core.messages import AIMessage
from langchain_core.tools import tool

from agent.demand import loggable_error
from agent.graph import tools_node
from agent.log_retention import _LockedStderr, kept_lines, trim, trim_daily
from agent.state import AgentState

PREFIX = "Error executing tool get_historical_emissions: "


@pytest.mark.parametrize("error, args, logged", [
    (PREFIX + "'Kosovo' is not among the countries in this dataset. Call list_countries to see which countries are covered.", {"country": "Kosovo"}, "not in the dataset: Kosovo"),
    (PREFIX + "'Jo Smith' is not among the countries in this dataset. Closest name in the dataset: Jordan.", {"country": "Jo Smith"}, "not in the dataset: (other)"),
    (PREFIX + "No data for year 1700. Available years: 1750-2025.", {"country": "India", "year": 1700}, PREFIX + "No data for year 1700. Available years: 1750-2025."),
    (PREFIX + "bad request for Jo O'Neill of Elm Road", {"countries": ["India", "Jo O'Neill of Elm Road"]}, PREFIX + "bad request for (removed)"),
    ("1 validation error\ncountries\n  Input should be a list [input_value='Jo O'Neill of 5 E...at do I emit?', input_type=str]", {"countries": "Jo O'Neill of 5 Elm Road, what do I emit?"},
     "1 validation error countries Input should be a list [input_value=(removed), input_type=str]"),
    (None, {}, "None"),
])
def test_an_error_is_logged_without_what_the_model_passed(error, args, logged):
    assert loggable_error(error, args) == logged


async def test_no_words_of_the_visitor_reach_the_log_but_the_model_still_gets_them(caplog):
    @tool
    def get_historical_emissions(country: str) -> dict:
        """x"""
        return {"error": f"{PREFIX}'{country}' is not among the countries in this dataset."}

    calls = [{"name": "get_historical_emissions", "args": {"country": "Jo Smith"}, "id": "1"}, {"name": "find_jo_smith", "args": {"q": "Jo Smith"}, "id": "2"}]
    with caplog.at_level(logging.DEBUG, logger="agent"):
        out = await tools_node(AgentState(current_query="q", messages=[AIMessage("", tool_calls=calls)]), mcp_tools=[get_historical_emissions])
    text = " ".join(r.getMessage() for r in caplog.records).lower()
    assert "failed" in text and "does not exist" in text and "smith" not in text
    assert "Jo Smith" in out["messages"][0].content


OLD, NEW = b"2026-11-01 10:00:00,000 INFO x: old\n", b"2026-12-20T10:00:00-0600 INFO: new\n"
DEMAND = b"2026-11-01 10:00:00,000 INFO [trace_id=-] agent.demand: demand kind=group name=OPEC\n"


def test_old_lines_go_with_their_tracebacks_and_the_counts_stay():
    lines = [b"undated start\n", OLD, b"Traceback\n", DEMAND, b"  more\n", NEW, b"Traceback\n"]
    assert kept_lines(lines, date(2026, 11, 23)) == [DEMAND, NEW, b"Traceback\n"]


def test_a_trim_waits_for_a_log_call_that_is_writing_however_long_it_takes(tmp_path):
    path = tmp_path / "a.log"
    path.write_bytes(OLD + NEW)
    old = os.open(path, os.O_WRONLY | os.O_APPEND)
    writing = threading.Event()

    class Slow(logging.Handler):
        def emit(self, record):
            writing.set()
            time.sleep(0.4)
            os.write(old, b"2026-12-21T10:00:00 slow\n")

    log = logging.getLogger("test.slow")
    log.addHandler(handler := Slow())
    caller = threading.Thread(target=log.warning, args=("x",))
    try:
        caller.start()
        assert writing.wait(5)
        assert trim(str(path), 30, [], date(2026, 12, 23)) == 1
    finally:
        caller.join()
        log.removeHandler(handler)
        os.close(old)
    assert path.read_bytes() == NEW + b"2026-12-21T10:00:00 slow\n"


def test_a_trim_waits_for_a_warning_that_is_being_written(tmp_path, monkeypatch):
    path = tmp_path / "a.log"
    path.write_bytes(OLD + NEW)
    old = os.open(path, os.O_WRONLY | os.O_APPEND)
    writing = threading.Event()

    class SlowStream(io.StringIO):
        def write(self, text):
            writing.set()
            time.sleep(0.4)
            return os.write(old, text.encode())

    monkeypatch.setattr(sys, "stderr", _LockedStderr(SlowStream()))
    caller = threading.Thread(target=lambda: sys.stderr.write("2026-12-21T10:00:00 warning\n"))
    caller.start()
    assert writing.wait(5)
    assert trim(str(path), 30, [], date(2026, 12, 23)) == 1
    caller.join()
    os.close(old)
    assert path.read_bytes() == NEW + b"2026-12-21T10:00:00 warning\n"


def test_no_line_is_lost_when_another_thread_logs_during_a_trim(tmp_path):
    path = tmp_path / "a.log"
    path.write_bytes(OLD * 20000 + NEW)
    log = os.open(path, os.O_WRONLY | os.O_APPEND)
    written, stop = [], threading.Event()

    def write():
        while not stop.is_set():
            line = b"2026-12-21T10:00:00 line %d\n" % len(written)
            os.write(log, line)
            written.append(line)

    writer = threading.Thread(target=write)
    writer.start()
    try:
        assert trim(str(path), 30, [log], date(2026, 12, 23)) == 20000
        time.sleep(0.05)
    finally:
        stop.set()
        writer.join()
        os.close(log)
    got = path.read_bytes().splitlines(keepends=True)
    assert got[0] == NEW and sorted(got[1:]) == sorted(written) and len(written) > 10
    assert [p.name for p in tmp_path.iterdir()] == ["a.log"]
    assert trim(str(path), 30, [], date(2026, 12, 23)) == 0


def test_a_line_exactly_at_the_limit_stays_and_a_file_without_dates_is_left_alone(tmp_path):
    assert kept_lines([OLD], date(2026, 11, 1)) == [OLD] and kept_lines([OLD], date(2026, 11, 2)) == []
    path = tmp_path / "b.log"
    path.write_bytes(b"no dates here\n")
    assert trim(str(path), 30, []) == 0 and path.read_bytes() == b"no dates here\n"


async def test_nothing_is_trimmed_unless_the_limit_is_set(monkeypatch):
    for value in (None, "0", "x"):
        monkeypatch.delenv("AGENT_LOG_RETENTION_DAYS", raising=False) if value is None else monkeypatch.setenv("AGENT_LOG_RETENTION_DAYS", value)
        await trim_daily()  # returns at once instead of starting its daily loop


@pytest.mark.parametrize("mode, left", [("ab", False), ("wb", True)])
def test_a_process_trims_only_files_opened_for_appending(tmp_path, mode, left):
    log = tmp_path / "out.log"
    code = "import os,sys;os.write(1,b'2020-01-01 00:00:00 old\\n');from agent import log_retention as r;[r.trim(p,30,f) for p,f in r._own_log_files().items()];os.write(1,b'2099-01-01 00:00:00 later\\n')"
    with open(log, mode) as f:
        subprocess.run([sys.executable, "-c", code], stdout=f, stderr=subprocess.DEVNULL, check=True, env={**os.environ, "PYTHONPATH": "src"})
    assert (b"old" in log.read_bytes()) is left and b"later" in log.read_bytes()

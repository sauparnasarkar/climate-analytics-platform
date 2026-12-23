"""The API's log keeps 30 days -- api/log_retention.py."""

import io
import logging
import os
import subprocess
import sys
import threading
import time
from datetime import date
from pathlib import Path

import pytest

from api.log_retention import _LockedStderr, kept_lines, retention_days, trim

OLD, NEW = b'2026-11-01T10:00:00-0600 INFO:     1.2.3.4:5 - "GET /api/x HTTP/1.1" 200 OK\n', b"2026-12-20T10:00:00-0600 INFO:     new\n"


def test_old_lines_go_with_what_follows_them():
    assert kept_lines([b"undated\n", OLD, b"Traceback\n", NEW, b"Traceback\n"], date(2026, 11, 23)) == [NEW, b"Traceback\n"]
    assert kept_lines([OLD], date(2026, 11, 1)) == [OLD] and kept_lines([OLD], date(2026, 11, 2)) == []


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


def test_a_file_without_dates_is_left_alone(tmp_path):
    path = tmp_path / "b.log"
    path.write_bytes(b"no dates here\n")
    assert trim(str(path), 30, []) == 0 and path.read_bytes() == b"no dates here\n"


@pytest.mark.parametrize("raw, days", [(None, 30), ("", 30), ("7", 7), ("0", 0), ("x", 30)])
def test_the_number_of_days(raw, days):
    assert retention_days({} if raw is None else {"API_LOG_RETENTION_DAYS": raw}) == days


@pytest.mark.parametrize("mode, days, left", [("ab", "30", False), ("ab", "0", True), ("wb", "30", True)])
def test_starting_the_api_trims_only_a_log_opened_for_appending(tmp_path, mode, days, left):
    log = tmp_path / "out.log"
    code = ("import os; os.write(1, b'2020-01-01T00:00:00 old\\n')\nfrom fastapi.testclient import TestClient\nfrom api.main import app\n"
            "with TestClient(app) as c: assert c.get('/api/health').status_code == 200")
    with open(log, mode) as f:
        subprocess.run([sys.executable, "-c", code], stdout=f, stderr=subprocess.DEVNULL, check=True, cwd=Path(__file__).parents[2], env={**os.environ, "API_LOG_RETENTION_DAYS": days})
    assert (b"old" in log.read_bytes()) is left

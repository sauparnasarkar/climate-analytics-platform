"""Old lines are taken out of the API's own log files (ARCHITECTURE.md §6).

launchd sends stdout and stderr to two files that nothing rotates, and the access log has a visitor's IP address on every request. Lines more than 30
days old go, at startup and once a day. API_LOG_RETENTION_DAYS changes the number; 0 turns it off. Only a file opened for appending is ever touched,
and only if its lines are dated. The agent has its own copy of this (services/agent/src/agent/log_retention.py): the two are deployed separately.
"""

from __future__ import annotations

import asyncio
import fcntl
import logging
import os
import re
import stat
import time
from contextlib import contextmanager
from datetime import date, timedelta

logger = logging.getLogger("uvicorn.error")  # the logger whose lines reach the log file
DEFAULT_DAYS = 30

_DATE = re.compile(rb"(\d{4}-\d\d-\d\d)[ T]")
_SETTLE_SECONDS = 0.1  # far longer than writing one log line takes; requests wait this long, once a day


def _own_log_files() -> dict[str, list[int]]:
    """The files stdout and stderr go to, each with its descriptors, if opened for appending as launchd does."""
    found: dict[str, list[int]] = {}
    for fd in (1, 2):
        try:
            if stat.S_ISREG(os.fstat(fd).st_mode) and fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_APPEND:
                path = fcntl.fcntl(fd, fcntl.F_GETPATH, bytes(1024)).rstrip(b"\0").decode() if hasattr(fcntl, "F_GETPATH") else os.readlink(f"/proc/self/fd/{fd}")
                found.setdefault(path, []).append(fd)
        except OSError:
            continue
    return found


def kept_lines(lines: list[bytes], oldest: date) -> list[bytes]:
    """A line with no date (a traceback) belongs to the dated one above it."""
    out, keep = [], False
    for line in lines:
        if m := _DATE.match(line):
            keep = m[1].decode() >= oldest.isoformat()
        if keep:
            out.append(line)
    return out


@contextmanager
def _logging_paused():
    """Holds the lock of every log handler: a log call already writing has finished, and a new one waits."""
    loggers = [logging.root, *(x for x in list(logging.root.manager.loggerDict.values()) if isinstance(x, logging.Logger))]
    handlers = list({id(h): h for x in loggers for h in x.handlers}.values()) + ([logging.lastResort] if logging.lastResort else [])
    held = []
    try:
        for handler in handlers:
            handler.acquire()
            held.append(handler)
        yield
    finally:
        for handler in reversed(held):
            handler.release()


def trim(path: str, days: int, fds: list[int], today: date | None = None) -> int:
    """Removes lines more than `days` old. Returns how many went.

    Log calls wait while this runs, so none is lost. Python's own warnings go to stderr without a log handler: for those, the kept lines go to a new file
    that takes the old one's name, `fds` (this process's descriptors for the log) are pointed at it, and what reached the old file meanwhile is copied over."""
    with _logging_paused(), open(path, "rb") as old:
        lines = old.readlines()
        if not any(_DATE.match(line) for line in lines):
            return 0
        kept = kept_lines(lines, (today or date.today()) - timedelta(days=days))
        if len(kept) == len(lines):
            return 0
        temporary = f"{path}.trimming"
        new = os.open(temporary, os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND, stat.S_IMODE(os.fstat(old.fileno()).st_mode))
        try:
            with open(new, "ab", closefd=False) as f:
                f.writelines(kept)
            os.replace(temporary, path)
            for fd in fds:
                os.dup2(new, fd)
            time.sleep(_SETTLE_SECONDS)  # for a direct write to stderr that is already under way
            if late := old.read():
                os.write(new, late)
        finally:
            os.close(new)
    return len(lines) - len(kept)


def retention_days(environ=os.environ) -> int:
    raw = environ.get("API_LOG_RETENTION_DAYS", "").strip()
    if raw and not raw.isdecimal():
        logger.warning("API_LOG_RETENTION_DAYS is not a number of days: using %d", DEFAULT_DAYS)
    return int(raw) if raw.isdecimal() else DEFAULT_DAYS


async def trim_daily() -> None:
    days = retention_days()
    while days > 0:
        for path, fds in _own_log_files().items():
            try:
                if gone := trim(path, days, fds):
                    logger.info("log retention: removed %d lines more than %d days old", gone, days)
            except OSError:
                logger.warning("log retention: could not trim a log file", exc_info=True)
        await asyncio.sleep(24 * 3600)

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
from datetime import date, timedelta

logger = logging.getLogger("uvicorn.error")  # the logger whose lines reach the log file
DEFAULT_DAYS = 30

_DATE = re.compile(rb"(\d{4}-\d\d-\d\d)[ T]")


def _own_log_files() -> list[str]:
    """The files stdout and stderr go to, if opened for appending as launchd does. Rewriting any other kind would leave the writer at its old place."""
    paths = []
    for fd in (1, 2):
        try:
            if stat.S_ISREG(os.fstat(fd).st_mode) and fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_APPEND:
                paths.append(fcntl.fcntl(fd, fcntl.F_GETPATH, bytes(1024)).rstrip(b"\0").decode() if hasattr(fcntl, "F_GETPATH") else os.readlink(f"/proc/self/fd/{fd}"))
        except OSError:
            continue
    return list(dict.fromkeys(paths))


def kept_lines(lines: list[bytes], oldest: date) -> list[bytes]:
    """A line with no date (a traceback) belongs to the dated one above it."""
    out, keep = [], False
    for line in lines:
        if m := _DATE.match(line):
            keep = m[1].decode() >= oldest.isoformat()
        if keep:
            out.append(line)
    return out


def trim(path: str, days: int, today: date | None = None) -> int:
    """Removes lines more than `days` old, in place so that the open log keeps working. Returns how many went."""
    with open(path, "r+b") as f:
        lines = f.readlines()
        if not any(_DATE.match(line) for line in lines):
            return 0
        kept = kept_lines(lines, (today or date.today()) - timedelta(days=days))
        if len(kept) < len(lines):
            f.seek(0)
            f.writelines(kept)
            f.truncate()
    return len(lines) - len(kept)


def retention_days(environ=os.environ) -> int:
    raw = environ.get("API_LOG_RETENTION_DAYS", "").strip()
    if raw and not raw.isdecimal():
        logger.warning("API_LOG_RETENTION_DAYS is not a number of days: using %d", DEFAULT_DAYS)
    return int(raw) if raw.isdecimal() else DEFAULT_DAYS


async def trim_daily() -> None:
    days = retention_days()
    while days > 0:
        for path in _own_log_files():
            try:
                # On the event loop, not in a thread: nothing here logs while the file is rewritten. A few MB take well under a second.
                if gone := trim(path, days):
                    logger.info("log retention: removed %d lines more than %d days old", gone, days)
            except OSError:
                logger.warning("log retention: could not trim a log file", exc_info=True)
        await asyncio.sleep(24 * 3600)

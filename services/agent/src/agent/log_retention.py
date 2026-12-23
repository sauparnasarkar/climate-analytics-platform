"""Old lines are taken out of this service's own log files -- SPEC.md §15.25.

launchd sends stdout and stderr to two files that nothing rotates, and the access log has a visitor's IP address on every question. Lines older than
AGENT_LOG_RETENTION_DAYS go, at startup and once a day. `deploy/launchd/ghg-agent-launch.sh` sets it; without it nothing is trimmed, so a run from a
terminal never touches a file it happens to be sent to. The demand counts stay: they are names from fixed lists, with nothing about who asked.
"""

from __future__ import annotations

import asyncio
import fcntl
import logging
import os
import re
import stat
from datetime import date, timedelta

logger = logging.getLogger(__name__)

_DATE = re.compile(rb"(\d{4}-\d\d-\d\d)[ T]")
_KEPT = b" agent.demand: demand kind="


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
        if keep or _KEPT in line:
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


async def trim_daily() -> None:
    days = os.environ.get("AGENT_LOG_RETENTION_DAYS", "")
    if not days.isdecimal() or int(days) < 1:
        if days:
            logger.warning("AGENT_LOG_RETENTION_DAYS is not a number of days: old log lines are kept")
        return
    while True:
        for path in _own_log_files():
            try:
                # On the event loop, not in a thread: nothing here logs while the file is rewritten. A month of log is under 1 MB.
                if gone := trim(path, int(days)):
                    logger.info("log retention: removed %d lines more than %s days old", gone, days)
            except OSError:
                logger.warning("log retention: could not trim a log file", exc_info=True)
        await asyncio.sleep(24 * 3600)

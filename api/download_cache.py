"""A small in-process cache for the Data Explorer's unfiltered downloads (security review 2026-12-14, finding 4).

Building a download (CSV text, then a deflated zip) costs a few seconds of CPU and holds the whole file in memory, and anyone may ask for it as often as they like. The same
unfiltered request gives the same bytes until the table behind it is rebuilt, so those bytes are kept and served again.

What keeps a stale file from being served: an entry remembers the `Table` object it was built from and is used only while that object is still the one `load_table` returns. A table
is rebuilt only when the loaders' caches are (a restart or `clear_caches`, see `explorer_datasets`), so the cache follows exactly what the API is serving. It does not look at
file times: after a failed refresh the files on disk are newer than what the API serves, and the cache must keep matching what is served.

Bounded two ways, so a caller cannot grow it by asking for odd year ranges: at most `MAX_ENTRIES` files and `MAX_TOTAL_BYTES` together, least recently used out first. A file
larger than the total is never kept.
"""

import threading
from collections import OrderedDict
from typing import Any, Hashable

MAX_ENTRIES = 16
MAX_TOTAL_BYTES = 64 * 1024 * 1024


class DownloadCache:
    def __init__(self, max_entries: int = MAX_ENTRIES, max_total_bytes: int = MAX_TOTAL_BYTES) -> None:
        self._max_entries = max_entries
        self._max_total_bytes = max_total_bytes
        self._entries: OrderedDict[Hashable, tuple[Any, bytes, str]] = OrderedDict()  # key -> (table, body, file name), least recently used first
        self._total = 0
        self._lock = threading.Lock()  # the download endpoint is a plain `def`, so FastAPI runs it on worker threads

    def get(self, key: Hashable, table: Any) -> tuple[bytes, str] | None:
        """The kept (body, name) for `key`, only if it was built from this very `table`."""
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return None
            if entry[0] is not table:
                self._drop(key)
                return None
            self._entries.move_to_end(key)
            return entry[1], entry[2]

    def put(self, key: Hashable, table: Any, body: bytes, name: str) -> None:
        if len(body) > self._max_total_bytes:
            return
        with self._lock:
            self._drop(key)
            for other in [k for k, (t, _, _) in self._entries.items() if t is not table and k[0] == key[0]]:
                self._drop(other)  # an earlier build of this data set: nothing will ask for it again, and it keeps the old table in memory
            self._entries[key] = (table, body, name)
            self._total += len(body)
            while len(self._entries) > self._max_entries or self._total > self._max_total_bytes:
                self._drop(next(iter(self._entries)))

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
            self._total = 0

    def _drop(self, key: Hashable) -> None:
        entry = self._entries.pop(key, None)
        if entry is not None:
            self._total -= len(entry[1])

    def __len__(self) -> int:
        return len(self._entries)

    @property
    def total_bytes(self) -> int:
        return self._total

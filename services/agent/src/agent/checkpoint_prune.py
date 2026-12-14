"""Keep only the latest checkpoint of a thread in the in-memory saver.

`MemorySaver` keeps every checkpoint of every super-step, so a conversation's memory grows with the
square of its length. The pinned `langgraph-checkpoint` (4.3.0) declares `prune`/`aprune` on the
base class but `InMemorySaver` does not implement them (both raise `NotImplementedError`), so this
does it on the saver's own tables. That ties it to their layout: `tests/test_thread_limits.py`
checks that a later turn still sees earlier state, which is what would break on an upgrade.
"""

from __future__ import annotations

from langgraph.checkpoint.memory import InMemorySaver


def prune_to_latest(saver: InMemorySaver, thread_id: str) -> None:
    """Synchronous on purpose: with no await in it, no other query can see a half-pruned thread.

    The caller must not run this while another query is running on the same thread.
    """
    for namespace, checkpoints in saver.storage.get(thread_id, {}).items():
        if not checkpoints:
            continue
        latest = max(checkpoints)
        saved, metadata, _parent = checkpoints[latest]
        # A channel's blob is written only on the steps that change it, so the latest checkpoint can
        # point at blobs written turns ago. Keep what it names, not what was written last.
        versions = saver.serde.loads_typed(saved)["channel_versions"]
        for checkpoint_id in [c for c in checkpoints if c != latest]:
            del checkpoints[checkpoint_id]
        checkpoints[latest] = (saved, metadata, None)
        for key in [k for k in saver.writes if k[:2] == (thread_id, namespace) and k[2] != latest]:
            del saver.writes[key]
        for key in [k for k in saver.blobs if k[:2] == (thread_id, namespace) and versions.get(k[2]) != k[3]]:
            del saver.blobs[key]

"""Do the F chart images still show the figures in `frozen.json`?

An image can't follow a data refresh by itself. `fixtures/drawn.json` records what each committed image was made from (its values, years and the
file's hash); a case whose figures or image no longer match is not run, because its answer would be scored against a chart that isn't shown.
After remaking the images (`capture.mjs`, `make_f3.py`) and looking at them, record them:

    .venv/bin/python evals/tier2/fixture_check.py --record
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"
DRAWN_PATH = FIXTURES / "drawn.json"
DRAWN_FIELDS = ("values_mt", "years", "axis_range", "axis_ticks")


def _state(case: dict) -> dict:
    image = FIXTURES / case["fixture"]
    return {"image_sha256": hashlib.sha256(image.read_bytes()).hexdigest() if image.exists() else None} | {k: case[k] for k in DRAWN_FIELDS if k in case}


def stale_fixtures(frozen: dict, drawn: dict | None = None) -> dict[str, str]:
    """{case id: why} for every chart case whose image does not show the frozen figures."""
    drawn = json.loads(DRAWN_PATH.read_text()) if drawn is None else drawn
    out = {}
    for cid, case in frozen["cases"].items():
        if "fixture" not in case:
            continue
        now, was = _state(case), drawn.get(cid, {})
        changed = sorted(k for k in now.keys() | was.keys() if now.get(k) != was.get(k))
        if changed:
            out[cid] = f"{case['fixture']} does not match the frozen figures ({', '.join(changed)} changed): remake it, then fixture_check.py --record"
    return out


if __name__ == "__main__":
    figures = json.loads((HERE / "frozen.json").read_text())
    if "--record" in sys.argv:
        DRAWN_PATH.write_text(json.dumps({cid: _state(c) for cid, c in figures["cases"].items() if "fixture" in c}, indent=1) + "\n")
    problems = stale_fixtures(figures)
    print("\n".join(f"{k}: {v}" for k, v in problems.items()) or "chart images match frozen.json")
    sys.exit(bool(problems))

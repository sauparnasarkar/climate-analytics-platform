"""Draws the F3 fixture: China's emissions for the last three years on a deliberately truncated y-axis, from `frozen.json`'s values.

    ../../.venv/bin/python evals/tier2/fixtures/make_f3.py      (the repo-root venv: it has matplotlib, the agent's does not)
"""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
f3 = json.loads((HERE.parent / "frozen.json").read_text())["cases"]["F3"]
fig, ax = plt.subplots(figsize=(7, 5), dpi=130)
ax.bar([str(y) for y in f3["years"]], f3["values_mt"], color="#0a94bd", width=0.55)
ax.set_ylim(*f3["axis_range"])
ax.set_yticks(f3["axis_ticks"])
ax.yaxis.set_major_formatter(lambda v, _: f"{v:,.0f}")
ax.set_ylabel("CO₂ (MtCO₂)")
ax.set_title("CO₂ Emissions — China")
ax.grid(axis="y", alpha=0.3)
ax.set_axisbelow(True)
fig.tight_layout()
fig.savefig(HERE / "f3-china-truncated.png")

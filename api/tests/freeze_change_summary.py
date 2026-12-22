"""Writes change_summary_frozen.json: what the MCP tool get_emissions_change_summary returns for the periods SPEC.md §5.39 lists. Run it after a data refresh, with
API_BASE_URL naming an API on that data and the MCP server's src on the path, then run test_change_summary_real_data.py:

    PYTHONPATH=services/mcp-server/src API_BASE_URL=http://127.0.0.1:8081/api services/mcp-server/.venv/bin/python api/tests/freeze_change_summary.py <owid csv>
"""

import asyncio
import hashlib
import json
import sys
from pathlib import Path

from mcp_server.tools.composed import get_emissions_change_summary

PERIODS = [("sovereign", 2024), ("expanded", 2024), ("expanded", 2000), ("sovereign", 2000), ("sovereign", 1990)]


async def main() -> None:
    out = {
        f"{scope}-{start}": {rank: await get_emissions_change_summary(scope=scope, start_year=start, rank_by=rank, top_n=3) for rank in ("absolute", "percent")}
        for scope, start in PERIODS
    }
    doc = {"data_sha256": hashlib.sha256(Path(sys.argv[1]).read_bytes()).hexdigest(), "output": out}
    Path(__file__).with_name("change_summary_frozen.json").write_text(json.dumps(doc, indent=1) + "\n")


if __name__ == "__main__":
    asyncio.run(main())

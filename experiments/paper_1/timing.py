"""Times the custom searches one at a time over 7,598 tools, on an otherwise idle computer.

Every system gets the same searches: the first one Claude wrote for each request in the Jev run.
"""

import json
import platform
import sys
import time

from catalogs import HERE, build
from runner.search_tools import CUSTOM_SEARCH_TOOLS, SearchResult


def main() -> None:
    run = json.loads((HERE / "runs" / "jev_7598.json").read_text())
    searches = [r["searches"][0]["queries"][0]["tasks"] for r in run["results"]
                if r["needs_tools"] and r["searches"] and "tasks" in r["searches"][0]["queries"][0]]
    tools = build(7598).tools
    output = {"computer": platform.platform(), "searches": len(searches),
              "tasks_per_search": sum(map(len, searches)) / len(searches), "systems": {}}
    for system in ["embedding", "rerank", "jev"]:
        started = time.perf_counter()
        tool = CUSTOM_SEARCH_TOOLS[system](tools)
        setup = time.perf_counter() - started
        tool.search(tasks=["Send an email"])  # Warm up.
        rows = []
        for tasks in searches:
            started = time.perf_counter()
            found = tool.search(tasks=tasks)
            seconds = time.perf_counter() - started
            cost = found.cost if isinstance(found, SearchResult) else 0
            tokens = found.tokens if isinstance(found, SearchResult) else 0
            rows.append({"tasks": len(tasks), "seconds": seconds, "cost": cost, "tokens": tokens})
        output["systems"][system] = {"setup_seconds": setup, "searches": rows}
        print(system, f"setup {setup:.1f}s, total {sum(r['seconds'] for r in rows):.1f}s", flush=True)
    (HERE / "timing.json").write_text(json.dumps(output, indent=1))


if __name__ == "__main__":
    sys.exit(main())

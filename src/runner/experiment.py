import gzip
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import anthropic

from .test_case import TestCase
from .test_runner import TestRunner
from .tool_catalog import ToolCatalog


def gzip_client() -> anthropic.Anthropic:
    """Compress requests, because each one carries up to 8 MB of tool definitions."""
    base = anthropic.DefaultHttpxClient
    root = next(c for c in base.__mro__ if c.__name__ == "Client").__module__.split(".")[0]
    httpx = sys.modules[root]

    class Gzip(httpx.HTTPTransport):
        def handle_request(self, request):
            skip = ("content-length", "content-encoding", "transfer-encoding")
            headers = [(k, v) for k, v in request.headers.multi_items() if k.lower() not in skip]
            return super().handle_request(
                httpx.Request(
                    request.method,
                    request.url,
                    headers=headers + [("content-encoding", "gzip")],
                    content=gzip.compress(request.read(), 3),
                    extensions=request.extensions,
                )
            )

    transport = Gzip(limits=httpx.Limits(max_connections=50))
    return anthropic.Anthropic(max_retries=10, http_client=base(transport=transport))


class Experiment:
    """Runs one search method on every test, at one catalog size, and saves every conversation."""

    def __init__(self, config: dict, root: Path, size: int, limit: int | None = None):
        self.config = {**config, "tools_available": size}
        self.size = size
        self.tests = TestCase.load_all(root / config["test_cases"])
        self.catalog = ToolCatalog(root / config["tools"])
        self._check_tests()
        # Every catalog has all the labeled tools, whichever tests are run.
        self.catalog.shrink(size, set().union(*(test.labeled() for test in self.tests)))
        if limit:
            limit = min(limit, len(self.tests))
            self.tests = self.tests[:: len(self.tests) // limit][:limit]  # Spread over the groups.

    def _check_tests(self) -> None:
        """A test whose tools don't exist could never pass, so stop early."""
        for test in self.tests:
            if unknown := test.labeled() - self.catalog.names:
                raise ValueError(f"{test.name}: these tools aren't in the catalog: {sorted(unknown)}")

    def run(self, output: Path) -> list[dict]:
        """If a run stops halfway, start it again and it picks up where it left off."""
        partial = output.with_suffix(".partial.jsonl")
        output.parent.mkdir(parents=True, exist_ok=True)
        lines = partial.read_text().splitlines() if partial.exists() else []
        done = {result["name"]: result for result in map(json.loads, lines)}
        config = {**self.config, "started": _now()}
        runner = TestRunner(gzip_client(), self.config, self.catalog)
        lock = threading.Lock()

        def one(test: TestCase) -> None:
            if test.name in done:
                return
            result = runner.run_with_retries(test)
            with lock:
                done[test.name] = result
                with partial.open("a") as file:
                    file.write(json.dumps(result, ensure_ascii=False) + "\n")
                print(f"  {len(done)}/{len(self.tests)} {test.name}: {_status(result)}", flush=True)

        with ThreadPoolExecutor(self.config["parallel_tests"]) as pool:
            list(pool.map(one, self.tests))
        config["finished"] = _now()
        results = [done[test.name] for test in self.tests]
        output.write_text(json.dumps({"config": config, "results": results}, indent=2, ensure_ascii=False))
        partial.unlink()
        return results


def summarize(results: list[dict]) -> str:
    scored = [r for r in results if r["needs_tools"]]
    found = sum(r["found_at"] is not None for r in scored)
    single = sum(
        r["found_at"] is not None and sum(len(s["queries"]) for s in r["searches"][: r["iterations"]]) == 1
        for r in scored
    )
    # Regex sometimes returns its own search tool, which is already loaded.
    irrelevant = sum(len(set(r["irrelevant_tools"]) - {"tool_search_tool_regex"}) for r in results)
    return (
        f"found every tool in {found} of {len(scored)}, {single} of them with a single search, "
        f"{irrelevant / len(results):.1f} irrelevant tools on average, "
        f"{sum(bool(r['error']) for r in results)} errors"
    )


def _status(result: dict) -> str:
    if result["error"]:
        return f"ERROR: {result['error']}"
    if not result["needs_tools"]:
        return f"needs no tool, loaded {len(result['irrelevant_tools'])}"
    if result["found_at"]:
        return f"found in {result['found_at']} round(s)"
    return f"MISSED {result['missing_tools']}"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

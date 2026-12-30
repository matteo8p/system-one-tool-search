import json
import math
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path

from anthropic import Anthropic

from .test_case import TestCase
from .test_runner import TestResult, TestRunner
from .tool_catalog import ToolCatalog


class Evaluation:
    """Runs every test in a config and summarizes the results."""

    def __init__(self, config: dict, root: Path):
        self.config = config
        self.catalog = ToolCatalog(root / "tools", config["apps"])
        self.tests = TestCase.load_all(root / config["test_cases"])
        self._check_tests()

    def _check_tests(self) -> None:
        """A test whose tools aren't loaded could never pass, so stop early."""
        for test in self.tests:
            for group in test.missing(self.catalog.names):
                raise ValueError(f"{test.name}: add the app for {' or '.join(sorted(group))}")

    def run(self) -> list[TestResult]:
        runner = TestRunner(Anthropic(max_retries=5), self.config, self.catalog)
        results = []
        with ThreadPoolExecutor(self.config["parallel_tests"]) as pool:
            for result in pool.map(runner.run, self.tests):
                results.append(result)
                self._print_result(result)
        return results

    def summarize(self, results: list[TestResult]) -> dict:
        finished = [r for r in results if not r.error]
        scored = [r for r in finished if r.needs_tools]
        found = [r for r in scored if r.found_at]
        # We can only time and price custom search tools. Claude's own time and tokens aren't included.
        rounds = [s for r in results for s in r.searches if "seconds" in s]
        seconds = sorted(n for s in rounds for n in s["seconds"])
        cost = sum(s["cost"] for s in rounds)
        limits = sorted({1, 2, 3, self.config["max_iterations"]})
        return {
            "tests": len(results),
            "errors": len(results) - len(finished),
            "tools_available": len(self.catalog.tools),
            "found_within_iterations": {
                n: _average([r.found_at is not None and r.found_at <= n for r in scored])
                for n in limits
            },
            "average_iterations_to_find": _average([r.found_at for r in found]),
            "average_irrelevant_tools": _average([len(r.irrelevant_tools) for r in finished]),
            "average_seconds": _average([r.seconds for r in finished]),
            "median_search_seconds": _percentile(seconds, 50),
            "p95_search_seconds": _percentile(seconds, 95),
            "search_cost_dollars": round(cost, 6) if seconds else None,
            "average_cost_per_search_dollars": round(cost / len(seconds), 6) if seconds else None,
        }

    def save(self, path: Path, results: list[TestResult]) -> None:
        path.parent.mkdir(exist_ok=True)
        data = {
            "config": self.config,
            "summary": self.summarize(results),
            "results": [asdict(result) for result in results],
        }
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False))

    def _print_result(self, result: TestResult) -> None:
        if result.error:
            status = f"ERROR: {result.error}"
        elif not result.needs_tools:
            status = f"no tool needed, loaded {len(result.irrelevant_tools)}"
        elif result.found_at:
            status = f"found in {result.found_at} iteration(s)"
        else:
            status = f"MISSED {result.missing_tools}"
        print(f"{result.name}: {status}")


def _percentile(values: list, percent: int) -> float | None:
    """The value that this percent of a sorted list is at or below."""
    return values[math.ceil(len(values) * percent / 100) - 1] if values else None


def _average(values: list) -> float | None:
    return round(sum(values) / len(values), 3) if values else None

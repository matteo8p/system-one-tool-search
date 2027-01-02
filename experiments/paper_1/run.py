"""Runs one system on the golden set at one or more catalog sizes.

Usage: python run.py SYSTEM [--sizes 500 1000] [--tests 10] [--out runs]

Saves one JSON file per system and size, with every conversation. If a run stops halfway,
start it again and it picks up where it left off.
"""

import argparse
import gzip
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import anthropic

from catalogs import HERE, SIZES, build, load_tests
from runner.search_log import SearchLog
from runner.search_tools import SearchResult
from runner.test_runner import TestRunner

SYSTEMS = ["regex", "bm25", "embedding", "rerank", "jev"]
MODEL = "claude-haiku-5-5"
EFFORT = "medium"
MAX_ROUNDS = 10  # Search rounds.
MAX_REQUESTS = 40  # API requests. Separate, because custom searches use one each round.
PARALLEL = 6
ATTEMPTS = 3  # Only API and search service failures are retried, never misses.

TYPES = {"string": str, "integer": int, "number": (int, float), "array": list}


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


class PaperRunner(TestRunner):
    """The normal test runner, plus token usage and a separate limit on API requests."""

    def __init__(self, *args):
        super().__init__(*args)
        self.local = threading.local()

    def run_with_retries(self, test) -> dict:
        failures = []
        for _ in range(ATTEMPTS):
            self.local.responses = []
            result = asdict(self.run(test))
            result["responses"] = self.local.responses
            result["failed_attempts"] = failures.copy()
            if not result["error"] or result["error"] in ("refusal", "max_tokens"):
                break
            failures.append(result["error"])
            time.sleep(5)
        return result

    def _chat(self, test, messages, log: SearchLog) -> str | None:
        for _ in range(MAX_REQUESTS):
            started = time.time()
            response = self.client.messages.create(
                model=MODEL,
                max_tokens=16000,
                output_config={"effort": EFFORT},
                tools=self.tools,
                messages=messages,
            )
            data = response.to_dict(mode="json")
            content = data["content"]
            self.local.responses.append(
                {
                    "id": data["id"],
                    "model": data["model"],
                    "stop_reason": data["stop_reason"],
                    "usage": data["usage"],
                    "seconds": round(time.time() - started, 2),
                }
            )
            messages.append({"role": "assistant", "content": content})
            log.add(content)
            if response.stop_reason == "tool_use":
                messages.append({"role": "user", "content": self._tool_results(test, content, log)})
            if self._found_at(test, log) or len(log.iterations) >= MAX_ROUNDS:
                return None
            if response.stop_reason in ("refusal", "max_tokens"):
                return response.stop_reason
            if response.stop_reason not in ("tool_use", "pause_turn"):
                return None
        return "request limit"

    def _search(self, params: dict):
        """Tell Claude about badly formed parameters instead of crashing."""
        schema = self.custom_search.input_schema
        problems = [f"{name} is required." for name in schema["required"] if name not in params]
        for name, value in params.items():
            expected = schema["properties"].get(name)
            if not expected:
                problems.append(f"Unknown parameter: {name}.")
            elif not isinstance(value, TYPES[expected["type"]]) or isinstance(value, bool):
                problems.append(f"{name} must be of type {expected['type']}.")
        if problems:
            return SearchResult([]), {"content": " ".join(problems), "is_error": True}
        return super()._search(params)


def run(system: str, size: int, limit: int | None, folder: Path, client) -> None:
    name = f"{system}_{size}"
    output, partial = folder / f"{name}.json", folder / f"{name}.partial.jsonl"
    if output.exists():
        print(f"{name}: already done", flush=True)
        return
    tests = load_tests()
    if limit:
        tests = tests[:: len(tests) // limit][:limit]  # Evenly spread over the groups.
    saved = [json.loads(line) for line in partial.read_text().splitlines()] if partial.exists() else []
    done = {result["name"]: result for result in saved}
    config = {
        "search_method": system, "model": MODEL, "effort": EFFORT, "tools_available": size,
        "max_iterations": MAX_ROUNDS, "max_requests": MAX_REQUESTS, "parallel_tests": PARALLEL,
        "test_cases": "test_cases/golden.json",
        "started": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    runner = PaperRunner(client, config, build(size))
    lock = threading.Lock()

    def one(test) -> None:
        if test.name in done:
            return
        result = runner.run_with_retries(test)
        with lock:
            done[test.name] = result
            with partial.open("a") as file:
                file.write(json.dumps(result, ensure_ascii=False) + "\n")

    with ThreadPoolExecutor(PARALLEL) as pool:
        list(pool.map(one, tests))
    config["finished"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    results = [done[test.name] for test in tests]
    output.write_text(json.dumps({"config": config, "results": results}, indent=2, ensure_ascii=False))
    partial.unlink()
    needed = [r for r in results if r["needs_tools"]]
    found = sum(r["found_at"] is not None for r in needed)
    errors = [r["error"] for r in results if r["error"]]
    print(f"{datetime.now():%T} {name}: found {found}/{len(needed)}, errors {errors}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("system", choices=SYSTEMS)
    parser.add_argument("--sizes", type=int, nargs="+", default=SIZES, choices=SIZES)
    parser.add_argument("--tests", type=int)
    parser.add_argument("--out", default="runs")
    args = parser.parse_args()
    folder = HERE / args.out
    folder.mkdir(exist_ok=True)
    client = gzip_client()
    for size in args.sizes:
        run(args.system, size, args.tests, folder, client)


if __name__ == "__main__":
    main()

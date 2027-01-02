import json
import threading
import time
from dataclasses import asdict, dataclass, field

from anthropic import Anthropic, APIError

from .search_log import SearchLog
from .search_tools import CUSTOM_SEARCH_TOOLS, SearchResult
from .test_case import TestCase
from .tool_catalog import ToolCatalog

ANTHROPIC_SEARCH_TOOLS = {
    "bm25": {"type": "tool_search_tool_bm25_20251119", "name": "tool_search_tool_bm25"},
    "regex": {"type": "tool_search_tool_regex_20251119", "name": "tool_search_tool_regex"},
}


ATTEMPTS = 3  # Only API and search service failures are retried, never misses.
TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "array": list, "object": dict}


class SearchToolError(Exception):
    """A bug in a custom search tool, as opposed to bad parameters from Claude."""


@dataclass
class TestResult:
    name: str
    needs_tools: bool
    found_at: int | None = None  # The iteration that found the last expected tool.
    iterations: int = 0
    missing_tools: list[list[str]] = field(default_factory=list)
    irrelevant_tools: list[str] = field(default_factory=list)
    seconds: float = 0
    error: str | None = None
    searches: list[dict] = field(default_factory=list)
    messages: list[dict] = field(default_factory=list)


class TestRunner:
    """Runs one test: talks to Claude until the tools are found or Claude stops."""

    def __init__(self, client: Anthropic, config: dict, catalog: ToolCatalog):
        self.client = client
        self.config = config
        self.max_iterations = config["max_iterations"]
        self.max_requests = config["max_requests"]
        self.custom_search = None
        self.local = threading.local()

        method = config["search_method"]
        if method in ANTHROPIC_SEARCH_TOOLS:
            search_tool = ANTHROPIC_SEARCH_TOOLS[method]
        elif method in CUSTOM_SEARCH_TOOLS:
            self.custom_search = CUSTOM_SEARCH_TOOLS[method](catalog.tools)
            search_tool = self.custom_search.definition()
        else:
            options = ", ".join([*ANTHROPIC_SEARCH_TOOLS, *CUSTOM_SEARCH_TOOLS])
            raise ValueError(f"Unknown search_method {method!r}. Use one of: {options}")
        self.tools = [search_tool, *catalog.deferred()]

    def run_with_retries(self, test: TestCase) -> dict:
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

    def run(self, test: TestCase) -> TestResult:
        messages, log, error = list(test.messages), SearchLog(), None
        started = time.time()
        try:
            error = self._chat(test, messages, log)
        except APIError as api_error:
            error = str(api_error)
        except SearchToolError as search_error:
            error = f"Search tool crashed: {search_error!r}"
        return self._score(test, messages, log, time.time() - started, error)

    def _chat(self, test: TestCase, messages: list[dict], log: SearchLog) -> str | None:
        for _ in range(self.max_requests):
            started = time.time()
            response = self.client.messages.create(
                model=self.config["model"],
                max_tokens=16000,
                output_config={"effort": self.config["effort"]},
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
            if self._found_at(test, log) or len(log.iterations) >= self.max_iterations:
                return None
            if response.stop_reason in ("refusal", "max_tokens"):
                return response.stop_reason
            if response.stop_reason not in ("tool_use", "pause_turn"):
                return None  # Claude finished. A paused turn continues when resent.
        return "request limit"

    def _tool_results(self, test: TestCase, content: list[dict], log: SearchLog) -> list[dict]:
        """Run custom searches. Any other tool gets a fake result, because real tools never run."""
        results, queries, found, seconds, tokens, cost = [], [], [], [], 0, 0
        for block in content:
            if block["type"] != "tool_use":
                continue
            if self.custom_search and block["name"] == self.custom_search.name:
                search, result = self._search(block["input"])
                queries.append(block["input"])
                found += search.names
                tokens += search.tokens
                cost += search.cost
                if not result.get("is_error"):
                    seconds.append(search.seconds)
            else:
                mock = test.mock_results.get(block["name"], {"status": "ok"})
                result = {"content": json.dumps(mock)}
            results.append({"type": "tool_result", "tool_use_id": block["id"], **result})
        if queries:
            log.add_iteration(queries, found, tokens, cost, seconds)
        return results

    def _search(self, params: dict) -> tuple[SearchResult, dict]:
        """Run the custom search tool. Returns what it found and the result for Claude."""
        if problems := self._problems(params):
            return SearchResult([]), {"content": " ".join(problems), "is_error": True}
        started = time.perf_counter()
        try:
            search = self.custom_search.search(**params)
        except ValueError as error:
            return SearchResult([]), {"content": str(error), "is_error": True}
        except Exception as error:
            raise SearchToolError(error) from error
        if isinstance(search, list):
            search = SearchResult(search)
        search.seconds = round(time.perf_counter() - started, 4)
        search.names = list(dict.fromkeys(search.names))
        if not search.names:
            return search, {"content": "No tools found."}
        # The API swaps each reference for the full tool definition.
        references = [{"type": "tool_reference", "tool_name": name} for name in search.names]
        return search, {"content": references}

    def _problems(self, params: dict) -> list[str]:
        """Badly formed parameters. Claude is told about them, so it can try again."""
        schema = self.custom_search.input_schema
        problems = [f"{name} is required." for name in schema.get("required", []) if name not in params]
        for name, value in params.items():
            expected = schema["properties"].get(name)
            if not expected:
                problems.append(f"Unknown parameter: {name}.")
            elif not isinstance(value, TYPES[expected["type"]]) or (
                isinstance(value, bool) and expected["type"] != "boolean"
            ):
                problems.append(f"{name} must be of type {expected['type']}.")
        return problems

    def _found_at(self, test: TestCase, log: SearchLog) -> int | None:
        if not test.expected_tools:
            return None
        for n in range(1, min(len(log.iterations), self.max_iterations) + 1):
            if not test.missing(log.loaded(n)):
                return n
        return None

    def _score(self, test, messages, log, seconds, error) -> TestResult:
        found_at = self._found_at(test, log)
        # Ignore searches Claude made after everything was already found.
        iterations = found_at or min(len(log.iterations), self.max_iterations)
        loaded = log.loaded(iterations)
        return TestResult(
            name=test.name,
            needs_tools=bool(test.expected_tools),
            found_at=found_at,
            iterations=iterations,
            missing_tools=[sorted(group) for group in test.missing(loaded)],
            irrelevant_tools=sorted(test.irrelevant(loaded)),
            seconds=round(seconds, 2),
            error=error,
            searches=log.iterations,
            messages=messages,
        )

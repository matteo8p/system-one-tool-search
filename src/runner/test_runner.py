import json
import time
from dataclasses import dataclass, field

from anthropic import Anthropic, APIError

from .search_log import SearchLog
from .test_case import TestCase
from .tool_catalog import ToolCatalog

SEARCH_TOOLS = {
    "bm25": {"type": "tool_search_tool_bm25_20251119", "name": "tool_search_tool_bm25"},
    "regex": {"type": "tool_search_tool_regex_20251119", "name": "tool_search_tool_regex"},
}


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
        self.tools = [SEARCH_TOOLS[config["search_method"]], *catalog.deferred()]

    def run(self, test: TestCase) -> TestResult:
        messages, log, error = list(test.messages), SearchLog(), None
        started = time.time()
        try:
            error = self._chat(test, messages, log)
        except APIError as api_error:
            error = str(api_error)
        return self._score(test, messages, log, time.time() - started, error)

    def _chat(self, test: TestCase, messages: list[dict], log: SearchLog) -> str | None:
        for _ in range(self.max_iterations):
            response = self.client.messages.create(
                model=self.config["model"],
                max_tokens=16000,
                output_config={"effort": self.config["effort"]},
                tools=self.tools,
                messages=messages,
            )
            content = response.to_dict(mode="json")["content"]
            messages.append({"role": "assistant", "content": content})
            log.add(content)

            if self._found_at(test, log) or len(log.iterations) >= self.max_iterations:
                return None
            if response.stop_reason in ("refusal", "max_tokens"):
                return response.stop_reason
            if response.stop_reason == "tool_use":
                messages.append({"role": "user", "content": self._mock_results(test, content)})
            elif response.stop_reason != "pause_turn":  # A paused turn continues when resent.
                return None
        return None

    def _mock_results(self, test: TestCase, content: list[dict]) -> list[dict]:
        """Real tools never run. Claude gets a fake result so it can keep going."""
        return [
            {
                "type": "tool_result",
                "tool_use_id": block["id"],
                "content": json.dumps(test.mock_results.get(block["name"], {"status": "ok"})),
            }
            for block in content
            if block["type"] == "tool_use"
        ]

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

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class TestCase:
    name: str
    messages: list[dict]
    # Every entry must be found. A list inside means any one of its tools is correct.
    expected_tools: list[str | list[str]]
    # Useful but not required, so they don't count as irrelevant.
    acceptable_tools: list[str] = field(default_factory=list)
    # Fake results by tool name, for tests that need more than a plain success.
    mock_results: dict = field(default_factory=dict)

    @staticmethod
    def load_all(path: Path) -> list["TestCase"]:
        return [TestCase(**case) for case in json.loads(path.read_text())]

    def expected_groups(self) -> list[set[str]]:
        return [{e} if isinstance(e, str) else set(e) for e in self.expected_tools]

    def labeled(self) -> set[str]:
        return set(self.acceptable_tools).union(*self.expected_groups())

    def missing(self, loaded: set[str]) -> list[set[str]]:
        return [group for group in self.expected_groups() if not group & loaded]

    def irrelevant(self, loaded: set[str]) -> set[str]:
        return loaded - self.labeled()

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class SearchResult:
    """Return this from search() instead of a list if the search costs money."""

    names: list[str]
    tokens: int = 0
    cost: float = 0  # US dollars.
    seconds: float = 0  # Filled in by the runner.


class CustomSearchTool(ABC):
    """A tool search tool that runs in our code instead of on Anthropic's servers.

    Subclasses set the three fields below, which Claude sees, and write search().
    """

    name: str
    description: str
    # JSON schema for the parameters Claude can pass. Define any you like.
    input_schema: dict

    def __init__(self, tools: list[dict]):
        # Every available tool: {"name", "description", "input_schema"}.
        self.tools = tools

    @abstractmethod
    def search(self, **params) -> list[str] | SearchResult:
        """Return the names of the tools to load, best first.

        Raise ValueError if Claude passed bad parameters. It sees the message and can
        try again. Tests run in parallel, so don't change self in here.
        """

    def definition(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }

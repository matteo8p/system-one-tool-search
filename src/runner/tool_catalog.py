import json
import random
from pathlib import Path

SEED = 2026


class ToolCatalog:
    """The tools Claude can search, loaded from one JSON file per app."""

    def __init__(self, folder: Path):
        # Sorted, because Regex returns matches in catalog order.
        self.tools = [
            tool for path in sorted(folder.glob("*.json")) for tool in json.loads(path.read_text())["tools"]
        ]
        self.names = {tool["name"] for tool in self.tools}
        if len(self.names) != len(self.tools):
            raise ValueError("Two tools have the same name.")

    def shrink(self, size: int, required: set[str]) -> None:
        """Keep the required tools plus random others. Smaller catalogs sit inside bigger ones."""
        if not len(required) <= size <= len(self.tools):
            raise ValueError(f"Catalog size must be between {len(required)} and {len(self.tools)}.")
        others = sorted(self.names - required)
        random.Random(SEED).shuffle(others)
        self.names = required | set(others[: size - len(required)])
        self.tools = [tool for tool in self.tools if tool["name"] in self.names]

    def deferred(self) -> list[dict]:
        """Hide every tool from Claude until a search finds it."""
        return [{**tool, "defer_loading": True} for tool in self.tools]

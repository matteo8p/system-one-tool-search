import json
from pathlib import Path


class ToolCatalog:
    """The tools Claude can search, loaded from one JSON file per app."""

    def __init__(self, folder: Path, apps: list[str]):
        self.tools = []
        for app in apps:
            self.tools += json.loads((folder / f"{app}.json").read_text())["tools"]
        self.names = {tool["name"] for tool in self.tools}

    def deferred(self) -> list[dict]:
        """Hide every tool from Claude until a search finds it."""
        return [{**tool, "defer_loading": True} for tool in self.tools]

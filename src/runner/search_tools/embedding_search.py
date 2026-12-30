import re

import numpy as np
from fastembed import TextEmbedding

from .base import CustomSearchTool

MODEL = "BAAI/bge-small-en-v1.5"  # Runs on this computer, so it needs no API key.
LIMIT = 5  # Per task, the same as Anthropic's BM25.
MAX_LIMIT = 20


class EmbeddingSearch(CustomSearchTool):
    """Finds the tools whose meaning is closest to each task."""

    name = "search_tools"
    description = (
        "Search for tools you can use. Most tools are hidden until you search for them. "
        "List every task you need a tool for, so one search can cover them all. "
        "If the right tool doesn't come back, search again with different wording or a "
        "higher limit."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "tasks": {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    "One short description per action. Name the app if you know it. "
                    "Example: 'Send a message to a Slack channel'."
                ),
            },
            "limit": {
                "type": "integer",
                "minimum": 1,
                "maximum": MAX_LIMIT,
                "description": f"How many tools to return for each task. Default {LIMIT}.",
            },
        },
        "required": ["tasks"],
    }

    def __init__(self, tools: list[dict]):
        super().__init__(tools)
        self.names = [tool["name"] for tool in tools]
        self.model = TextEmbedding(MODEL)
        print(f"Embedding {len(tools)} tools. This takes about a minute.", flush=True)
        self.vectors = np.array(list(self.model.embed([self._text(t) for t in tools], batch_size=64)))

    def search(self, tasks: list[str], limit: int = LIMIT) -> list[str]:
        if not tasks:
            raise ValueError("List at least one task.")
        if not 1 <= limit <= MAX_LIMIT:
            raise ValueError(f"limit must be between 1 and {MAX_LIMIT}.")
        return [name for task in tasks for name in self._search_one(task, limit)]

    def _search_one(self, task: str, limit: int) -> list[str]:
        query = next(iter(self.model.query_embed(task)))
        # Vectors have length 1, so this is cosine similarity.
        scores = self.vectors @ query
        return [self.names[i] for i in np.argsort(-scores)[:limit]]

    def _text(self, tool: dict) -> str:
        # Turn names like Slack_SendMessage into "Slack Send Message".
        name = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", tool["name"]).replace("_", " ")
        return f"{name}: {tool['description']}"

import re

from fastembed.rerank.cross_encoder import TextCrossEncoder

from .base import CustomSearchTool
from .bm25 import BM25

MODEL = "Xenova/ms-marco-MiniLM-L-6-v2"  # Runs on this computer, so it needs no API key.
DESCRIPTION_LIMIT = 600  # Characters, the same as the Jev tool.
SHORTLIST = 100  # Per task, the same as the Jev tool.
LIMIT = 5  # Per task, the same as Anthropic's BM25.
MAX_LIMIT = 20


class RerankSearch(CustomSearchTool):
    """BM25 makes a shortlist for each task, then a standard re-ranker sorts it."""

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
        self.texts = {tool["name"]: self._text(tool) for tool in tools}
        self.bm25 = BM25(tools)
        self.model = TextCrossEncoder(MODEL)

    def search(self, tasks: list[str], limit: int = LIMIT) -> list[str]:
        if not tasks:
            raise ValueError("List at least one task.")
        if not 1 <= limit <= MAX_LIMIT:
            raise ValueError(f"limit must be between 1 and {MAX_LIMIT}.")
        return [name for task in tasks for name in self._search_one(task, limit)]

    def _search_one(self, task: str, limit: int) -> list[str]:
        candidates = self.bm25.search(task, SHORTLIST)
        if not candidates:
            return []
        texts = [self.texts[name] for name in candidates]
        scores = dict(zip(candidates, self.model.rerank(task, texts, batch_size=32)))
        return sorted(candidates, key=scores.get, reverse=True)[:limit]

    def _text(self, tool: dict) -> str:
        # Turn names like Slack_SendMessage into "Slack Send Message".
        name = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", tool["name"]).replace("_", " ")
        return f"{name}: {tool['description'][:DESCRIPTION_LIMIT]}"

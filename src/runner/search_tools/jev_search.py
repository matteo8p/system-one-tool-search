from concurrent.futures import ThreadPoolExecutor

from typesafe_sdk import Noul, RetryPolicy, TypeSafeClient

from .base import CustomSearchTool, SearchResult
from .bm25 import BM25

MODEL = "jev-1.16.0"  # Pinned, because thresholds can shift between versions.
# Regular price in US dollars, without launch discounts. Output tokens are free.
PRICE_PER_MILLION_TOKENS = 0.042  # https://typesafe.ai/pricing
DESCRIPTION_LIMIT = 600  # Characters.

# Defaults, which Claude can change on each search.
QUESTION = "Can this tool help with `task`?"
THRESHOLD = 0.5
SHORTLIST = 100
MAX_SHORTLIST = 200


class JevSearch(CustomSearchTool):
    """BM25 makes a shortlist for each task, then Jev decides which tools fit."""

    name = "search_tools"
    description = (
        "Search for tools you can use. Most tools are hidden until you search for them. "
        "List every task you need a tool for, so one search can cover them all. "
        "Start with only `tasks`. If the right tool doesn't come back, search again with "
        "a lower threshold, a bigger shortlist or a different question."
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
            "threshold": {
                "type": "number",
                "minimum": 0,
                "maximum": 1,
                "description": (
                    "How likely a tool must be to fit, from 0 to 1. Lower it to get more "
                    f"tools, raise it to get fewer. Default {THRESHOLD}."
                ),
            },
            "shortlist": {
                "type": "integer",
                "minimum": 1,
                "maximum": MAX_SHORTLIST,
                "description": (
                    "How many tools to consider for each task, chosen by keyword match. "
                    f"Default {SHORTLIST}."
                ),
            },
            "question": {
                "type": "string",
                "description": (
                    "The yes/no question asked about each tool. Yes must mean the tool "
                    "should be loaded. Write `task` in backticks to refer to the task. "
                    f"Default: '{QUESTION}'"
                ),
            },
        },
        "required": ["tasks"],
    }

    def __init__(self, tools: list[dict]):
        super().__init__(tools)
        self.descriptions = {t["name"]: t["description"][:DESCRIPTION_LIMIT] for t in tools}
        self.bm25 = BM25(tools)
        self.client = TypeSafeClient(model=MODEL, retry=RetryPolicy(max_retries=5))

    def search(
        self,
        tasks: list[str],
        threshold: float = THRESHOLD,
        shortlist: int = SHORTLIST,
        question: str = QUESTION,
    ) -> SearchResult:
        if not tasks:
            raise ValueError("List at least one task.")
        if not 0 <= threshold <= 1:
            raise ValueError("threshold must be between 0 and 1.")
        if not 1 <= shortlist <= MAX_SHORTLIST:
            raise ValueError(f"shortlist must be between 1 and {MAX_SHORTLIST}.")

        def search_one(task: str) -> tuple[list[str], int]:
            return self._search_one(task, threshold, shortlist, question)

        with ThreadPoolExecutor(len(tasks)) as pool:
            results = list(pool.map(search_one, tasks))
        names = [name for found, _ in results for name in found]
        tokens = sum(used for _, used in results)
        return SearchResult(names, tokens, tokens * PRICE_PER_MILLION_TOKENS / 1_000_000)

    def _search_one(
        self, task: str, threshold: float, shortlist: int, question: str
    ) -> tuple[list[str], int]:
        """Return the tools that fit the task, and how many tokens Jev read."""
        candidates = self.bm25.search(task, shortlist)
        if not candidates:
            return [], 0
        response = self.client.system_one(
            state={"task": task},
            questions={name: self._question(question, name) for name in candidates},
        )
        if response.usage.input_tokens is None:
            raise RuntimeError("Jev did not report its token usage, so the cost is unknown.")
        scores = {name: answer.noul for name, answer in response.nouls.items()}
        fits = [name for name in candidates if scores[name] >= threshold]
        return sorted(fits, key=scores.get, reverse=True), response.usage.input_tokens

    def _question(self, question: str, name: str) -> Noul:
        return Noul(
            instructions={
                "question": question,
                "tool": name,
                "description": self.descriptions[name],
            }
        )

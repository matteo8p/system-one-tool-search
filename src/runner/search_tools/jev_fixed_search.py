from .base import SearchResult
from .jev_search import JevSearch


class JevFixedSearch(JevSearch):
    """The Jev search with its default settings, which Claude can't change."""

    description = (
        "Search for tools you can use. Most tools are hidden until you search for them. "
        "List every task you need a tool for, so one search can cover them all. "
        "If the right tool doesn't come back, search again with different wording."
    )
    input_schema = {
        "type": "object",
        "properties": {"tasks": JevSearch.input_schema["properties"]["tasks"]},
        "required": ["tasks"],
    }

    def search(self, tasks: list[str]) -> SearchResult:
        return super().search(tasks)

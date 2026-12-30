class SearchLog:
    """Records each search and the tools it loaded.

    An iteration is one round of searching. Searches sent together, before any
    result comes back, count as one iteration.
    """

    def __init__(self):
        self.iterations: list[dict] = []
        self._waiting = False

    def add(self, content: list[dict]) -> None:
        """Record the searches Anthropic's servers ran during a response."""
        for block in content:
            if block["type"] == "server_tool_use":
                if not self._waiting:
                    self.iterations.append({"queries": [], "tools": []})
                self.iterations[-1]["queries"].append(block["input"])
                self._waiting = True
            elif block["type"] == "tool_search_tool_result":
                # A failed search has no tool_references.
                found = block["content"].get("tool_references", [])
                self.iterations[-1]["tools"] += [tool["tool_name"] for tool in found]
                self._waiting = False

    def add_iteration(
        self, queries: list[dict], tools: list[str], tokens: int, cost: float, seconds: list[float]
    ) -> None:
        """Record one round of searches run by a custom search tool.

        `seconds` has one entry per search, leaving out any with bad parameters.
        """
        self.iterations.append(
            {
                "queries": queries,
                "tools": tools,
                "tokens": tokens,
                "cost": cost,
                "seconds": seconds,
            }
        )

    def loaded(self, iterations: int) -> set[str]:
        """Tools loaded within the first N iterations."""
        return {tool for i in self.iterations[:iterations] for tool in i["tools"]}

# Custom Tool Search Spec

A custom search tool replaces Anthropic's tool search with our own code. It gets the full list of tools and whatever parameters Claude passes, and returns the tools to load. The tests and metrics are the same as for BM25 and Regex.

# Writing one

Create a class in `src/runner/search_tools/`:

```python
class KeywordSearch(CustomSearchTool):
    name = "search_tools"
    description = "Search for tools you can use. Most tools are hidden until you search for them."
    input_schema = {
        "type": "object",
        "properties": {
            "keyword": {"type": "string", "description": "What the tool should do."},
            "app": {"type": "string", "description": "Only search this app, such as Slack."},
        },
        "required": ["keyword"],
    }

    def search(self, keyword: str, app: str = "") -> list[str]:
        return [
            tool["name"]
            for tool in self.tools
            if tool["name"].startswith(app) and keyword.lower() in tool["description"].lower()
        ][:5]
```

1. **Parameters:** define any you like in `input_schema`. Each one arrives as an argument to `search()`. Give optional ones a default.
2. **Tools:** `self.tools` holds every available tool, with its `name`, `description` and `input_schema`.
3. **Setup:** to load a model or build an index once per run, override `__init__(self, tools)` and call `super().__init__(tools)`.
4. **Result:** return tool names, best first. Return only the ones worth loading, because extras count as irrelevant.
5. **Cost:** if a search calls a paid API, return `SearchResult(names, tokens, cost)` instead of a list. The cost is in US dollars. See `jev_search.py`.

Then add it to `CUSTOM_SEARCH_TOOLS` in `src/runner/search_tools/__init__.py`, and use that key as the `search_method` in a config:

```python
CUSTOM_SEARCH_TOOLS = {
    "custom_regex": RegexSearch,
    "keyword": KeywordSearch,
}
```

`regex_search.py` is a working example.

# How it works

1. Claude sees only the custom search tool. Every other tool is sent with `defer_loading: true`, so it stays hidden.
2. Claude calls the search tool with the parameters it chooses.
3. The runner calls `search()` and sends the names back as `tool_reference` blocks. The API swaps those for the full tool definitions.
4. If every expected tool is loaded, the test stops. If not, Claude continues and can search again.

This is Anthropic's documented way to build [custom tool search](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool#custom-tool-search-implementation).

# Rules

- **Iterations:** searches Claude sends together count as one iteration, the same as for BM25 and Regex.
- **Nothing found:** Claude is told "No tools found."
- **Bad parameters:** raise `ValueError`. Claude sees the message and can try again. The search still counts as an iteration.
- **Bugs:** any other exception marks the test as an error, so a broken tool doesn't look like a low score.
- **Unknown tool names:** the API rejects them if the conversation continues, and the test is marked as an error.

# Comparing with BM25 and Regex

Found rate, iterations and irrelevant tools are comparable. **Average seconds is not:** a custom search stops as soon as the tools are found, while Anthropic's search runs inside a request that has to finish first. A custom search also needs an extra request for each round.

# Not included

- `search()` only sees what Claude passes. It can't read the conversation.
- Claude still decides when to search. Choosing tools before Claude starts would be a separate addition.

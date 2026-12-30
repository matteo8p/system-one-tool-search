# Technical Spec: Tool Search Evals (MVP)

This measures whether tool search finds the right tools, in as few iterations as possible. See [BASELINE.md](../Research/BASELINE.md) for the reasoning.

# Config

```json
{
  "search_method": "bm25",
  "model": "claude-haiku-5-5",
  "effort": "medium",
  "max_iterations": 10,
  "parallel_tests": 4,
  "test_cases": "test_cases/golden.json",
  "apps": ["Asana", "Gmail", "Slack"]
}
```

- `search_method` is `bm25`, `regex`, or a custom search tool. See [CUSTOM_TOOL_SEARCH_SPEC.md](CUSTOM_TOOL_SEARCH_SPEC.md).
- `apps` are file names in `src/tools/`. There are 129 to choose from.
- There is no system prompt.

# Test case

```json
{
  "name": "Slack - Send message",
  "messages": [{ "role": "user", "content": "Post in #general that I'm out tomorrow." }],
  "expected_tools": [["Slack_SendMessage", "SlackApi_SendSlackMessage"]],
  "acceptable_tools": ["Slack_ListConversations"],
  "mock_results": {}
}
```

- `expected_tools`: every entry must be found. A list inside means any one of its tools is correct. Empty means no tool is needed.
- `acceptable_tools` (optional): useful tools that don't count as irrelevant.
- `mock_results` (optional): fake results by tool name. Other tools return `{"status": "ok"}`.

# How a test runs

1. Send the conversation to Claude with every tool hidden behind tool search.
2. Record each round of searching and the tools it loaded. Searches sent together count as one iteration.
3. Stop when every expected tool is found, Claude finishes, or the limit is reached. The limit applies to both iterations and API requests.
4. If Claude calls a tool first, return a fake result and continue. Real tools never run.

API errors, refusals and cut-off answers are counted as errors, not misses.

# Results

Each run saves one JSON file with the config, a summary, and every test's searches and full conversation. The summary has:

- % of tests with all tools found within 1, 2, 3 and 10 iterations
- Average iterations to find all tools
- Average irrelevant tools loaded
- Average seconds per test

Cost is not measured in the MVP.

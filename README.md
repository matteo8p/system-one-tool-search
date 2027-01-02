# system-one-tool-search
Evaluating the effectiveness of System One models in tool search for agents. 

The first step is a baseline: does Anthropic's BM25 or Regex tool search find the right tools, in as few iterations as possible?

## Run it

You need [uv](https://docs.astral.sh/uv/) and an Anthropic API key. Runs cost money and have no spending limit.

```bash
export ANTHROPIC_API_KEY=...
cd src
uv run main.py configs/bm25_large.json
uv run main.py configs/regex_large.json
```

Two more searches use small models that run on your computer, so they need no extra key. The first run downloads the model.

```bash
uv run main.py configs/embedding_large.json  # Standard embedding search
uv run main.py configs/rerank_large.json     # BM25 plus a standard re-ranker
```

To run the System One search, also set a [TypeSafe](https://console.typesafe.ai) key:

```bash
export TYPESAFE_API_KEY=...
uv run main.py configs/jev_large.json        # Claude can change the settings
uv run main.py configs/jev_fixed_large.json  # Settings stay at their defaults
```

Each run prints a summary and saves it to `src/results/`, along with every full conversation.

## What's in `src/`

| Path | Contents |
|---|---|
| `main.py` | Starts a run |
| `configs/` | Search method, model, apps and test file for each run |
| `test_cases/` | Conversations and the tools that should be found for them. `golden.json` has 100 tests: 20 each that need no tools, 1, 2-3, 4-5 and 6-8 |
| `tools/` | Tool schemas, one file per app |
| `runner/evaluation.py` | `Evaluation`: runs all tests and summarizes the results |
| `runner/test_runner.py` | `TestRunner`: runs one test against Claude |
| `runner/search_log.py` | `SearchLog`: records each search and the tools it loaded |
| `runner/search_tools/` | `CustomSearchTool`: build your own tool search tool here |
| `runner/test_case.py` | `TestCase`: one test and its expected tools |
| `runner/tool_catalog.py` | `ToolCatalog`: loads the tools for the chosen apps |
| `toolret/` | Tests the search methods on ToolRet, a public benchmark. See its [README](src/toolret/README.md) |

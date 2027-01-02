# Scaling Agents & MCP to Thousands of Tools

**Improving Tool Search with a Decision Model (Jev)**, by Matthew Wang

[Read the paper (PDF)](Scaling-Agents-and-MCP-to-Thousands-of-Tools.pdf)

An agent connected to many apps can have thousands of tools, too many to fit in its context. Tool search hides them and lets the agent look up the ones it needs. That only works if the search finds the right tools.

We gave an agent up to 7,598 tools and compared five ways to search them, over 2,500 conversations.

## What we found

**Keyword search breaks down as tools scale. BM25 + Jev and BM25 + MiniLM hold up.** Jev is a decision model by TypeSafe that answers yes/no questions with a probability. BM25 picks 100 candidates for each task, then Jev judges each one.

<img src="src/paper/figures/readme/1_catalog_growth.png" width="640" alt="Line chart of requests with every tool found, from 500 to 7,598 tools. BM25 + Jev ends at 94%, BM25 + MiniLM at 89%, embeddings at 75%, BM25 at 51% and Regex at 11%.">

**BM25 + Jev loads about a third as many irrelevant tools as the next best system.** The others return a set number of tools, so they nearly always include some the agent doesn't need.

<img src="src/paper/figures/readme/2_irrelevant_tools.png" width="640" alt="Line chart of irrelevant tools loaded per request. At 7,598 tools, BM25 + Jev loads 3.6, BM25 + MiniLM 11.0, embeddings 12.1 and BM25 16.7.">

At 7,598 tools:

| Search method | Found every tool | Found with a single search call | Irrelevant tools loaded |
|---|---:|---:|---:|
| **BM25 + Jev** | **94%** | **90%** | **3.6** |
| BM25 + MiniLM | 89% | 79% | 11.0 |
| Embeddings | 75% | 68% | 12.1 |
| BM25 (Anthropic) | 51% | 19% | 16.7 |
| Regex (Anthropic) | 11% | 1% | 71.9 |

**Why it matters.** Agents may be able to work with thousands of tools with little loss in search performance, so developers would have fewer limits on how many tools they offer.

**What to keep in mind**
- BM25 + Jev finds significantly more than Regex, BM25 and embeddings. Its lead over BM25 + MiniLM is not significant (p = 0.39). Its lead in irrelevant tools is significant against every system.
- Anthropic's searches take one query per call, which holds down their single-call numbers.
- We used one model (Claude Haiku 5.5), 100 test cases and one run of each. We measured whether tools were found, not whether the agent finished the task.

## What's in this repo

```
Scaling-Agents-and-MCP-to-Thousands-of-Tools.pdf
src/
  main.py           Starts a run
  configs/          One settings file per search method
  evals/            The 100 test cases
  tools/            7,598 tool definitions, one file per app
  runner/           The agent, the scoring and the search tools
  analysis/         Scripts behind the paper's numbers and charts
  paper/            LaTeX source and figures
runs/
  transcripts/      All 2,500 conversations, one file per method and catalog size
  results.csv       One row per conversation
  significance.json Statistical tests
  failures.json     Why each failed request failed, labeled by Claude Sonnet 5.6
  jev_misses.json   Where BM25 + Jev lost each missing tool
  shortlist_check.json  Where other shortlists rank those tools
  timing.json       Time and cost of each search
  tool_tokens.json  Context tokens each irrelevant tool takes up
  catalogs.json     The tools in each catalog size
```

## Run it yourself

You need [uv](https://docs.astral.sh/uv/) and an [Anthropic API key](https://platform.claude.com). BM25 + Jev also needs a [TypeSafe key](https://console.typesafe.ai).

```bash
cd src
cp .env.example .env    # Then add your keys
uv run --env-file .env main.py configs/jev.json --sizes 500 --tests 5
```

That is a small trial. Leave out `--sizes` and `--tests` to run all 100 test cases at all five catalog sizes. The other configs are `regex`, `bm25`, `embedding` and `rerank` (BM25 + MiniLM). The last two download a small model and run it on your computer.

Each run prints a summary and saves every conversation to `runs/local/`. If it stops halfway, run it again to continue. **There is no spending limit.** In our runs, a full set cost about $20 for Regex, $1.70 for BM25, $1.10 for BM25 + Jev and $0.55 each for the other two.

### Try your own

- **Settings:** copy a file in `configs/` and change the model, effort, search limit or catalog sizes.
- **Test cases:** edit `evals/test_cases.json`. Each has the user's messages and the `expected_tools`. A list inside `expected_tools` means any one of those tools is correct. `acceptable_tools` are useful but not required.
- **Tools:** add a JSON file to `tools/` in the same format as the others. This changes which tools are picked for the smaller catalogs.
- **Search method:** add a class to `runner/search_tools/`, list it in that folder's `__init__.py`, then use its name as `search_method` in a config:

```python
from .base import CustomSearchTool


class MySearch(CustomSearchTool):
    name = "search_tools"
    description = "Search for tools you can use. Most tools are hidden until you search for them."
    input_schema = {
        "type": "object",
        "properties": {"query": {"type": "string"}},
        "required": ["query"],
    }

    def search(self, query: str) -> list[str]:
        """Return the names of the tools to load, best first."""
        return [tool["name"] for tool in self.tools if query.lower() in tool["description"].lower()][:5]
```

### Check the paper's numbers

These use the saved transcripts, so they need no API keys:

```bash
cd src
uv run -m analysis.results                   # Rebuilds runs/results.csv
uv run -m analysis.significance              # Rebuilds runs/significance.json
uv run --group charts -m analysis.charts     # Redraws the charts
```

The other scripts in `analysis/` produced the rest of `runs/`. Most of them call paid APIs.

## Credits

The tool definitions come from [Arcade](https://www.arcade.dev)'s public catalog. The author has no ties to TypeSafe, Arcade or Anthropic. The code is under the [MIT License](LICENSE).

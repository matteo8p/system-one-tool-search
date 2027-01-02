# Scaling Agents & MCP to Thousands of Tools: Improving Tool Search with a Decision Model (Jev)

Matthew Wang · [Read the paper (PDF)](Scaling-Agents-and-MCP-to-Thousands-of-Tools.pdf)

## Overview

MCP server and agent developers are limited in how many tools they can give an agent, because every tool definition takes up context. Tool search removes that limit by hiding tools until the agent looks them up, but it only works if the search finds the right ones.

We gave an agent up to 7,598 tools and compared five search methods over 2,500 conversations. BM25 + Jev, which filters keyword search results with a decision model by TypeSafe, keeps finding the right tools as the number of tools grows. BM25 + MiniLM, which re-ranks them with a small open model, also holds up. Keyword search and embeddings alone do not. BM25 + Jev also loads a third as many irrelevant tools as the next best method, and a single search call is enough 90% of the time. The tradeoff is the added cost of the decision model, about $0.0005 per task per search.

These early results suggest that BM25 + Jev and BM25 + MiniLM are valid methods for scaling agents to thousands of tools with little loss in search performance. Developers could build MCP servers and agents with fewer limits on how many tools they offer. Exposing fewer irrelevant tools saves context and leaves the agent fewer wrong options, and needing fewer searches lets it start working sooner. MCP gateways, agent SDKs and production agents are natural places to adopt better tool search.

## What we found

### 1. BM25 + Jev keeps finding the right tools as the number of tools scales

It finds every needed tool for 96% of requests at 500 tools and 94% at 7,598, a drop that is within noise. BM25 + MiniLM also holds up, going from 95% to 89%.

<img src="src/paper/figures/readme/1_catalog_growth.png" width="640" alt="Line chart of requests with every tool found, from 500 to 7,598 tools. BM25 + Jev ends at 94%, BM25 + MiniLM at 89%, embeddings at 75%, BM25 at 51% and Regex at 11%.">

### 2. Keyword search and embeddings alone do not scale to thousands of tools

Over the same range, BM25 falls from 89% to 51%, Regex from 60% to 11%, and embeddings from 99% to 75%.

### 3. BM25 + Jev significantly reduces irrelevant tools exposed

It loads a third as many irrelevant tools as the next best method. The others return a set number of top results, so they almost always expose the agent to tools it doesn't need.

<img src="src/paper/figures/readme/2_irrelevant_tools.png" width="640" alt="Line chart of irrelevant tools loaded per request. At 7,598 tools, BM25 + Jev loads 3.6, BM25 + MiniLM 11.0, embeddings 12.1 and BM25 16.7.">

### 4. A single search call is enough 90% of the time with BM25 + Jev

That compares to 79% for BM25 + MiniLM and 68% for embeddings. Fewer searches mean the agent can start working sooner.

### 5. BM25 + Jev costs about $0.0005 per task per search

This is the tradeoff of using a decision model, and it could get expensive at scale. Embeddings and MiniLM can run on your own computer, with no API fee.

### Results at 7,598 tools

| Search method | Found every tool | Found with a single search call | Irrelevant tools loaded |
|---|---:|---:|---:|
| **BM25 + Jev** | **94%** | **90%** | **3.6** |
| BM25 + MiniLM | 89% | 79% | 11.0 |
| Embeddings | 75% | 68% | 12.1 |
| BM25 (Anthropic) | 51% | 19% | 16.7 |
| Regex (Anthropic) | 11% | 1% | 71.9 |

## Limitations

- **BM25 + Jev and BM25 + MiniLM are close.** The gap in tools found (94% and 89%) is not statistically significant. The gap in irrelevant tools is.
- **Anthropic's searches take one query per call.** This holds down their single-call numbers.
- **This is a small, early study.** We used one model (Claude Haiku 5.5) and ran each test case once per method and catalog size.
- **We only measured search.** We checked whether the agent found the right tools, not whether it finished the task.

The [paper](Scaling-Agents-and-MCP-to-Thousands-of-Tools.pdf) covers the method, statistical tests and failures in full.

## Explore the repo

- **[STARTING.md](STARTING.md):** run the experiments, or test your own search method, tools and test cases
- **[`src/`](src):** the agent, search methods, test cases and analysis
- **[`runs/`](runs):** every conversation and the data behind the paper

## Credits

The tool definitions come from [Arcade](https://www.arcade.dev)'s public catalog. The author has no ties to TypeSafe, Arcade or Anthropic. The code is under the [MIT License](LICENSE).

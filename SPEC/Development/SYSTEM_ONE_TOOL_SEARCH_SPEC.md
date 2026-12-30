# System One Tool Search Spec

A custom tool search tool that uses Jev, TypeSafe's System One model, to decide which tools to load. It's built on the [custom tool search primitive](CUSTOM_TOOL_SEARCH_SPEC.md).

**Status:** built, not yet run against the real Jev API.

# Recommendation

Use BM25 to narrow 7,598 tools down to 100, then have Jev judge each of the 100 and load only the ones that fit.

1. Claude calls the search tool with a list of tasks, such as `["Send a message to a Slack channel"]`.
2. For each task, BM25 picks the 100 closest tools. This runs locally and is free.
3. One Jev request per task asks a yes/no question about each of the 100 tools: can this tool help with the task?
4. The tool returns every tool that Jev rates at 0.5 or higher (the default threshold). There is no fixed number: it can be none, one or several.

# Why this design

**BM25 already finds the right tool. It just ranks it too low.** I replayed the first searches Claude wrote in the 7,598-tool BM25 run (Haiku 5.5) through a local BM25. All needed tools were in:

| BM25 results kept, per query | Tests |
|---|---|
| Top 1 | 29 of 69 |
| Top 5 | 57 of 69 |
| Top 20 | 68 of 69 |
| Top 50 | 69 of 69 |

Anthropic's search returns 5 by default, so the right tool is often just out of view. Returning 50 would fix that but flood Claude with irrelevant tools. Picking the right few out of 100 is the kind of quick decision Jev is made for.

**TypeSafe recommends the same pattern.** In their [re-ranking example](https://docs.typesafe.ai/cookbooks/rerank_typesafe), BM25 made a shortlist of 30 legal passages and Jev re-ranked it. The right passage came first for 30% of searches, up from 5%.

**Claude should still write the search.** Using the user's last message as the search found everything in the top 50 for only 43 of 70 tests. Follow-ups like "Perfect, put it up" don't say what they need.

# How Jev works

You send Jev a `state` (the context) and typed questions. It returns probabilities, not text. The facts that matter here:

- **Noul:** a yes/no question. Returns the probability of yes. Each one is judged separately.
- **Choice:** picks one option from up to 255. The probabilities add up to 1.
- **Many questions at once:** questions in a request are answered in parallel. A request holds 64k tokens, and the state plus any one question can use 32k.
- **Price:** $0.042 per million input tokens. Output is free. Jev 1.16 is half price through December 31, 2026.
- **Weak spots:** it reads questions literally, gets worse with irrelevant context, and in a Choice leans toward the first option.

**Why Noul and not Choice:** some requests have two correct tools, such as `Slack_SendMessage` and `SlackApi_SendSlackMessage`. A Choice would split the probability between them. A Choice must also pick something even when nothing fits, while Nouls can all say no.

# The options compared

Estimates for one search over 7,598 tools, at the standard price:

| Option | Jev requests | Tokens | Cost per search | Main risk |
|---|---|---|---|---|
| **BM25 top 100, then Jev** | 1 | ~15k | ~$0.0006 | BM25 misses the tool |
| Jev on every tool, first sentence only | 5+ | ~250k | ~$0.011 | Rate limits, less detail |
| Jev on every tool, full description | 14+ | ~800k | ~$0.033 | Rate limits, cost |
| Jev picks the app, then the tool | 2+ | Varies | Not estimated | A wrong app can't be recovered |

Judging every tool is worth trying later. In TypeSafe's [5,000-film example](https://docs.typesafe.ai/cookbooks/infinite_cardinality_choice), it beat an embedding shortlist, because that shortlist kept the right film only 35% of the time. Ours has kept the right tool so far, so there's little to gain yet.

# What Claude sees

| Parameter | Default | What it does |
|---|---|---|
| `tasks` (required) | | A list of short descriptions, one per action. Each task gets its own Jev request, so the context stays small. |
| `threshold` | 0.5 | How likely a tool must be to fit, from 0 to 1. |
| `shortlist` | 100 | How many tools BM25 passes to Jev for each task. The maximum is 200. |
| `question` | "Can this tool help with `task`?" | The yes/no question Jev answers about each tool. |

Claude is told to start with only `tasks`, and to change the others if the right tool doesn't come back.

## Choosing the default threshold

There's no agreed best value. Published examples range from 0.3 to 0.7:

| Source | Threshold | Used for |
|---|---|---|
| [FastMCP Jev tool search](https://github.com/PrefectHQ/fastmcp/blob/main/fastmcp_slim/fastmcp/experimental/transforms/jev_search.py) | 0.30 | Does this tool do the specific thing asked? |
| [TypeSafe skill suggestion](https://docs.typesafe.ai/cookbooks/skill_suggestion) | 0.30 | Does the best skill do what was asked? |
| [TypeSafe RAG passages](https://docs.typesafe.ai/cookbooks/classifying_rag_passages) | 0.45 | Is this passage relevant? |
| [dsh-jev](https://github.com/buberlo/dsh-jev/blob/main/docs/policy.md) | 0.50 | Is this skill relevant? |
| [TypeSafe Noul guide](https://docs.typesafe.ai/primitives/noul) | 0.70 | General starting point |

The two closest examples, FastMCP and skill suggestion, pair a **strict** question with a **low** threshold of 0.3. We use a **looser** question, which should score more tools higher, so we kept 0.5. If tools are still missed, try 0.3 next. Changing both at once would hide which one helped.

## Choosing the question

The first version asked "Does this tool directly do `task`?". It was too strict: Jev turned down the right tool in 3 tests because of extra details in the task.

# Code

- `src/runner/search_tools/jev_search.py`: the search tool. Its defaults are at the top of the file.
- `src/runner/search_tools/bm25.py`: makes the shortlist. It covers the same fields as Anthropic's search: tool names, descriptions, parameter names and parameter descriptions.
- `src/configs/jev_large.json`: the same as `bm25_large.json`, apart from the search method.

It needs `TYPESAFE_API_KEY` in the environment. A missing key stops the run at the start.

If Jev is down or over its rate limit after 5 retries, the test is marked as an error, not a miss.

# Comparison

`jev_large` is compared with `bm25_large`, Anthropic's BM25 on the same tests, tools and model. This measures the whole approach. It doesn't separate Jev's effect from that of our own BM25 or the `tasks` parameter.

# Target

These numbers come from the old 80-test set. Rerun `bm25_large` on the new [golden set](../Research/GOLDEN_SET.md) before comparing:

| Metric | BM25 today | Goal |
|---|---|---|
| Found | 79% | 90% or more |
| Found on the first search | 71% | 85% or more |
| Average irrelevant tools | 5.6 | Under 2 |

These goals are guesses until the first run.

# Cost

A full run made 121 searches. At ~15k tokens each, Jev adds about **$0.08 per run**. A custom search also needs an extra Claude request each round.

# Steps

1. Run `smoke.json` first, to check the key, speed and token use.
2. Run `jev_large` and compare it with `bm25_large`.
3. Hill climb. Tune on `golden.json`, and only run `holdout.json` at the end. See [Golden Set](../Research/GOLDEN_SET.md).

Things to try while hill climbing, cheapest first:

1. The threshold.
2. The wording of the question. Jev reads it literally, so this could matter a lot.
3. A final Choice question over the top few, to separate lookalikes.
4. Adding parameter names to each tool's description.
5. A bigger shortlist, or judging every tool.

# Open questions

- **Rate limits:** TypeSafe sets these per account. Four parallel tests with several tasks each could reach them.
- **Will the shortlist hold up?** It was measured on searches Claude wrote for BM25, on the old 80-test set. Claude may write `tasks` differently, so check this again after the first run.
- **Speed:** TypeSafe reports 0.4 seconds for the slowest of 17 parallel requests with about 300 questions each. We haven't measured ours.

# Later: choosing tools before Claude starts

Jev could read the conversation and load tools before Claude's first response, skipping the search. TypeSafe's [skill suggestion example](https://docs.typesafe.ai/cookbooks/skill_suggestion) does something similar. It needs a different primitive, because `search()` only sees what Claude passes. It also needs another way to shortlist, because BM25 works poorly on raw messages.

# Sources

- [Python SDK](https://docs.typesafe.ai/sdk/python)
- [Models, pricing and limits](https://docs.typesafe.ai/models)
- [Noul](https://docs.typesafe.ai/primitives/noul) and [Choice](https://docs.typesafe.ai/primitives/choice)
- [Known weaknesses](https://docs.typesafe.ai/model-jaggedness)
- [Choosing from 5,000 options](https://docs.typesafe.ai/cookbooks/infinite_cardinality_choice)
- [Re-ranking BM25 results](https://docs.typesafe.ai/cookbooks/rerank_typesafe)

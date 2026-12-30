# How tool search works today

Researched 2026-12-29 from Anthropic's docs, the Arcade test script and published papers. Nothing here was tested against the live API, because no API key was available. Claims are marked where they matter:

- **[Doc]**: stated in Anthropic's documentation
- **[Inferred]**: follows from the docs, but not stated outright
- **[Unknown]**: not published

## 1. Short answers

**Is tool search called on every message?** No. It is a tool, and Claude decides whether to call it, as with any other tool. If a loaded tool is enough, or no tool is needed, no search happens. Tools found earlier in the conversation stay usable without searching again. [Doc]

**Can the agent search several times in one message?** Yes. Server tools run in a loop inside a single API request, with a default limit of 10 iterations. Claude can search, read the results, and search again before it answers. The docs describe this loop for server tools in general rather than showing repeated tool searches. [Inferred]

**What does the search see?** Only the query Claude writes. It does not see the user's message or the conversation. If Claude writes a poor query, or never searches, the right tool is not found. [Inferred from the input schema]

**Is accuracy about 50%?** That is a fair reading of early third-party tests, but they are weak evidence. Arcade measured 56% (regex) and 64% (BM25) on 25 prompts, using a late-2025 model and counting only the first search. See section 6.

## 2. The parts

There are two separate implementations, and they behave differently.

| | Claude API (server-side) | Claude Code / Agent SDK (client-side) |
|---|---|---|
| Tool name | `tool_search_tool_regex` or `tool_search_tool_bm25` | `ToolSearch` |
| Who runs the search | Anthropic's servers | The Claude Code process |
| What Claude sees before searching | The search tool and non-deferred tools. **No names of deferred tools** | **Names of all deferred tools**, plus MCP server instructions |
| On by default | No, you add it to `tools` | Yes, for MCP tools |
| Results per search | 5 by default; Claude can set `limit` from 1 to 10,000 | Up to 5 by default |
| Extra API request per search | No | Yes |
| Discovered tools last until | They leave the message history | The messages containing them are compacted |

This matters for our evaluation. In the API, Claude searches blind, so it has to guess the vocabulary. In Claude Code it can see a tool's name and ask for it directly. A result from one does not carry over to the other.

### API setup

1. Put a search tool in `tools`.
2. Send every tool definition in `tools` on **every request**, with `defer_loading: true` on those that should stay hidden.
3. Leave at least one tool non-deferred. The search tool counts, and it must never be deferred itself.

`defer_loading` changes what enters Claude's context, not what you send. All 4,000 definitions still travel in each request. [Doc]

## 3. When a search is triggered

```text
User message
   |
   v
Claude reads: system prompt + loaded tools + search tool + history
   |
   +-- can answer, or already has the tool --> no search
   |
   +-- needs something it doesn't have
          |
          v
   Claude writes a pattern or query           <-- failure point 1: no search, or a bad query
          |
          v
   Regex or BM25 runs over all deferred tools <-- failure point 2: right tool not returned
          |
          v
   Up to 5 tool_reference blocks, expanded into full definitions
          |
          +-- not useful --> search again (same request)
          |
          v
   Claude picks a tool and fills arguments    <-- failure point 3: wrong tool or arguments
          |
          v
   stop_reason: "tool_use" --> your code runs the tool
```

### What happens across turns

| Situation | Behaviour | Source |
|---|---|---|
| New user message, tool already found | No new search needed. The API re-expands references across the history | Doc |
| New user message, new capability needed | Claude can search again | Doc |
| Search finds nothing | Empty `tool_references` list, not an error. Claude can retry or give up | Doc; retry inferred |
| More than 10 loop iterations in one request | `stop_reason: "pause_turn"`. Send the content back to continue | Doc |
| Claude calls a search and one of your tools in parallel | The search does **not** run yet. It runs when you return your `tool_result` | Doc (server tools generally) |
| Conversation compacted (Claude Code / Agent SDK) | Claude has to search again | Doc |

### What affects whether Claude searches

- **The system prompt.** Anthropic recommends a line such as "You can search for tools to interact with Slack, GitHub, and Jira." Without it, API Claude has no list of what is searchable.
- **MCP server instructions**, in Claude Code.
- **Which tools are already loaded.** Anthropic suggests keeping the 3–5 most used tools non-deferred.

There is no setting that means "search on every message".

### Claude Code settings

`ENABLE_TOOL_SEARCH` controls whether tools are *deferred*, not whether a search happens on a given message.

| Value | Effect |
|---|---|
| unset or `true` | MCP tools are deferred (older models and some platforms fall back to loading everything) |
| `auto` | Deferred once deferrable definitions reach 10% of the context window |
| `auto:N` | Same, at N% |
| `false` | Everything loads up front |

`alwaysLoad: true` on a server exempts it from deferral.

## 4. The regex method

**Type:** `tool_search_tool_regex_20251119`

Claude writes a Python `re.search()` pattern, and the API returns tools that match.

- **Input:** `pattern` (max 200 characters), optional `limit`
- **Matching:** case-insensitive
- **Fields searched:** tool name, description, argument names, argument descriptions
- **Bad pattern:** HTTP 200 with an `invalid_tool_input` error inside the result block

```json
{ "type": "server_tool_use", "name": "tool_search_tool_regex",
  "input": { "pattern": "slack.*message|message.*slack", "limit": 10 } }
```

**Strengths.** It is precise when tools share a prefix (`github_`, `slack_`), and Claude can cover synonyms with `|`.

**Weaknesses**

- **No meaning.** `notify` does not match "Send a message".
- **Literal gaps.** `send email` does not match "Send **an** email" or `Gmail_SendEmail`. It has to be `send.*email`.
- **Word order.** `send.*gmail` misses `Gmail_SendEmail` unless the description also fits.
- **No natural relevance score.** A pattern either matches or it doesn't. When 200 tools match `email` and 5 are returned, the order decides the outcome.

**[Unknown]** How matches are ordered before the cut to `limit`, and whether fields are matched separately or joined. The first of these could matter a lot at 4,000 tools.

## 5. The BM25 method

**Type:** `tool_search_tool_bm25_20251119`

Claude writes a natural language query, and the API ranks tools by word overlap.

- **Input:** `query` (max 500 characters), optional `limit`
- **Fields searched:** same as regex

BM25 is a keyword ranking formula from the 1990s, and is still a standard search baseline. "Natural language" describes the input only. It does not understand meaning.

```text
score(tool, query) = sum over query words w of:

    IDF(w)  *        f * (k1 + 1)
              ---------------------------------
              f + k1 * (1 - b + b * len/avg_len)

f        = times w appears in the tool's text
IDF(w)   = higher when few tools contain w
len      = length of this tool's text; avg_len = average over all tools
k1, b    = tuning constants (commonly 1.2-2.0 and 0.75)
```

In words:

1. **Rare words count more.** "Jira" should outweigh "create".
2. **Repeats help less each time.**
3. **Long definitions are penalised**, so a tool with many documented arguments can rank below a short one.

**Strengths.** It gives a real ranking, tolerates any word order, and does not need every word to match.

**Weaknesses**

- **No synonyms.** A query sharing no words with a tool scores zero.
- **Near-duplicates crowd the top 5.** Thousands of tools contain many "send", "create" and "email" entries.
- **Splitting of names matters.** `Gmail_SendEmail` helps only if it is broken into `gmail`, `send`, `email`.

**[Unknown]** Anthropic's `k1`, `b`, word splitting, stemming, stop words, and field weighting. Any BM25 we build locally is an approximation, not a copy.

### Small local illustration

I ran a textbook BM25 (`k1=1.5`, `b=0.75`) and Python regex over 10 made-up tool entries modelled on Arcade's catalog. This shows the mechanics only. It is not a benchmark or Anthropic's implementation.

| Search | Result |
|---|---|
| BM25 `gmail send email`, names not split | `Gmail_SendEmail` first, 2.71 vs 1.83 for the runner-up |
| BM25 `gmail send email`, names split | `Gmail_SendEmail` first, 3.67 vs 2.69 |
| BM25 `post message slack` | `SlackApi_PostChatMessage` beats `Slack_SendMessage`, because of the word "post" |
| BM25 `notify my coworker` | Nothing |
| Regex `send email` | Nothing |
| Regex `send.*email` | 4 tools, including the right one |
| Regex `email` | 6 of 10 tools |

## 6. How accurate is it?

| Source | Tools | Queries | Result | Caution |
|---|---|---|---|---|
| Anthropic, Nov 2025 | "Large libraries" | Not published | Opus 4: 49% to 74%. Opus 4.5: 79.5% to 88.1% with tool search on | Compares search with *loading everything*. Data not public |
| Arcade, Dec 2025 | 4,027 | 25 | Retrieval: regex 56%, BM25 64% | Vendor test, see below |
| Stacklok | 2,792 | Synthetic, one per tool | Retrieval up to 48%, selection 30–34% | Sells a competitor. Sonnet 4.5 |
| StackOne, Feb 2026 | 270 | 2,700 | BM25: 14% top-1, 87% top-5 | Tests its own BM25, **not** Anthropic's tool |

The two direct tests both found substantial retrieval misses. Both used Sonnet 4.5-era models, and I found no independent test on current ones. We need our own baseline.

### Problems in the Arcade test

From reading the [script](https://gist.github.com/evantahler/5c4cda9d412192de35f9702892fdd657):

1. **Only the first search counts.** The code stops at the first result block, so a successful retry is scored as a failure.
2. **At least one label is wrong.** The prompt "List recent tickets that I have in Zendesk" expects `Zendesk_CreateTicket`, which Arcade reports as a miss.
3. **One label looks outdated.** YouTube expects `Youtube_SearchVideos`, and the search returned `Youtube_SearchForVideos`.
4. **Equivalent tools count as wrong.** The catalog has both `Slack` and `SlackApi`, `Github` and `GithubApi`, and so on, with one accepted answer each.
5. **The sample is small.** With 25 prompts, the 95% intervals are about 37–73% (regex) and 45–80% (BM25). The test cannot show that BM25 beats regex.
6. **No search and a failed search look the same.** Both give an empty list.

The catalog and idea are still useful, but we should fix the labels and scoring before using it as our baseline.

### What the research adds

- **[ToolSearcher](https://arxiv.org/pdf/2609.30906)** (16k tools). Even strong models score only about 0.55–0.57 F1 at choosing the right tool set, using an embedding retriever. The authors report that a small embedding model beat BM25 on their data. Going from 5 to 20 results per search helped slightly, and 40 hurt badly.
- **[Enrich-Retrieve-Rank](https://arxiv.org/abs/2608.22695)** (10 to 7,278 capabilities). Putting everything in the prompt fell from 0.85 to 0.12 top-1. Retrieve-then-rank fell from 0.81 to 0.39. The reranker stayed strong when retrieval found the right item, so **retrieval was the bottleneck**.
- **[Multi-tool completeness](https://arxiv.org/abs/2610.41905)**. Agents with every needed tool succeeded 21 of 21 times, against 2 of 39 when any was missing. Single-tool tests like Arcade's hide this.

## 7. Cost, caching and limits

- **Tokens:** Anthropic cites over 85% less context used by definitions. Discovered definitions are billed as input tokens, with no separate search fee.
- **Caching:** discovered tools are added inside the conversation, not at the start of the prompt, so the cached prefix survives. Editing the `tools` array breaks the cache.
- **Latency:** each search adds a model step. Stacklok saw 12–13.5 seconds on average per request, on late-2025 models.
- **Limits:** 10,000 deferred tools per request. Not available in Managed Agents.
- **When not to use it:** Anthropic suggests loading everything if you have fewer than 10 tools.

## 8. Where a System One model could fit

Two supported integration points avoid needing any change from Anthropic.

**A. Replace the search engine.** Define your own search tool and return `tool_reference` blocks in a normal `tool_result`. Claude still decides when to search and what to ask. This fixes failure point 2 only, and adds an API round trip because the search runs on your side.

**B. Choose tools before Claude runs.** On each user message, the System One model reads the conversation and picks tools. Your code then adds them with a `tool_addition` block in a `role: "system"` message. This is in beta, needs Opus 4.8 or a Claude 5 model other than Sonnet 5, and keeps the cache intact. It addresses failure points 1 and 2, and the model sees the real request instead of a short query.

**Recommendation: make B the main experiment and A the control.** B matches the idea in `STARTING.md` of deciding whether a tool belongs in context for a task. A isolates how much of the gain comes from better matching alone. In B, keep the built-in search tool available as a fallback for needs that appear mid-task.

Scoring all 4,000 tools on every message may be too slow or costly. A cheap first pass could cut the list to 50–200 for the System One model to judge, but its misses then become our ceiling, so its recall must be measured separately.

### What the evaluation should measure

1. **Did a search happen?**
2. **Retrieval, first search and any search**, reported separately
3. **Completeness**: were *all* needed tools found?
4. **Selection**: did Claude call the right one?
5. **Extra tools loaded**, latency and cost

Baselines: regex, BM25, embeddings, and everything loaded where it fits. Accept several correct tools per task.

## 9. Open questions to test with an API key

1. How often does a current model search again after a miss?
2. How are regex matches ordered when there are more than `limit`?
3. Does BM25 split `Gmail_SendEmail` and `sendEmail` into words?
4. How often does Claude raise `limit` above 5 by itself?
5. What do fixed Arcade labels score on current models?

## Sources

Anthropic
- [Tool search tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool)
- [Server tools](https://platform.claude.com/docs/en/agents-and-tools/tool-use/server-tools) and [stop reasons](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons) (loop, 10-iteration limit)
- [Tool use with prompt caching](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-use-with-prompt-caching)
- [Mid-conversation tool changes](https://platform.claude.com/docs/en/build-with-claude/mid-conversation-system-messages)
- [Agent SDK tool search](https://code.claude.com/docs/en/agent-sdk/tool-search) and [Claude Code MCP](https://code.claude.com/docs/en/mcp)
- [Advanced tool use](https://www.anthropic.com/engineering/advanced-tool-use) (engineering post)

Third party
- [Arcade: 4,000 tools test](https://www.arcade.dev/blog/anthropic-tool-search-4000-tools-test/) and [script](https://gist.github.com/evantahler/5c4cda9d412192de35f9702892fdd657)
- [Stacklok comparison](https://stacklok.com/blog/stackloks-mcp-optimizer-vs-anthropics-tool-search-tool-a-head-to-head-comparison/)
- [StackOne benchmark](https://www.stackone.com/blog/mcp-tool-search-bm25-tfidf-hybrid/)
- Papers: [2609.30906](https://arxiv.org/pdf/2609.30906), [2608.22695](https://arxiv.org/abs/2608.22695) (abstract only), [2610.41905](https://arxiv.org/abs/2610.41905) (abstract only)

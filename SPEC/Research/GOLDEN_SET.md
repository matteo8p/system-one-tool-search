# Golden Set

How the test set was built, and why. It has 200 tests, written for the full catalog of 7,598 tools.

| Type | `golden.json` | `holdout.json` | What it checks |
|---|---|---|---|
| App named | 49 | 21 | Finding one tool when the user says which app |
| No app named | 31 | 14 | Finding a tool from the goal alone |
| Several apps | 25 | 10 | Finding two or three tools for one request |
| Follow-up | 17 | 8 | Understanding a request that depends on earlier messages |
| No tool exists | 11 | 4 | Not loading tools that don't fit |
| No tool needed | 7 | 3 | Not searching at all |
| **Total** | **140** | **60** | |

- **Tune on `golden.json`.** This is what the configs use.
- **Save `holdout.json` for the end.** Don't read its failures or tune to them. To run it, change `test_cases` in a config.

# What the research says

| Advice | Source | What we did |
|---|---|---|
| Test when something should happen and when it shouldn't. | [Anthropic, evals for agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents) | 25 tests where no tool should load |
| Two experts should agree on whether a test passed. | Same | Requests include the names and IDs needed to act |
| Prove each test can be passed. | Same | Every expected tool was checked against the catalog. Three draft tests were replaced because no tool could do them |
| Don't reject valid alternatives. | [Anthropic, writing tools](https://www.anthropic.com/engineering/writing-tools-for-agents) | Equivalent tools are accepted |
| Use realistic requests, not tool names in disguise. | Same | "Make it stop" instead of "stop time entry" |
| Keep a held-out set to avoid overfitting. | Same | 60 tests set aside |
| When a score nears 100%, the test set can't show further progress. | [Anthropic, evals for agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents) | Replaced the old set, where Jev scored 97% |
| Prefer more tests over fewer perfect ones. | [Claude docs](https://platform.claude.com/docs/en/test-and-evaluate/develop-tests) | 200 tests, up from 80 |
| Compare systems test by test, and report the margin of error. | [Anthropic, statistics for evals](https://www.anthropic.com/research/statistical-approach-to-model-evals) | Every system runs the same tests |
| Include vague requests that don't name a tool. | [MCP-Bench](https://arxiv.org/abs/2508.20453) | 45 tests with no app named |

# How it was built

1. **Grouped the catalog into 99 products.** For example, `Slack` and `SlackApi` are one product.
2. **Drew random tools from every product**, then wrote requests a person might plausibly make. Some come from the draw. Others use a more common tool from the same product.
3. **Covered every product at least once.** The old set needed tools from only 43 of the 129 app files. This one accepts tools from 118.
4. **Collected likely answers for each request** by ranking tools in three ways: similar names, similar descriptions, and similarity to the request. For requests with no app named, we also searched the whole catalog by keyword.
5. **Judged each candidate.** 68 of the 211 needed tools have at least one accepted equivalent.
6. **Split the tests at random**, keeping the mix of types the same.

Tests were not chosen by which search method passes or fails them. None of the three systems was run on them while they were being written. Step 4 did use a simple BM25-style ranking to suggest possible answers, so a correct tool that shares few words with the request could still be missing from the labels.

# Reading the results

- **Margin of error:** at a 90% score, about ±5 points on `golden.json` and ±8 on `holdout.json`. Treat smaller gaps between two runs as noise, unless they repeat.
- **Old results don't carry over.** Scores from the 80-test set can't be compared with scores from this one.
- **Some labels may still be wrong.** If a search returns a tool that would clearly work but counts as irrelevant or missed, fix the label for every system, then rerun them all.

# Limits

- **Claude wrote the requests and the labels.** No second person has checked them. Reviewing about 30 by hand would be a good check.
- **These aren't real user requests.** We don't have usage data, so the mix of types is a judgment call.
- **Covering every product favors rare apps.** Real users would ask about Gmail and Slack much more often than Weaviate.

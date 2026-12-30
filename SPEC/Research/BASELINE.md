# Overview 

I want to start off by baselining the performance of tool search tool. To baseline the performance of a tool search tool. Baseline Anthropic's BM25 and the Regex system of search. 

# Eval Metrics

**The question:** did the system find the right tools, in as few iterations as possible?

We evaluate tool search only. Whether Claude then calls the tools correctly or completes the task is out of scope.

**Headline metric: tools found within N iterations.** The % of tasks where every required tool was loaded within 1, 2, 3 and up to 10 iterations. This captures both accuracy and speed: a better system finds more tools, earlier.

**What counts as an iteration:** one round of searching. Parallel searches sent together count as one iteration. If System One picks tools before Claude runs, that counts as the first iteration, so the comparison is fair.

## 1. Correct tools found (most important)

The correct tools are found to complete a certain workflow.

- **All required tools found:** % of tasks where every required tool was loaded by the end of the run.
- **Share of required tools found:** average % of each task's required tools that were loaded. This gives partial credit on multi-tool tasks.

If two tools do the same job, either one counts as correct.

## 2. Number of iterations

Sometimes Claude has to search again to find the correct tool. Finding the right tools the first time is better.

- **First-iteration success:** % of tasks where the first iteration loaded every required tool.
- **Iterations to find all tools:** average across tasks where all were found. Always show it beside the % found, because a system that only solves easy tasks would look fast.
- **Total searches:** average per task, counting each parallel search.

## 3. False positives

Ideally, irrelevant tools are not loaded into the context.

- **Irrelevant tools loaded:** average number per task.
- **Tokens used by irrelevant tools:** average per task.

Don't use precision as the main measure. Search returns up to 5 tools by default, so a one-tool task can score just 20% precision even when search works perfectly.

## 4. Cost

- **Cost per successful search:** total cost of all runs divided by the number of tasks where every required tool was found.

Include System One calls, search iterations, loaded tool definitions, and cache reads and writes.

## 5. Latency

- **Time to find all tools:** from the user's message until every required tool is loaded, including the time System One takes to run.

# When a Run Ends

Stop a run at the first of these:

1. Every required tool has been loaded.
2. Claude finishes its turn without finding them all.
3. The run reaches 10 iterations.

Some workflows only reveal the next tool they need after an earlier tool returns a result. Mock those results so Claude can keep going. They are not scored.

# Failure Causes

Give each task with a missing tool one cause, using the first that applies:

1. **No search:** Claude never searched for the tool.
2. **Bad query:** Claude searched, but the query didn't describe the tool it needed.
3. **Search miss:** the query was reasonable, but search didn't return the tool.

# Systems to Compare

| System | Purpose |
|---|---|
| Anthropic BM25 | Baseline |
| Anthropic Regex | Baseline |
| System One | Compared against the baselines later |

Use the same model, effort level and prompts for every system.

# Test Set

Start with about 200 tasks, covering:

- **Single-tool tasks**
- **Multi-tool workflows**
- **Vaguely worded tasks**, such as "let my coworker know"
- **Tasks that need no tool**, scored only on false positives

Each task needs a prompt and a list of its required tools, including accepted equivalents. Run each task several times against catalogs of roughly 100, 1,000 and 4,000 tools.

With 200 tasks, the margin of error on a success rate is about ±7 points. With Arcade's 25 prompts, it is about ±19.

# Open Decision

**Which tool catalog to use?** Either reuse Arcade's catalog with corrected labels, or build one from MCP servers we care about. Suggested: reuse Arcade's, since it is faster and allows a rough comparison with their published numbers.

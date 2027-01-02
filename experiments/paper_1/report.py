"""Writes RESULTS.md, RESULTS.tex and results.csv from the saved runs. Makes no API calls."""

import csv
import json
import math
import statistics
from collections import Counter

from catalogs import HERE, SIZES, load_tests

SYSTEMS = {"regex": "Anthropic Regex", "bm25": "Anthropic BM25", "embedding": "Embeddings",
           "rerank": "BM25 + MiniLM", "jev": "BM25 + Jev"}
GROUPS = {"No tools": (0, 0), "1": (1, 1), "2-3": (2, 3), "4-5": (4, 5), "6-8": (6, 8)}
ROUNDS = [1, 2, 3, 4, 5, 10]
CAUSES = {"no_search": "No search", "bad_query": "Bad query", "search_miss": "Search miss"}
JEV_STANDARD_PRICE = 0.042 / 1e6  # The code uses this price, not the 50% launch discount.


def load() -> dict:
    needed = {test.name: len(test.expected_tools) for test in load_tests()}
    tokens = json.loads((HERE / "tool_tokens.json").read_text())
    reused = set(json.loads((HERE / "reused_tests.json").read_text()))
    failures = json.loads((HERE / "failures.json").read_text())
    data = {}
    for system in SYSTEMS:
        for size in SIZES:
            run = json.loads((HERE / "runs" / f"{system}_{size}.json").read_text())
            rows = []
            for r in run["results"]:
                n = needed[r["name"]]
                # Regex sometimes returns its own search tool, which is already loaded.
                irrelevant = [t for t in r["irrelevant_tools"] if t != "tool_search_tool_regex"]
                rounds = r["searches"][: r["iterations"]]
                queries = [q for s in rounds for q in s["queries"]]
                usage = [x["usage"] for x in r["responses"]]
                rows.append({
                    "system": system, "tools_in_catalog": size, "request": r["name"],
                    "tools_needed": n,
                    "group": next(g for g, (a, b) in GROUPS.items() if a <= n <= b),
                    "reused_from_old_set": r["name"] in reused,
                    "all_found": r["found_at"] is not None if n else None,
                    "found_at_round": r["found_at"],
                    "needed_tools_found": n - len(r["missing_tools"]),
                    "search_rounds": r["iterations"],
                    "search_calls": len(queries),
                    # Our own searches take a list of tasks. Anthropic's take one query per call.
                    "queries": sum(len(q["tasks"]) if isinstance(q.get("tasks"), list) else 1 for q in queries),
                    "irrelevant_tools": len(irrelevant),
                    "irrelevant_tokens": sum(tokens[t] for t in irrelevant),
                    "failure_cause": failures.get(f"{system}_{size} | {r['name']}", {}).get("cause", ""),
                    "limits_set": " ".join(str(q["limit"]) for q in queries if "limit" in q),
                    "jev_thresholds_set": " ".join(str(q["threshold"]) for q in queries if "threshold" in q),
                    "jev_shortlists_set": " ".join(str(q["shortlist"]) for q in queries if "shortlist" in q),
                    "jev_questions_set": sum("question" in q for q in queries),
                    "missing_tools": "; ".join("/".join(g) for g in r["missing_tools"]),
                    "api_requests": len(usage),
                    "input_tokens": sum(u["input_tokens"] for u in usage),
                    "output_tokens": sum(u["output_tokens"] for u in usage),
                    "claude_cost": sum(claude_cost(u) for u in usage),
                    "jev_cost": sum(s.get("cost", 0) for s in r["searches"]),
                    "seconds": r["seconds"], "error": r["error"] or "",
                    "failed_attempts": len(r["failed_attempts"]),
                })
            data[system, size] = rows
    return data


def claude_cost(usage: dict) -> float:
    assert not usage.get("cache_read_input_tokens") and not usage.get("cache_creation_input_tokens")
    rate = 5 if usage["input_tokens"] > 100_000 else 1  # Long prompts cost five times more.
    return rate * (usage["input_tokens"] * 0.10 + usage["output_tokens"] * 0.50) / 1e6


def mean(rows, key) -> float:
    return statistics.fmean(row[key] for row in rows)


def wilson(k: int, n: int) -> tuple[float, float]:
    z, p = 1.96, k / n
    middle, half = p + z * z / 2 / n, z * math.sqrt(p * (1 - p) / n + z * z / 4 / n / n)
    return 100 * (middle - half) / (1 + z * z / n), 100 * (middle + half) / (1 + z * z / n)


def percent(rows, interval=False) -> str:
    k, n = sum(r["all_found"] for r in rows), len(rows)
    text = f"{100 * k / n:.1f}%"
    if interval:
        low, high = wilson(k, n)
        text += f" ({low:.0f}-{high:.0f})"
    return text


def percentile(values, q) -> float:
    values = sorted(values)
    return values[math.ceil(len(values) * q / 100) - 1]


class Report:
    """Collects sections once, then writes them as Markdown and LaTeX."""

    def __init__(self):
        self.parts = []

    def heading(self, text): self.parts.append(("h", text))
    def text(self, text): self.parts.append(("p", text))
    def bullets(self, items): self.parts.append(("ul", items))
    def table(self, title, head, rows): self.parts.append(("t", title, head, [[str(c) for c in r] for r in rows]))

    def markdown(self) -> str:
        out = ["# PAPER_1: raw results\n"]
        for kind, *rest in self.parts:
            if kind == "h":
                out.append(f"## {rest[0]}\n")
            elif kind == "p":
                out.append(rest[0] + "\n")
            elif kind == "ul":
                out.append("\n".join(f"- {item}" for item in rest[0]) + "\n")
            else:
                title, head, rows = rest
                clean = lambda row: "| " + " | ".join(c.replace("|", "\\|") for c in row) + " |"
                out.append("\n".join([f"**{title}**", "", clean(head), "|---" + "|---:" * (len(head) - 1) + "|",
                                      *map(clean, rows)]) + "\n")
        return "\n".join(out)

    def latex(self) -> str:
        def esc(text):
            for a, b in [("\\", "\\textbackslash "), ("&", "\\&"), ("%", "\\%"), ("$", "\\$"), ("#", "\\#"),
                         ("_", "\\_"), ("{", "\\{"), ("}", "\\}"), ("~", "\\textasciitilde "), ("^", "\\^{}")]:
                text = text.replace(a, b) if a != "\\" else text.replace(a, "\0")
            return text.replace("\0", "\\textbackslash ").replace("`", "").replace("**", "")
        out = [r"""\documentclass[10pt]{article}
\usepackage[letterpaper,margin=0.5in]{geometry}
\usepackage{booktabs,longtable,array}
\setlength{\parindent}{0pt}\setlength{\parskip}{6pt}\setlength{\tabcolsep}{4pt}
\title{PAPER\_1: raw results}\author{}\date{}
\begin{document}\maketitle"""]
        for kind, *rest in self.parts:
            if kind == "h":
                out.append(f"\\section*{{{esc(rest[0])}}}")
            elif kind == "p":
                out.append(esc(rest[0]) + "\n")
            elif kind == "ul":
                out.append("\\begin{itemize}\n" + "\n".join(f"\\item {esc(i)}" for i in rest[0]) + "\n\\end{itemize}")
            else:
                title, head, rows = rest
                wide = max(len(r[0]) for r in rows) > 45
                first = "p{0.42\\textwidth}" if wide else "l"
                line = lambda row: " & ".join(map(esc, row)) + r" \\"
                if len(rows) <= 20:  # Short tables stay on one page.
                    out.append("\n".join([
                        r"\begin{center}\small\begin{minipage}{\textwidth}\centering",
                        f"\\textbf{{{esc(title)}}}\\\\[4pt]",
                        f"\\begin{{tabular}}{{@{{}}{first}{'r' * (len(head) - 1)}@{{}}}}",
                        r"\toprule", line(head), r"\midrule", *map(line, rows),
                        r"\bottomrule\end{tabular}\end{minipage}\end{center}"]))
                    continue
                out.append("\n".join([
                    r"{\small", f"\\begin{{longtable}}{{@{{}}{first}{'r' * (len(head) - 1)}@{{}}}}",
                    f"\\multicolumn{{{len(head)}}}{{@{{}}l}}{{\\textbf{{{esc(title)}}}}}\\\\[3pt]",
                    r"\toprule", line(head), r"\midrule\endhead", *map(line, rows),
                    r"\bottomrule\end{longtable}}"]))
        return "\n".join([*out, r"\end{document}", ""])


def main() -> None:
    data = load()
    everything = [row for rows in data.values() for row in rows]
    with (HERE / "results.csv").open("w", newline="") as file:
        writer = csv.DictWriter(file, everything[0].keys())
        writer.writeheader()
        writer.writerows(everything)

    def pick(system, size, test=lambda r: True):
        return [r for r in data[system, size] if test(r)]

    need = lambda r: r["tools_needed"] > 0
    none = lambda r: r["tools_needed"] == 0
    sizes = [f"{s:,}" for s in SIZES]
    by_size = lambda cell: [[label, *(cell(s, n) for n in SIZES)] for s, label in SYSTEMS.items()]
    top = SIZES[-1]
    report = Report()

    errors = Counter(r["error"] for r in everything if r["error"])
    report.text("Generated by `report.py` from the saved runs. Numbers only, no interpretation.")
    report.heading("Setup")
    report.bullets([
        f"{len(everything):,} conversations: 5 systems, 5 catalog sizes, 100 requests, one pass.",
        "80 requests need at least one tool. 20 need none.",
        "Agent: Claude Haiku 5.5, medium effort, no system prompt, up to 10 search rounds and 40 API requests.",
        "Every catalog includes all 343 labeled tools, plus random others. Each contains the smaller ones.",
        "BM25 + Jev is the adjustable version: Claude can change the threshold, shortlist and question.",
        f"Conversations that ended in an error: {sum(errors.values())}"
        + (f" ({', '.join(f'{k}: {v}' for k, v in errors.items())}). They count as they stood when they stopped." if errors else "."),
        f"Conversations restarted after an API or search service failure: {sum(r['failed_attempts'] > 0 for r in everything)}.",
        "Regex returned its own search tool in 73 conversations. That isn't counted as irrelevant.",
        "Brackets are 95% Wilson intervals.",
    ])

    report.heading("1. Tools found as the catalog grows")
    report.table("% of requests where every tool is found (80 requests)", ["System", *sizes],
                 by_size(lambda s, n: percent(pick(s, n, need), True)))
    report.table("Requests where every tool is found, out of 80", ["System", *sizes],
                 by_size(lambda s, n: sum(r["all_found"] for r in pick(s, n, need))))
    report.table("Average share of each request's needed tools that were found", ["System", *sizes],
                 by_size(lambda s, n: f"{100 * statistics.fmean(r['needed_tools_found'] / r['tools_needed'] for r in pick(s, n, need)):.1f}%"))

    report.heading("2. Tools found by number of tools needed")
    groups = [g for g in GROUPS if g != "No tools"]
    for size in reversed(SIZES):
        report.table(f"% of requests where every tool is found, {size:,} tools in catalog (20 requests per group)",
                     ["System", *(f"{g} tool{'s' if g != '1' else ''}" for g in groups)],
                     [[label, *(percent(pick(s, size, lambda r: r["group"] == g), size == top) for g in groups)]
                      for s, label in SYSTEMS.items()])

    report.heading("3. Irrelevant tools loaded")
    report.text("Tokens are what those tools' definitions add to Claude's context, from Anthropic's token counter.")
    for name, test, count in [("all requests", lambda r: True, 100), ("requests that need tools", need, 80),
                              ("requests that need no tools", none, 20)]:
        report.table(f"Average irrelevant tools per request, {name} ({count})", ["System", *sizes],
                     by_size(lambda s, n: f"{mean(pick(s, n, test), 'irrelevant_tools'):.2f}"))
        report.table(f"Average irrelevant tokens per request, {name} ({count})", ["System", *sizes],
                     by_size(lambda s, n: f"{mean(pick(s, n, test), 'irrelevant_tokens'):,.0f}"))
    report.table("Median irrelevant tools per request, all requests (100)", ["System", *sizes],
                 by_size(lambda s, n: f"{statistics.median(r['irrelevant_tools'] for r in pick(s, n)):g}"))
    report.table("Requests that need no tools where nothing irrelevant was loaded, out of 20", ["System", *sizes],
                 by_size(lambda s, n: sum(r["irrelevant_tools"] == 0 for r in pick(s, n, none))))
    kinds = {"No tool exists": "No tool exists", "No tool needed": "No tool needed"}
    report.table(f"No-tool requests at {top:,} tools: average irrelevant tools, and how many triggered a search",
                 ["System", *(f"{k}: {x}" for k in kinds for x in ("tools", "searched"))],
                 [[label, *(cell for k in kinds for rows in [pick(s, top, lambda r: none(r) and k in r["request"])]
                            for cell in (f"{mean(rows, 'irrelevant_tools'):.2f}",
                                         f"{sum(r['search_rounds'] > 0 for r in rows)} of {len(rows)}"))]
                  for s, label in SYSTEMS.items()])

    report.heading("4. Search rounds")
    report.text("A round is one or more searches sent together. Counting stops once every tool is found.")
    for size in reversed(SIZES):
        report.table(f"% of requests where every tool is found within N rounds, {size:,} tools in catalog",
                     ["System", *(f"{n} round{'s' if n > 1 else ''}" for n in ROUNDS)],
                     [[label, *(f"{100 * statistics.fmean((r['found_at_round'] or 99) <= n for r in pick(s, size, need)):.1f}%"
                                for n in ROUNDS)] for s, label in SYSTEMS.items()])
    for key, name in [("search_rounds", "search rounds"), ("search_calls", "search calls"), ("queries", "queries")]:
        extra = " (each task in a list counts as one query)" if key == "queries" else ""
        report.table(f"Average {name} per request, requests that need tools{extra}", ["System", *sizes],
                     by_size(lambda s, n: f"{mean(pick(s, n, need), key):.2f}"))
    report.table("Average rounds to find every tool, successful requests only", ["System", *sizes],
                 by_size(lambda s, n: (lambda ok: f"{mean(ok, 'found_at_round'):.2f} (n={len(ok)})" if ok else "-")(
                     pick(s, n, lambda r: r["all_found"]))))

    report.text("Claude can change each search's settings. The default limit is 5 results per query. "
                "Jev has no limit. Its default threshold is 0.5 and its default shortlist is 100.")
    rows = []
    for s in ("regex", "bm25", "embedding", "rerank"):
        runs = [r for r in everything if r["system"] == s]
        limits = [int(x) for r in runs for x in r["limits_set"].split()]
        calls = sum(r["search_calls"] for r in runs)
        rows.append([SYSTEMS[s], f"{calls:,}", calls - len(limits), sum(x < 5 for x in limits), sum(x == 5 for x in limits),
                     sum(5 < x <= 20 for x in limits), sum(x > 20 for x in limits)])
    report.table("Limit Claude set on each search call, all sizes",
                 ["System", "Calls", "Not set", "Under 5", "5", "6-20", "Over 20"], rows)
    runs = [r for r in everything if r["system"] == "jev"]
    values = [float(x) for r in runs for x in r["jev_thresholds_set"].split()]
    shortlists = [int(x) for r in runs for x in r["jev_shortlists_set"].split()]
    report.table("Settings Claude changed on Jev search calls, all sizes",
                 ["Calls", "Threshold under 0.5", "Threshold 0.5", "Threshold over 0.5", "Shortlist under 100",
                  "Shortlist over 100", "Question set"],
                 [[f"{sum(r['search_calls'] for r in runs):,}", sum(v < 0.5 for v in values), sum(v == 0.5 for v in values),
                   sum(v > 0.5 for v in values), sum(v < 100 for v in shortlists), sum(v > 100 for v in shortlists),
                   sum(r["jev_questions_set"] for r in runs)]])

    report.heading("5. Why searches fail")
    report.text("Claude Sonnet 5.6 labeled each missing tool. A failed request gets the first cause that applies to any "
                "of its missing tools: no search, bad query, then search miss. Labels and reasons are in `failures.json`.")
    for size in (top, None):
        rows = []
        for s, label in SYSTEMS.items():
            failed = [r for n in ([size] if size else SIZES) for r in pick(s, n, lambda r: r["all_found"] is False)]
            causes = Counter(r["failure_cause"] for r in failed)
            rows.append([label, len(failed), *(causes[c] for c in CAUSES)])
        report.table(f"Failed requests by cause, {f'{size:,} tools in catalog (of 80)' if size else 'all catalog sizes (of 400)'}",
                     ["System", "Failed", *CAUSES.values()], rows)

    missed = Counter((tool, r["system"]) for r in everything if r["tools_in_catalog"] == top
                     for tool in r["missing_tools"].split("; ") if tool)
    totals = Counter()
    for (tool, _), count in missed.items():
        totals[tool] += count
    report.table(f"Needed tools missed most often at {top:,} tools (requests that missed them)",
                 ["Tool (or an equivalent)", "Regex", "BM25", "Embed.", "MiniLM", "Jev"],
                 [[tool.split("/")[0], *(missed[tool, s] for s in SYSTEMS)] for tool, _ in totals.most_common(15)])

    report.heading("6. Search time and cost")
    timing = json.loads((HERE / "timing.json").read_text())
    report.text(f"Measured apart from the runs, one search at a time, over {top:,} tools on an Apple M5 Max. Every system got "
                f"the same {timing['searches']} searches, with {timing['tasks_per_search']:.1f} tasks each on average. Jev's time "
                "includes the network, and it handles a search's tasks in parallel. The other two handle them one after another. Anthropic's searches run inside Claude's response, so they can't be timed separately. "
                "Jev's cost uses its standard price of $0.042 per million tokens, not the 50% discount that ends December 31, 2026.")
    rows = []
    for s in ("embedding", "rerank", "jev"):
        t = timing["systems"][s]
        seconds = [x["seconds"] for x in t["searches"]]
        cost = statistics.fmean(x["cost"] for x in t["searches"])
        rows.append([SYSTEMS[s], f"{1000 * statistics.median(seconds):.0f} ms", f"{1000 * percentile(seconds, 95):.0f} ms",
                     f"${cost:.5f}" if cost else "none", f"{t['setup_seconds']:.1f} s"])
    report.table("Time and API cost per search", ["System", "Median", "95th percentile", "API cost", "One-time setup"], rows)
    report.table(f"Whole conversation at {top:,} tools, all 100 requests. Seconds are affected by running many tests at once.",
                 ["System", "API requests", "Input tokens", "Output tokens", "Claude cost", "Jev cost", "Median seconds"],
                 [[label, f"{mean(rows, 'api_requests'):.2f}", f"{mean(rows, 'input_tokens'):,.0f}",
                   f"{mean(rows, 'output_tokens'):,.0f}", f"${mean(rows, 'claude_cost'):.5f}",
                   f"${mean(rows, 'jev_cost'):.5f}" if s == "jev" else "none",
                   f"{statistics.median(r['seconds'] for r in rows):.1f}"]
                  for s, label in SYSTEMS.items() for rows in [pick(s, top)]])

    report.heading("7. New and reused requests")
    report.text("Reused requests come from the old golden set, which was used while building the Jev search.")
    for flag, name in ((False, "New"), (True, "Reused")):
        count = len(pick("jev", top, lambda r: need(r) and r["reused_from_old_set"] == flag))
        report.table(f"{name} requests: % where every tool is found ({count} requests that need tools)", ["System", *sizes],
                     by_size(lambda s, n: percent(pick(s, n, lambda r: need(r) and r["reused_from_old_set"] == flag))))

    report.heading("8. Every request, 7,598 tools")
    report.text("For requests that need tools, the number is the round that found the last one, or the share found if some were missed. "
                "For requests that need none, it is the irrelevant tools loaded.")
    names = [r["request"] for r in data["jev", top]]
    index = {(s, r["request"]): r for s in SYSTEMS for r in data[s, top]}

    def cell(r) -> str:
        if not r["tools_needed"]:
            return f"{r['irrelevant_tools']} irr."
        return f"round {r['found_at_round']}" if r["all_found"] else f"miss {r['needed_tools_found']}/{r['tools_needed']}"

    report.table("Result for each request", ["Request", "Regex", "BM25", "Embed.", "MiniLM", "Jev"],
                 [[name, *(cell(index[s, name]) for s in SYSTEMS)] for name in names])

    report.heading("9. Run totals")
    report.table("API cost by system, all sizes", ["System", "Claude", "Jev"],
                 [[label, f"${sum(r['claude_cost'] for r in rows):.2f}", f"${sum(r['jev_cost'] for r in rows):.2f}"]
                  for s, label in SYSTEMS.items() for rows in [[r for r in everything if r["system"] == s]]]
                 + [["Total", f"${sum(r['claude_cost'] for r in everything):.2f}", f"${sum(r['jev_cost'] for r in everything):.2f}"]])
    (HERE / "RESULTS.md").write_text(report.markdown())
    (HERE / "RESULTS.tex").write_text(report.latex())


if __name__ == "__main__":
    main()

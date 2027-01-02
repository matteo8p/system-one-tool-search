"""Turns the transcripts into runs/results.csv, one row per conversation. Makes no API calls.

Usage: uv run -m analysis.results
"""

import csv
import json

from analysis import ROOT, RUNS, SIZES, load_tests

SYSTEMS = ["regex", "bm25", "embedding", "rerank", "jev"]
GROUPS = {"No tools": (0, 0), "1": (1, 1), "2-3": (2, 3), "4-5": (4, 5), "6-8": (6, 8)}


def load() -> list[dict]:
    needed = {test.name: len(test.expected_tools) for test in load_tests()}
    tokens = json.loads((RUNS / "tool_tokens.json").read_text())
    reused = set(json.loads((ROOT / "evals" / "reused_tests.json").read_text()))
    failures = json.loads((RUNS / "failures.json").read_text())
    rows = []
    for system in SYSTEMS:
        for size in SIZES:
            run = json.loads((RUNS / "transcripts" / f"{system}_{size}.json").read_text())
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
    return rows


def claude_cost(usage: dict) -> float:
    assert not usage.get("cache_read_input_tokens") and not usage.get("cache_creation_input_tokens")
    rate = 5 if usage["input_tokens"] > 100_000 else 1  # Long prompts cost five times more.
    return rate * (usage["input_tokens"] * 0.10 + usage["output_tokens"] * 0.50) / 1e6


def main() -> None:
    rows = load()
    with (RUNS / "results.csv").open("w", newline="") as file:
        writer = csv.DictWriter(file, rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(f"Saved {len(rows):,} rows to {RUNS / 'results.csv'}")


if __name__ == "__main__":
    main()

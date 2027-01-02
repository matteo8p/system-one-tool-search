"""Replays Jev's failed searches to see where each missing tool was lost. Costs a few cents.

For each missing tool, this takes the task that Jev thinks fits it best, then checks whether BM25
put the tool on the shortlist for that task. Jev's scores can vary slightly between calls.
"""

import json
from concurrent.futures import ThreadPoolExecutor

from analysis import RUNS, SIZES, build
from runner.search_tools.jev_search import QUESTION, SHORTLIST, THRESHOLD, JevSearch


def main() -> None:
    output = []
    for size in SIZES:
        jev = JevSearch(build(size).tools)
        for result in json.loads((RUNS / "transcripts" / f"jev_{size}.json").read_text())["results"]:
            for group in result["missing_tools"]:
                searches = [(task, query) for s in result["searches"] for query in s["queries"] for task in query["tasks"]]

                def check(search) -> list[dict]:
                    task, query = search
                    ranked = jev.bm25.search(task, len(jev.tools))
                    question = query.get("question", QUESTION)
                    answer = jev.client.system_one(
                        state={"task": task}, questions={name: jev._question(question, name) for name in group})
                    return [{"task": task, "tool": name, "score": answer.nouls[name].noul,
                             "bm25_rank": ranked.index(name) + 1 if name in ranked else None,
                             "shortlist": query.get("shortlist", SHORTLIST),
                             "threshold": query.get("threshold", THRESHOLD)} for name in group]

                row = {"tools_in_catalog": size, "request": result["name"], "missing": group}
                if searches:
                    with ThreadPoolExecutor(8) as pool:
                        best = max((x for rows in pool.map(check, searches) for x in rows), key=lambda x: x["score"])
                    listed = best["bm25_rank"] is not None and best["bm25_rank"] <= best["shortlist"]
                    row |= {"lost_at": "Jev" if listed else "BM25 shortlist", **best}
                else:
                    row |= {"lost_at": "Claude never searched"}
                output.append(row)
    (RUNS / "jev_misses.json").write_text(json.dumps(output, indent=1, ensure_ascii=False))
    for row in output:
        print(row["tools_in_catalog"], row["request"][-28:], "|", row["lost_at"], row.get("tool"), row.get("bm25_rank"), row.get("shortlist"), round(row.get("score", 0), 2))


if __name__ == "__main__":
    main()

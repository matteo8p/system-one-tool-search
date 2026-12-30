"""Usage: uv run --group toolret -m toolret.main"""

import gzip
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from .dataset import load_tasks, load_tools
from .metrics import confidence_interval, cutoff_curve, grade
from .rerankers import RERANKERS
from .shortlists import TEXT_LIMIT, Shortlists

ROOT = Path(__file__).parent


def main() -> None:
    tasks = load_tasks()
    tools = load_tools()
    # Every task runs twice: the request alone, and with ToolRet's instruction.
    settings = {
        "request": {task.id: task.request for task in tasks},
        "instruction": {task.id: f"{task.instruction} {task.request}" for task in tasks},
    }
    correct = [task.correct_tools for task in tasks]

    results = {}
    for setting, queries in settings.items():
        shortlists = saved(f"{setting}_shortlists", lambda: make_shortlists(tools, queries))
        scores = {
            name: saved(f"{setting}_{name}", lambda: rerank(reranker, tools, queries, shortlists))
            for name, reranker in RERANKERS.items()
        }
        rankings = make_rankings(shortlists, scores)
        results[setting] = {
            "systems": {
                system: summarize([grade(r, c) for r, c in zip(ranking, correct)])
                for system, ranking in rankings.items()
            },
            "cutoffs": {
                name: cutoff_curve(only_bm25(shortlists, scores[name]), correct)
                for name in RERANKERS
            },
        }
        print_table(setting, results[setting]["systems"])

    (ROOT / "results.json").write_text(json.dumps(results))
    print(f"\nSaved to {ROOT / 'results.json'}")


def saved(name: str, compute) -> dict:
    """Load a finished step from scores/, or run it and save it there."""
    path = ROOT / "scores" / f"{name}.json.gz"
    if not path.exists():
        print(f"Running {name}", flush=True)
        data = compute()
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(gzip.compress(json.dumps(data).encode(), mtime=0))
    return json.loads(gzip.decompress(path.read_bytes()))


def make_shortlists(tools: dict[str, str], queries: dict[str, str]) -> dict:
    search = Shortlists(tools)
    return {id: search.search(query) for id, query in queries.items()}


def rerank(reranker, tools: dict[str, str], queries: dict[str, str], shortlists: dict) -> dict:
    model = reranker()

    def score(id: str) -> dict[str, float]:
        # Score each tool once, even if it's on both shortlists.
        names = dict.fromkeys(shortlists[id]["BM25"] + shortlists[id]["Hybrid"])
        return model.score(queries[id], {name: tools[name][:TEXT_LIMIT] for name in names})

    with ThreadPoolExecutor(model.parallel_queries) as pool:
        return dict(zip(queries, pool.map(score, queries)))


def make_rankings(shortlists: dict, scores: dict) -> dict[str, list[list[str]]]:
    """For each system, its ranking for every task."""
    rankings = {
        system: [shortlist[system] for shortlist in shortlists.values()]
        for system in ("Embeddings", "BM25", "Hybrid")
    }
    for name in RERANKERS:
        for system in ("BM25", "Hybrid"):
            rankings[f"{system} + {name}"] = [
                sorted(shortlist[system], key=scores[name][id].get, reverse=True)
                for id, shortlist in shortlists.items()
            ]
    return rankings


def only_bm25(shortlists: dict, scores: dict) -> list[dict[str, float]]:
    return [
        {name: scores[id][name] for name in shortlist["BM25"]}
        for id, shortlist in shortlists.items()
    ]


def summarize(grades: list[dict]) -> dict:
    ndcg = [g["ndcg"] for g in grades]
    return {
        "ndcg": float(np.mean(ndcg)),
        "ndcg_interval": confidence_interval(ndcg),
        "recall": float(np.mean([g["recall"] for g in grades])),
        "complete": float(np.mean([g["complete"] for g in grades])),
        "ndcg_per_task": ndcg,
    }


def print_table(setting: str, systems: dict) -> None:
    print(f"\n{setting:<18}{'NDCG@10':>8}{'Recall@10':>11}{'Complete@10':>13}")
    for system, s in systems.items():
        print(f"{system:<18}{s['ndcg']:>8.1f}{s['recall']:>11.1f}{s['complete']:>13.1f}")


if __name__ == "__main__":
    main()

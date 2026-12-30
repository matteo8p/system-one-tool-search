"""Step 3: compare each ranking with ToolRet's correct tools."""

import math

import numpy as np

TOP = 10


def grade(ranking: list[str], correct: set[str]) -> dict[str, float]:
    """Grade the first 10 tools of a ranking, from 0 to 100."""
    hits = [name in correct for name in ranking[:TOP]]
    # A correct tool counts for less the further down it is.
    gain = sum(hit / math.log2(i + 2) for i, hit in enumerate(hits))
    best_gain = sum(1 / math.log2(i + 2) for i in range(min(TOP, len(correct))))
    return {
        "ndcg": 100 * gain / best_gain,
        "recall": 100 * sum(hits) / len(correct),
        "complete": 100 * (sum(hits) == len(correct)),
    }


def confidence_interval(values: list[float]) -> tuple[float, float]:
    """The 95% bootstrap range of the average."""
    values = np.array(values)
    samples = np.random.default_rng(0).integers(0, len(values), (5000, len(values)))
    low, high = np.percentile(values[samples].mean(axis=1), [2.5, 97.5])
    return float(low), float(high)


def cutoff_curve(scores: list[dict[str, float]], correct: list[set[str]]) -> list[dict]:
    """Load every tool above one cutoff, for many cutoffs. Averages over all queries."""
    every_score = [score for query in scores for score in query.values()]
    steps = np.concatenate([np.linspace(0, 0.9, 30), np.linspace(0.9, 0.9999, 80)])
    curve = []
    for cutoff in np.unique(np.quantile(every_score, steps)):
        loaded = [{name for name, score in q.items() if score >= cutoff} for q in scores]
        found = [100 * len(l & c) / len(c) for l, c in zip(loaded, correct)]
        irrelevant = [len(l - c) for l, c in zip(loaded, correct)]
        curve.append({
            "cutoff": float(cutoff),
            "found": float(np.mean(found)),
            "irrelevant": float(np.mean(irrelevant)),
        })
    return curve

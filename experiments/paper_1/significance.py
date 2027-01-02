"""Compares Jev with each system on the same requests. Makes no API calls. Writes significance.json.

Tools found: exact McNemar test. Irrelevant tools: paired sign-flip test. Intervals are 95% bootstrap
intervals over requests. `p_holm` corrects for comparing Jev with four systems.

Usage: ../../src/.venv/bin/python significance.py
"""

import csv
import json
from math import comb
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
SIZES = ["500", "1000", "2000", "4000", "7598"]
OTHERS = ["regex", "bm25", "embedding", "rerank"]
rng = np.random.default_rng(1)
rows = {(r["system"], r["tools_in_catalog"], r["request"]): r for r in csv.DictReader((HERE / "results.csv").open())}
every = [name for system, size, name in rows if (system, size) == ("jev", "500")]
need = [n for n in every if rows["jev", "500", n]["tools_needed"] != "0"]
new = [n for n in need if rows["jev", "500", n]["reused_from_old_set"] == "False"]
large = [n for n in need if rows["jev", "500", n]["group"] == "6-8"]
none = [n for n in every if "No tool exists" in n]


def found(system, size, names):
    return np.array([100.0 * (rows[system, size, n]["all_found"] == "True") for n in names])


def first_round(system, size, names):
    return np.array([100.0 * (rows[system, size, n]["found_at_round"] == "1") for n in names])


def irrelevant(system, size, names):
    return np.array([float(rows[system, size, n]["irrelevant_tools"]) for n in names])


def mcnemar(gap) -> float:
    wins, losses = int((gap > 0).sum()), int((gap < 0).sum())
    n = wins + losses
    return min(1.0, 2 * sum(comb(n, i) for i in range(min(wins, losses) + 1)) / 2**n) if n else 1.0


def sign_flip(gap) -> float:
    flips = np.abs((rng.choice([-1, 1], (50000, len(gap))) * gap).mean(1))
    return float((1 + (flips >= abs(gap.mean()) - 1e-9).sum()) / 50001)


def interval(gap) -> list[float]:
    means = gap[rng.integers(0, len(gap), (20000, len(gap)))].mean(1)
    return [round(float(v), 2) for v in np.percentile(means, [2.5, 97.5])]


def compare(measure, size, names, test) -> dict:
    gaps = {s: measure("jev", size, names) - measure(s, size, names) for s in OTHERS}
    p = {s: test(gap) for s, gap in gaps.items()}
    holm, worst = {}, 0.0
    for i, s in enumerate(sorted(p, key=p.get)):
        worst = max(worst, min(1.0, p[s] * (len(p) - i)))
        holm[s] = worst
    return {s: {"difference": round(float(gaps[s].mean()), 2), "interval": interval(gaps[s]), "wins": int((gaps[s] > 0).sum()),
                "losses": int((gaps[s] < 0).sum()), "p": p[s], "p_holm": holm[s]} for s in OTHERS}


drop = {s: found(s, "7598", need) - found(s, "500", need) for s in ["jev", *OTHERS]}
output = {
    "found": {size: compare(found, size, need, mcnemar) for size in SIZES},
    "found_first_round_7598": compare(first_round, "7598", need, mcnemar),
    "found_new_requests_7598": compare(found, "7598", new, mcnemar),
    "found_6_to_8_tools_7598": compare(found, "7598", large, mcnemar),
    "irrelevant": {size: compare(irrelevant, size, every, sign_flip) for size in SIZES},
    "irrelevant_no_tool_exists_7598": compare(irrelevant, "7598", none, sign_flip),
    "change_from_500_to_7598": {s: {"change": round(float(d.mean()), 2), "interval": interval(d), "p": mcnemar(d),
                                    "p_vs_jev": sign_flip(drop["jev"] - d) if s != "jev" else None} for s, d in drop.items()},
}
(HERE / "significance.json").write_text(json.dumps(output, indent=1))
for part in ("found_first_round_7598", "found_new_requests_7598", "irrelevant_no_tool_exists_7598", "change_from_500_to_7598"):
    print(part, json.dumps(output[part]))
print("found 7598", json.dumps(output["found"]["7598"]))
print("irrelevant 7598", json.dumps(output["irrelevant"]["7598"]))
print("bm25 found", [output["found"][z]["bm25"]["p_holm"] for z in SIZES], "emb", [output["found"][z]["embedding"]["p_holm"] for z in SIZES])
print("max irrelevant p", max(v["p_holm"] for z in SIZES for v in output["irrelevant"][z].values()))

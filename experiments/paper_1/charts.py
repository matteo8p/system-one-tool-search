"""Draws every chart from results.csv and timing.json. Makes no API calls.

Usage: uv run --no-project --with matplotlib,numpy python charts.py
"""

import csv
import json
import math
import statistics
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.backends.backend_pdf import PdfPages

HERE = Path(__file__).parent
OUT = HERE / "charts"
INK, MUTED, GRID, GRAY = "#191919", "#666666", "#e4e4e4", "#8a8a8a"
# Name, color and marker. Each system looks the same in every chart.
SYSTEMS = {
    "jev": ("BM25 + Jev", "#257de0", "o"),
    "rerank": ("BM25 + MiniLM", "#f47230", "s"),
    "embedding": ("Embeddings", "#00b894", "^"),
    "bm25": ("Anthropic BM25", "#f2a600", "D"),
    "regex": ("Anthropic Regex", "#ee7fac", "v"),
}
SIZES = [500, 1000, 2000, 4000, 7598]
TOP = SIZES[-1]
FOUND = "Requests with every tool found (%)"

mpl.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Helvetica Neue", "Arial"], "font.size": 9,
    "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#bbbbbb",
    "axes.labelcolor": MUTED, "text.color": INK, "xtick.color": MUTED, "ytick.color": MUTED,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
    "axes.titlesize": 10, "axes.titleweight": "bold", "axes.titlelocation": "left", "axes.titlepad": 10,
    "legend.frameon": False, "pdf.fonttype": 42, "xtick.major.size": 0, "ytick.major.size": 0,
})

with (HERE / "results.csv").open() as file:
    ROWS = list(csv.DictReader(file))
rng = np.random.default_rng(1)
pages = []


def pick(system, size=TOP, test=lambda r: True):
    return [r for r in ROWS if r["system"] == system and int(r["tools_in_catalog"]) == size and test(r)]


def needs(row) -> bool:
    return row["tools_needed"] != "0"


def found(rows) -> np.ndarray:
    return np.array([100.0 * (r["all_found"] == "True") for r in rows])


def numbers(rows, key) -> np.ndarray:
    return np.array([float(r[key]) for r in rows])


def interval(values) -> tuple[float, float]:
    """95% bootstrap interval for the mean, over requests."""
    means = values[rng.integers(0, len(values), (20000, len(values)))].mean(1)
    return tuple(np.percentile(means, [2.5, 97.5]))


def wilson(values) -> tuple[float, float]:
    n, p, z = len(values), values.mean() / 100, 1.96
    middle, half = p + z * z / 2 / n, z * math.sqrt(p * (1 - p) / n + z * z / 4 / n / n)
    return 100 * (middle - half) / (1 + z * z / n), 100 * (middle + half) / (1 + z * z / n)


def save(figure, name) -> None:
    OUT.mkdir(exist_ok=True)
    figure.savefig(OUT / f"{name}.pdf", bbox_inches="tight", pad_inches=0.05)
    figure.savefig(OUT / f"{name}.png", bbox_inches="tight", pad_inches=0.05, dpi=220)
    pages.append(figure)


def label_ends(axis, x, ends, gap=5.5) -> None:
    """Name each line at its right end, moving labels apart where they would overlap."""
    placed = []
    for system, y in sorted(ends.items(), key=lambda item: item[1]):
        spot = max(y, placed[-1] + gap) if placed else y
        placed.append(spot)
        axis.annotate(f"{SYSTEMS[system][0]}  {y:.0f}%", (x, spot), (10, 0), textcoords="offset points",
                      va="center", fontsize=8.5, annotation_clip=False)


def lines(axis, xs, series) -> None:
    for system in reversed(SYSTEMS):
        _, color, marker = SYSTEMS[system]
        axis.plot(xs, series[system], color=color, marker=marker, lw=2, ms=6.5, mec="white", mew=1, clip_on=False, zorder=3)
    axis.set(ylim=(0, 105), ylabel=FOUND)
    axis.set_yticks(range(0, 101, 20))
    axis.grid(axis="x", visible=False)
    label_ends(axis, xs[-1], {s: series[s][-1] for s in SYSTEMS})


def catalog_growth():
    figure, axis = plt.subplots(figsize=(5, 3.4))
    lines(axis, SIZES, {s: [found(pick(s, n, needs)).mean() for n in SIZES] for s in SYSTEMS})
    axis.set_xscale("log")
    axis.set_xticks(SIZES, [f"{n:,}" for n in SIZES])
    axis.minorticks_off()
    axis.set(xlabel="Tools in catalog (log scale)", title="Tools found as the catalog grows")
    save(figure, "1_catalog_growth")


def found_vs_irrelevant():
    figure, axis = plt.subplots(figsize=(5, 3.4))
    spots = {"jev": (8, 9, "left"), "rerank": (9, 7, "left"), "embedding": (-9, -13, "right"),
             "bm25": (9, 8, "left"), "regex": (0, 24, "center")}
    for system, (name, _, _) in SYSTEMS.items():
        color = SYSTEMS["jev"][1] if system == "jev" else GRAY
        y_values, x_values = found(pick(system, test=needs)), numbers(pick(system), "irrelevant_tools")
        x, y, (x0, x1), (y0, y1) = x_values.mean(), y_values.mean(), interval(x_values), wilson(y_values)
        axis.errorbar(x, y, xerr=[[x - x0], [x1 - x]], yerr=[[y - y0], [y1 - y]], fmt="o", ms=8,
                      color=color, mec="white", mew=1.2, elinewidth=1.1, zorder=3)
        dx, dy, side = spots[system]
        axis.annotate(name, (x, y), (dx, dy), textcoords="offset points", ha=side, fontsize=8.5)
    axis.set_xscale("log")
    axis.set_xticks([2, 5, 10, 20, 50, 100], ["2", "5", "10", "20", "50", "100"])
    axis.minorticks_off()
    axis.set(xlim=(2, 110), ylim=(0, 105), ylabel=FOUND, xlabel="Irrelevant tools loaded per request (log scale)",
             title="Tools found vs. irrelevant tools loaded, 7,598 tools")
    save(figure, "2_found_vs_irrelevant")


def tools_needed():
    groups = ["1", "2-3", "4-5", "6-8"]
    figure, axis = plt.subplots(figsize=(5, 3.4))
    lines(axis, range(4), {s: [found(pick(s, test=lambda r: r["group"] == g)).mean() for g in groups] for s in SYSTEMS})
    axis.set_xticks(range(4), groups)
    axis.annotate("MiniLM ties Jev here", (0.5, 97.5), (6, 8), textcoords="offset points", fontsize=8, color=MUTED, ha="center")
    axis.set(xlabel="Tools needed (20 requests per group)", title="Tools found by number of tools needed, 7,598 tools")
    save(figure, "3_tools_needed")


def bars(axis, values, text, title) -> None:
    names = list(SYSTEMS)[::-1]
    axis.barh(range(len(names)), [values[s] for s in names], height=0.55, color=[SYSTEMS[s][1] for s in names])
    for i, system in enumerate(names):
        axis.annotate(text(values[system]), (values[system], i), (4, 0), textcoords="offset points", va="center", fontsize=8.5)
    axis.set_yticks(range(len(names)), [SYSTEMS[s][0] for s in names])
    axis.tick_params(axis="y", labelcolor=INK)
    axis.set_title(title, fontsize=9)
    axis.set_xticks([])
    axis.set_xlim(0, max(values.values()) * 1.25)
    axis.spines["bottom"].set_visible(False)
    axis.grid(False)


def irrelevant():
    figure, axes = plt.subplots(1, 3, figsize=(8.6, 2.5), sharey=True)
    bars(axes[0], {s: numbers(pick(s), "irrelevant_tools").mean() for s in SYSTEMS}, "{:.1f}".format,
         "Irrelevant tools,\nall 100 requests")
    bars(axes[1], {s: numbers(pick(s), "irrelevant_tokens").mean() for s in SYSTEMS}, "{:,.0f}".format,
         "Tokens used by irrelevant tools,\nall 100 requests")
    bars(axes[2], {s: numbers(pick(s, test=lambda r: "No tool exists" in r["request"]), "irrelevant_tools").mean()
                   for s in SYSTEMS}, "{:.1f}".format, "Irrelevant tools when no\ntool exists (10 requests)")
    figure.suptitle("Average per request, 7,598 tools", x=0.01, ha="left", fontsize=10, fontweight="bold", y=1.04)
    figure.tight_layout(w_pad=1.5)
    save(figure, "4_irrelevant_tools")


def rounds():
    xs = list(range(1, 11))
    figure, axis = plt.subplots(figsize=(5, 3.4))
    series = {}
    for system in SYSTEMS:
        at = [int(r["found_at_round"] or 99) for r in pick(system, test=needs)]
        series[system] = [100 * statistics.fmean(a <= n for a in at) for n in xs]
    lines(axis, xs, series)
    axis.set_xticks(xs)
    axis.set(xlabel="Search rounds allowed", title="Tools found after each search round, 7,598 tools")
    save(figure, "5_search_rounds")


def jev_difference():
    others = ["regex", "bm25", "embedding", "rerank"]
    figure, axes = plt.subplots(1, 2, figsize=(7.4, 2.4), sharey=True)
    for axis, measure, title in (
        (axes[0], lambda s: found(pick(s, test=needs)), "Requests with every tool found\n(percentage points)"),
        (axes[1], lambda s: numbers(pick(s), "irrelevant_tools"), "Irrelevant tools per request"),
    ):
        for i, other in enumerate(others):
            gap = measure("jev") - measure(other)  # Same requests in the same order.
            low, high = interval(gap)
            clear = low > 0 or high < 0
            axis.plot([low, high], [i, i], color=SYSTEMS["jev"][1] if clear else GRAY, lw=2, solid_capstyle="round")
            axis.plot(gap.mean(), i, "o", ms=8, color=SYSTEMS["jev"][1] if clear else GRAY, mec="white", mew=1.2)
            axis.annotate(f"{gap.mean():+.1f}",
                          (gap.mean(), i), (0, 7), textcoords="offset points", ha="center", fontsize=8.5)
        axis.axvline(0, color=INK, lw=0.8)
        axis.set_title(title, fontsize=9)
        axis.set_yticks(range(4), [f"vs. {SYSTEMS[s][0]}" for s in others])
        axis.tick_params(axis="y", labelcolor=INK)
        axis.set_ylim(-0.5, 3.6)
        axis.grid(axis="y", visible=False)
    figure.suptitle("BM25 + Jev compared with each system, 7,598 tools", x=0.01, ha="left", fontsize=10, fontweight="bold", y=1.04)
    figure.text(0.01, -0.04, "Lines are 95% intervals. Gray means the interval includes zero, so the difference could be chance.",
                fontsize=8, color=MUTED)
    figure.tight_layout(w_pad=2)
    save(figure, "6_jev_difference")


def failure_causes():
    figure, axis = plt.subplots(figsize=(5.6, 2.5))
    names = list(SYSTEMS)[::-1]
    left = np.zeros(len(names))
    for cause, label, color in (("search_miss", "Search miss", "#666666"), ("bad_query", "Bad query", "#c4c4c4")):
        counts = np.array([sum(r["failure_cause"] == cause for r in pick(s)) for s in names])
        axis.barh(range(len(names)), counts, left=left, height=0.55, color=color, edgecolor="white", lw=1.5, label=label)
        left += counts
    for i, total in enumerate(left):
        axis.annotate(f"{total:.0f}", (total, i), (4, 0), textcoords="offset points", va="center", fontsize=8.5)
    assert not any(r["failure_cause"] == "no_search" for s in names for r in pick(s))
    axis.set_yticks(range(len(names)), [SYSTEMS[s][0] for s in names])
    axis.tick_params(axis="y", labelcolor=INK)
    axis.set(xlabel="Failed requests, out of 80", title="Why searches fail, 7,598 tools", xlim=(0, 80))
    axis.grid(axis="y", visible=False)
    axis.legend(loc="upper right", fontsize=8.5)
    save(figure, "7_failure_causes")


def search_time():
    timing = json.loads((HERE / "timing.json").read_text())
    names = ["jev", "rerank", "embedding"][::-1]
    figure, axis = plt.subplots(figsize=(5.6, 1.9))
    for i, system in enumerate(names):
        ms = sorted(1000 * x["seconds"] for x in timing["systems"][system]["searches"])
        middle, slow = statistics.median(ms), ms[math.ceil(len(ms) * 0.95) - 1]
        color = SYSTEMS[system][1]
        axis.plot([middle, slow], [i, i], color=color, lw=2)
        axis.plot(middle, i, "o", ms=8, color=color, mec="white", mew=1.2)
        axis.plot(slow, i, "|", ms=11, mew=2, color=color)
        axis.annotate(f"{middle:.0f} ms median, {slow:,.0f} ms at the 95th percentile", (slow, i), (8, 0),
                      textcoords="offset points", va="center", fontsize=8.5)
    axis.set_yticks(range(3), [SYSTEMS[s][0] for s in names])
    axis.tick_params(axis="y", labelcolor=INK)
    axis.set(xlim=(0, 2800), ylim=(-0.5, 2.5), xlabel="Time per search (ms)", title="Search time over 7,598 tools")
    axis.set_xticks([0, 500, 1000, 1500])
    axis.grid(axis="y", visible=False)
    save(figure, "8_search_time")


for draw in (catalog_growth, found_vs_irrelevant, tools_needed, irrelevant, rounds, jev_difference, failure_causes, search_time):
    draw()
with PdfPages(OUT / "all_charts.pdf") as pdf:
    for page in pages:
        pdf.savefig(page, bbox_inches="tight", pad_inches=0.3)
print("Saved", len(pages), "charts to", OUT)

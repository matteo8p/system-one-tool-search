"""Draws one chart for each question in SPEC/Research/PAPER_1.md. Makes no API calls.

Usage: uv run --no-project --with matplotlib,numpy python paper_charts.py
"""

import csv
import json
import math
import statistics
from collections import Counter
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.colors import LinearSegmentedColormap

HERE = Path(__file__).parent
OUT = HERE / "paper_charts"
BLUE, GRAY, LIGHT, INK, MUTED = "#257de0", "#a3a3a3", "#e8e8e8", "#191919", "#666666"
SYSTEMS = {"jev": "BM25 + Jev", "rerank": "BM25 + MiniLM", "embedding": "Embeddings",
           "bm25": "Anthropic BM25", "regex": "Anthropic Regex"}
SIZES = [500, 1000, 2000, 4000, 7598]
TOP = SIZES[-1]

mpl.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Helvetica Neue", "Arial"], "font.size": 9,
    "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#bbbbbb", "text.color": INK,
    "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED, "xtick.major.size": 0,
    "ytick.major.size": 0, "axes.titlesize": 9.5, "axes.titlelocation": "left", "pdf.fonttype": 42,
})

with (HERE / "results.csv").open() as file:
    ROWS = list(csv.DictReader(file))
pages = []


def pick(system, size=TOP, test=lambda r: True):
    return [r for r in ROWS if r["system"] == system and int(r["tools_in_catalog"]) == size and test(r)]


def needs(row) -> bool:
    return row["tools_needed"] != "0"


def found(rows) -> float:
    return 100 * statistics.fmean(r["all_found"] == "True" for r in rows)


def finish(figure, name, question, answer, top) -> None:
    """Put the question and its answer above the chart, then save it. `top` is where the chart ends."""
    figure.subplots_adjust(top=top)
    height = figure.get_figheight()
    figure.text(0, 1, question, fontsize=12.5, fontweight="bold", va="top")
    figure.text(0, 1 - 0.27 / height, answer, fontsize=9.5, color=MUTED, va="top")
    OUT.mkdir(exist_ok=True)
    for kind in ("pdf", "png"):
        figure.savefig(OUT / f"{name}.{kind}", bbox_inches="tight", pad_inches=0.08, dpi=220)
    pages.append(figure)


def name_rows(axis, names) -> None:
    axis.set_yticks(range(len(names)), names)
    axis.tick_params(axis="y", labelcolor=INK)
    axis.set_ylim(len(names) - 0.5, -0.5)


def bars(axis, names, values, labels, colors, title=None) -> None:
    axis.barh(range(len(names)), values, height=0.6, color=colors)
    for i, (value, label) in enumerate(zip(values, labels)):
        axis.annotate(label, (value, i), (4, 0), textcoords="offset points", va="center")
    name_rows(axis, names)
    axis.set_xticks([])
    axis.spines["bottom"].set_visible(False)
    if title:
        axis.set_title(title, pad=8)


def jev_color(systems) -> list[str]:
    return [BLUE if s == "jev" else GRAY for s in systems]


def catalog_growth():
    figure, axes = plt.subplots(1, 5, figsize=(8.6, 2.75), sharey=True)
    for axis, (system, name) in zip(axes, SYSTEMS.items()):
        values = [found(pick(system, n, needs)) for n in SIZES]
        color = BLUE if system == "jev" else "#777777"
        axis.plot(range(5), values, color=color, lw=2.2, marker="o", ms=5, mec="white", mew=0.8, clip_on=False)
        for i in (0, 4):
            axis.annotate(f"{values[i]:.0f}%", (i, values[i]), (0, -14 if values[i] > 20 else 8), textcoords="offset points",
                          ha="center", fontweight="bold", color=INK)
        axis.set_title(name, fontweight="bold" if system == "jev" else "normal")
        axis.set_xticks([0, 4], ["500", "7,598"])
        axis.set(ylim=(0, 104), xlim=(-0.5, 4.5))
        axis.set_yticks([0, 50, 100], ["0%", "50%", "100%"])
        axis.grid(axis="y", color=LIGHT, lw=0.7)
    axes[2].set_xlabel("Tools in catalog (500, 1,000, 2,000, 4,000 and 7,598)")
    axes[0].set_ylabel("Requests with\nevery tool found")
    finish(figure, "1_catalog_growth", "Does it hold up as the catalog grows?",
           "Jev and MiniLM mostly do. Embeddings and Anthropic's searches miss more and more.", 0.72)


def tools_needed():
    groups = ["1", "2-3", "4-5", "6-8"]
    figure, axis = plt.subplots(figsize=(6, 3.1))
    values = [[found(pick(s, test=lambda r: r["group"] == g)) for g in groups] for s in SYSTEMS]
    shades = LinearSegmentedColormap.from_list("blue", ["#f3f8fe", "#9dc8f7", "#2370cd"])
    axis.imshow(values, cmap=shades, vmin=0, vmax=100, aspect="auto")
    for y, row in enumerate(values):
        for x, value in enumerate(row):
            axis.text(x, y, f"{value:.0f}%", ha="center", va="center", fontsize=11, color="white" if value > 75 else INK)
    for edge in range(1, 5):
        axis.axhline(edge - 0.5, color="white", lw=3)
        axis.axvline(edge - 0.5, color="white", lw=3)
    name_rows(axis, SYSTEMS.values())
    axis.set_xticks(range(4), ["1 tool", "2-3 tools", "4-5 tools", "6-8 tools"])
    axis.xaxis.tick_top()
    axis.tick_params(axis="x", labelcolor=INK)
    axis.spines[:].set_visible(False)
    axis.set_xlabel("% of requests with every tool found. 7,598 tools in catalog, 20 requests per box.")
    finish(figure, "2_tools_needed", "Does it hold up when a request needs more tools?",
           "Jev drops the least, from 100% to 85%. Anthropic BM25 drops from 95% to 10%.", 0.74)


def irrelevant():
    figure, axes = plt.subplots(1, 2, figsize=(8.6, 2.7), sharey=True, width_ratios=(1.25, 1))
    average = lambda rows, key: statistics.fmean(float(r[key]) for r in rows)
    colors = jev_color(SYSTEMS)
    tools = [average(pick(s), "irrelevant_tools") for s in SYSTEMS]
    tokens = [average(pick(s), "irrelevant_tokens") for s in SYSTEMS]
    bars(axes[0], SYSTEMS.values(), tools, [f"{a:.1f}  ({b:,.0f} tokens)" for a, b in zip(tools, tokens)], colors,
         "Average over all requests")
    axes[0].set_xlim(0, 115)
    none = [average(pick(s, test=lambda r: "No tool exists" in r["request"]), "irrelevant_tools") for s in SYSTEMS]
    bars(axes[1], SYSTEMS.values(), none, [f"{v:.1f}" for v in none], colors,
         "When no tool can do it, such as ordering a pizza\n(10 requests, ideal is 0)")
    axes[1].set_xlim(0, 13.5)
    figure.subplots_adjust(wspace=0.08)
    finish(figure, "3_irrelevant_tools", "How many irrelevant tools get loaded?",
           "Jev loads about a third as many as the next best system. 7,598 tools in catalog.", 0.66)


def rounds():
    figure, axis = plt.subplots(figsize=(7, 2.9))
    for i, system in enumerate(SYSTEMS):
        rows = pick(system, test=needs)
        first = 100 * statistics.fmean(r["found_at_round"] == "1" for r in rows)
        parts = [(first, BLUE, "white"), (found(rows) - first, "#9dc8f7", INK), (100 - found(rows), LIGHT, INK)]
        left = 0
        for width, color, ink in parts:
            axis.barh(i, width, left=left, height=0.66, color=color, edgecolor="white", lw=1.5)
            if width >= 3:
                axis.text(left + width / 2, i, f"{width:.0f}%", ha="center", va="center", color=ink)
            left += width
    name_rows(axis, SYSTEMS.values())
    axis.set_xlim(0, 100)
    axis.set_xticks([])
    axis.spines[:].set_visible(False)
    keys = [plt.Rectangle((0, 0), 1, 1, color=c) for c in (BLUE, "#9dc8f7", LIGHT)]
    axis.legend(keys, ["Found everything in the first round", "Needed more rounds", "Never found everything"], ncol=3,
                loc="lower left", bbox_to_anchor=(-0.01, 1), frameon=False, handlelength=1, columnspacing=1.4)
    axis.set_xlabel("% of the 80 requests that need tools. 7,598 tools in catalog, up to 10 rounds.")
    finish(figure, "4_search_rounds", "How many searches does it take?",
           "Jev finds everything in one round for 90% of requests, more than any other system.", 0.73)


def why_fail():
    figure, axes = plt.subplots(1, 2, figsize=(8.6, 2.0))
    causes = Counter(r["failure_cause"] for s in SYSTEMS for r in pick(s) if r["failure_cause"])
    names = {"search_miss": "Good query, but the\nsearch missed the tool", "bad_query": "Poor query from Claude", "no_search": "Claude never searched"}
    values = [causes[c] for c in names]
    bars(axes[0], names.values(), values, values, ["#777777"] * 3, f"All systems, 7,598 tools ({sum(values)} failures)")
    axes[0].set_xlim(0, max(values) * 1.2)
    lost = {}  # One place per request. Requests missing two tools lost both in the same place.
    for row in json.loads((HERE / "jev_misses.json").read_text()):
        key = (row["tools_in_catalog"], row["request"])
        assert lost.get(key, row["lost_at"]) == row["lost_at"]
        lost[key] = row["lost_at"]
    places = Counter(lost.values())
    names = {"BM25 shortlist": "BM25 left the tool\noff Jev's shortlist", "Jev": "Jev scored it too low", "Claude never searched": "Claude never searched"}
    values = [places[p] for p in names]
    bars(axes[1], names.values(), values, values, [BLUE] * 3, f"Jev only, all catalog sizes ({sum(values)} failures)")
    axes[1].set_xlim(0, max(values) * 1.2)
    figure.subplots_adjust(wspace=0.55)
    finish(figure, "5_why_searches_fail", "Why do searches fail?",
           "Claude's queries are rarely the problem. For Jev, the weak point is the BM25 shortlist.", 0.6)


def time_and_cost():
    timing = json.loads((HERE / "timing.json").read_text())["systems"]
    order = ["jev", "rerank", "embedding"]
    figure, axes = plt.subplots(1, 2, figsize=(8.6, 1.9), sharey=True, width_ratios=(1.5, 1))
    ms = {s: sorted(1000 * x["seconds"] for x in timing[s]["searches"]) for s in order}
    middle = [statistics.median(ms[s]) for s in order]
    slow = [ms[s][math.ceil(0.95 * len(ms[s])) - 1] for s in order]
    names = [SYSTEMS[s] for s in order]
    bars(axes[0], names, middle, [f"{a:.0f} ms  (95% finish within {b:,.0f} ms)" for a, b in zip(middle, slow)],
         jev_color(order), "Typical (median) time per search")
    axes[0].set_xlim(0, max(middle) * 1.75)
    cost = [1000 * statistics.fmean(x["cost"] for x in timing[s]["searches"]) for s in order]
    bars(axes[1], names, cost, [f"${c:.2f}" if c else "$0 (runs locally)" for c in cost], jev_color(order), "API cost per 1,000 searches")
    axes[1].set_xlim(0, max(cost) * 1.4)
    finish(figure, "6_time_and_cost", "Is it fast and cheap enough for production?",
           f"Jev takes about {middle[0] / 1000:.1f} seconds and costs under a fifth of a cent per search.", 0.62)


for draw in (catalog_growth, tools_needed, irrelevant, rounds, why_fail, time_and_cost):
    draw()
with PdfPages(OUT / "all_charts.pdf") as pdf:
    for page in pages:
        pdf.savefig(page, bbox_inches="tight", pad_inches=0.3)
print("Saved", len(pages), "charts to", OUT)

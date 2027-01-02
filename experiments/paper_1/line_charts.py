"""Draws four simple line charts from results.csv. Makes no API calls.

Also saves small versions without titles for the paper, in paper_v2/figures.

Usage: uv run --no-project --with matplotlib,numpy python line_charts.py
"""

import csv
import statistics
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

HERE = Path(__file__).parent
OUT = HERE / "line_charts"
BLUE, ORANGE, GRAY, INK, MUTED = "#257de0", "#f47230", "#b0b0b0", "#191919", "#666666"
# Drawn in this order, so Jev ends up on top.
SYSTEMS = {"regex": ("Regex", GRAY), "embedding": ("Embeddings", GRAY), "rerank": ("BM25 + MiniLM", GRAY),
           "bm25": ("BM25", ORANGE), "jev": ("BM25 + Jev", BLUE)}
SIZES = [500, 1000, 2000, 4000, 7598]

mpl.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Helvetica Neue", "Arial"], "font.size": 10,
    "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False, "axes.edgecolor": "#bbbbbb",
    "text.color": INK, "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED,
    "xtick.major.size": 0, "ytick.major.size": 0, "axes.grid": True, "axes.grid.axis": "y",
    "grid.color": "#ebebeb", "grid.linewidth": 0.8, "axes.axisbelow": True, "pdf.fonttype": 42,
})

with (HERE / "results.csv").open() as file:
    ROWS = list(csv.DictReader(file))
pages = []


def pick(system, size=SIZES[-1], test=lambda r: r["tools_needed"] != "0"):
    return [r for r in ROWS if r["system"] == system and int(r["tools_in_catalog"]) == size and test(r)]


def share(rows, test=lambda r: True) -> float:
    return 100 * statistics.fmean(r["all_found"] == "True" and test(r) for r in rows)


def draw(*args, **options) -> None:
    plot(*args, **options)
    with mpl.rc_context({"font.family": "serif", "font.serif": ["Times New Roman", "STIXGeneral"], "font.size": 8,
                         "axes.linewidth": 0.6}):
        plot(*args, **options, paper=True)


def plot(name, title, measure, series, labels, xlabel, top, unit="%", gap=0.055, paper=False) -> None:
    figure, axis = plt.subplots(figsize=(2.5, 1.95) if paper else (5.4, 3.3))
    gap, scale = (gap * 1.4, 0.65) if paper else (gap, 1)
    end, placed = len(labels) - 1, -top
    for system in SYSTEMS:
        if system in series:
            color, strong = SYSTEMS[system][1], SYSTEMS[system][1] != GRAY
            axis.plot(series[system], color=color, lw=scale * (2.8 if strong else 1.8), clip_on=False, zorder=3)
            axis.plot(end, series[system][-1], "o", color=color, ms=7 * scale, mec="white", mew=1.2 * scale, clip_on=False, zorder=4)
    for system in sorted(series, key=lambda s: series[s][-1]):
        value = series[system][-1]
        placed = max(value, placed + gap * top)
        number = f"{value:.0f}%" if unit else f"{value:.1f}"
        axis.annotate(f"{number}  {SYSTEMS[system][0]}", (end, placed), (10 * scale, 0), textcoords="offset points", va="center",
                      annotation_clip=False, fontweight="bold" if system == "jev" else "normal",
                      color=INK if SYSTEMS[system][1] != GRAY else MUTED)
    axis.set_xticks(range(len(labels)), labels)
    axis.set(ylim=(0, top), xlim=(-0.1, end), xlabel=xlabel)
    axis.yaxis.set_major_locator(mpl.ticker.MaxNLocator(5, integer=True))
    axis.yaxis.set_major_formatter(lambda v, _: f"{v:.0f}{unit}")
    if paper:
        axis.text(0, 1.07, measure.split(",")[0].split(".")[0], transform=axis.transAxes, color=MUTED)
        figure.savefig(HERE / "paper_v2" / "figures" / f"{name}.pdf", bbox_inches="tight", pad_inches=0.02)
        return
    axis.text(0, 1.17, title, transform=axis.transAxes, fontsize=12.5, fontweight="bold")
    axis.text(0, 1.07, measure, transform=axis.transAxes, color=MUTED)
    OUT.mkdir(exist_ok=True)
    for kind in ("pdf", "png"):
        figure.savefig(OUT / f"{name}.{kind}", bbox_inches="tight", pad_inches=0.08, dpi=220)
    pages.append(figure)


sizes = [f"{n:,}" for n in SIZES]
draw("1_catalog_growth", "Jev keeps finding the tools as the catalog grows", "Requests with every tool found",
     {s: [share(pick(s, n)) for n in SIZES] for s in SYSTEMS}, sizes, "Tools in catalog", 100)

# Regex is left out here. It loads 34 to 72, which would flatten every other line.
draw("2_irrelevant_tools", "Jev loads far fewer irrelevant tools", "Irrelevant tools loaded per request. Regex is off the chart, at 34 to 72.",
     {s: [statistics.fmean(float(r["irrelevant_tools"]) for r in pick(s, n, lambda r: True)) for n in SIZES]
      for s in SYSTEMS if s != "regex"}, sizes, "Tools in catalog", 20, unit="")

groups = ["1", "2-3", "4-5", "6-8"]
draw("3_tools_needed", "Jev holds up when a request needs more tools", "Requests with every tool found, 7,598 tools in catalog",
     {s: [share(pick(s, test=lambda r: r["group"] == g)) for g in groups] for s in SYSTEMS}, groups,
     "Tools the request needs", 100)

draw("4_single_call", "Jev usually needs just one search call", "Requests with every tool found by a single search call",
     {s: [share(pick(s, n), lambda r: int(r["search_calls"]) == 1) for n in SIZES] for s in SYSTEMS}, sizes,
     "Tools in catalog", 100)

with PdfPages(OUT / "all_charts.pdf") as pdf:
    for page in pages:
        pdf.savefig(page, bbox_inches="tight", pad_inches=0.3)
print("Saved", len(pages), "charts to", OUT)

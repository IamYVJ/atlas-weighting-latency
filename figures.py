"""Paper figures from the root dataset and analysis outputs."""
import csv
import json
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from acquire import COUNTRIES

ROOT = Path("work/2025-12-01/root/dataset.json")
OUT = Path("paper/figs")
K, F = 1001, 1004
BLUE, ORANGE, GREY, INK, MUTED = "#257de0", "#f47230", "#8c8c8c", "#1f1f1f", "#6b6b6b"
plt.rcParams.update({"font.size": 8, "axes.edgecolor": MUTED, "axes.labelcolor": INK,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False,
                     "axes.spines.right": False, "pdf.fonttype": 42})


def per_probe_medians(data):
    cells = defaultdict(lambda: defaultdict(list))
    for c, p, asn, mid, ts, v in data["cells"]:
        cells[c, p][mid].append(v)
    out = []
    for c in COUNTRIES:
        for p in data["selected"][c]:
            k, f = cells[c, p].get(K, []), cells[c, p].get(F, [])
            if len(k) == 28 and len(f) == 28:
                out.append((c, np.median(k), np.median(f), np.median(k + f)))
    return out


def catchment_figure(rows):
    fig, ax = plt.subplots(figsize=(3.3, 2.6))
    f = np.array([r[2] for r in rows])
    k = np.array([r[1] for r in rows])
    ax.scatter(f, k, s=14, color=BLUE, edgecolor="white", linewidth=0.6, zorder=3)
    lim = (0.5, 300)
    ax.plot(lim, lim, color=GREY, linestyle=":", linewidth=1)
    ax.text(150, 110, "equal", color=MUTED, ha="right", va="top", fontsize=7)
    ax.set(xscale="log", yscale="log", xlim=lim, ylim=lim,
           xlabel="Probe median RTT to F-root (ms)", ylabel="Probe median RTT to K-root (ms)")
    ax.grid(True, which="major", color="#e6e6e6", linewidth=0.5)
    above = int((k > f + 5).sum())
    print(f"catchments: n={len(rows)}, K > F + 5 ms: {above}")
    ax.set_title(f"Complete probes, five countries (n={len(rows)})", fontsize=7, color=INK, loc="left")
    fig.tight_layout()
    fig.savefig(OUT / "catchments.pdf")
    plt.close(fig)


def shift_figure():
    pooled = {r["country"]: r for r in csv.DictReader(open("output/root/estimates.csv")) if r["percentile"] == "50"}
    per = {(r["country"], int(r["target"])): r
           for r in csv.DictReader(open("output/root/per_target/per_target_estimates.csv")) if r["percentile"] == "50"}
    series = [("Pooled 56 cells (prespecified)", lambda c: pooled[c], GREY, "D"),
              ("K-root only (exploratory)", lambda c: per[c, K], BLUE, "o"),
              ("F-root only (exploratory)", lambda c: per[c, F], ORANGE, "s")]
    fig, ax = plt.subplots(figsize=(3.3, 3.4))
    for i, c in enumerate(COUNTRIES):
        for j, (label, get, color, marker) in enumerate(series):
            r = get(c)
            y = -(i * 4 + j)
            lo, hi, d = float(r["delta_low"]), float(r["delta_high"]), float(r["delta"])
            ax.plot([lo, hi], [y, y], color=color, linewidth=2, solid_capstyle="round")
            ax.plot(d, y, marker, color=color, markersize=5, markeredgecolor="white",
                    markeredgewidth=0.8, label=label if i == 0 else None, zorder=3)
    ax.axvline(0, color=MUTED, linewidth=0.8)
    for x in (-10, 10):
        ax.axvline(x, color=GREY, linestyle=":", linewidth=0.8)
    ax.set_yticks([-(i * 4 + 1) for i in range(len(COUNTRIES))], COUNTRIES)
    ax.tick_params(axis="y", length=0)
    ax.set_xlabel("AS-balanced minus probe-weighted median RTT (ms)")
    ax.set_xlim(-30, 52)
    fig.legend(loc="lower center", ncol=1, fontsize=6.5, frameon=False, handlelength=1,
               bbox_to_anchor=(0.5, 0.0))
    ax.set_title("p50 shift with paired 95% bootstrap intervals", fontsize=7, color=INK, loc="left")
    fig.tight_layout(rect=(0, 0.17, 1, 1))
    fig.savefig(OUT / "shift.pdf")
    plt.close(fig)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    catchment_figure(per_probe_medians(json.loads(ROOT.read_bytes())))
    shift_figure()

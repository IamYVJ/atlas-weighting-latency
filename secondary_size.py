"""EXPLORATORY: false-positive rate of the confirmation test (ROBUSTNESS_PLAN.md item 21).

Null: latency is unrelated to user share. Every frame AS draws a donor AS at random
from all complete pilot ASes, and its probes draw F-root summaries from that donor.
Uses the 200-probe design of secondary_power.py. Runs offline from data/.
"""
import argparse
import csv
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from robustness import Panel, users
from secondary_power import F, designs, difference
from secondary_users import panel_cells

LEVELS = (0.0125, 0.025)


def one_country(job):
    dataset, inputs, c, sims, reps, seed = job
    cells, asn, complete = panel_cells(json.loads(dataset.read_bytes()))
    u = users(inputs, c)
    groups = {}
    for p in complete[c]:
        groups.setdefault(asn[c, p], []).append(np.median(cells[c, p][F]))
    donors = [np.array(v) for v in groups.values()]
    frame = {int(p): a for p, a in json.loads((inputs / "frame.json").read_bytes())[c].items()}
    ids = designs(list(frame))["cap200"]
    rng = np.random.default_rng(seed)
    pvalues, points = [], []
    for _ in range(sims):
        pick = {a: donors[rng.integers(len(donors))] for a in sorted({frame[p] for p in ids})}
        kept = [p for p in ids if rng.random() < 0.8]
        q = Panel([rng.choice(pick[frame[p]]) for p in kept], [frame[p] for p in kept], u)
        counts = q.counts(reps, rng)
        counts = counts[q.weights(counts, "user").sum(axis=1) > 0]
        pvalues.append(np.mean(difference(q, counts) <= 0))
        points.append(difference(q, np.ones((1, len(q.x))))[0])
    pvalues = np.array(pvalues)
    return dict(country=c, sims=sims, reps=reps, **{f"reject_{l}": float(np.mean(pvalues <= l)) for l in LEVELS},
                median_point=float(np.median(points)), share_positive=float(np.mean(np.array(points) > 0)))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("dataset", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--inputs", type=Path, default=Path("data"))
    ap.add_argument("--sims", type=int, default=1000)
    args = ap.parse_args()
    jobs = [(args.dataset, args.inputs, c, args.sims, 1000, 4729 + i) for i, c in enumerate(("DE", "US"))]
    with ProcessPoolExecutor(2) as pool:
        rows = list(pool.map(one_country, jobs))
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / "size.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(r)

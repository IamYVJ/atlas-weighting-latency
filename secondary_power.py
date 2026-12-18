"""EXPLORATORY: power of a confirmation week for U-A F-root p50 (ROBUSTNESS_PLAN.md item 19).

Each frame AS gets a donor AS of the same network class (APNIC 0.1% rule) from
the pilot's complete probes; its probes draw F-root summaries from the donor.
Assumption: latency depends on class and donor only. A second model (ROBUSTNESS_PLAN.md
addendum 4) lets ASes observed in the pilot keep their own probes. Runs offline from data/.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np

from robustness import ACCESS, Panel, median, users
from secondary_users import panel_cells

F = 1004


def designs(frame):
    ranked = sorted(frame, key=lambda p: hashlib.sha256(f"atlas-pilot-1/{p}".encode()).digest())
    return {"cap60": ranked[:60], "cap200": ranked[:200], "full": ranked}


def simulate(ids, frame, u, donors, rng, own=None, retain=0.8):
    ases = sorted({frame[p] for p in ids})
    pick = {a: (own or {}).get(a) if a in (own or {}) else
            donors[u.get(a, 0) >= ACCESS][rng.integers(len(donors[u.get(a, 0) >= ACCESS]))] for a in ases}
    kept = [p for p in ids if rng.random() < retain]
    return [rng.choice(pick[frame[p]]) for p in kept], [frame[p] for p in kept]


def difference(q, counts):
    return median(q.x, q.weights(counts, "user")) - median(q.x, q.weights(counts, "as"))


def run(data, inputs, out, sims=200, reps=1000, seed=4729):
    out.mkdir(parents=True, exist_ok=True)
    cells, asn, complete = panel_cells(data)
    frames = json.loads((inputs / "frame.json").read_bytes())
    rows = []
    for i, c in enumerate(("DE", "US")):
        u = users(inputs, c)
        groups = {}
        for p in complete[c]:
            groups.setdefault(asn[c, p], []).append(np.median(cells[c, p][F]))
        donors = {flag: [np.array(v) for a, v in groups.items() if (u.get(a, 0) >= ACCESS) is flag] for flag in (True, False)}
        frame = {int(p): a for p, a in frames[c].items()}
        own = {a: np.array(v) for a, v in groups.items()}
        for (name, ids), model in [(d, m) for m in ("class_donor", "observed_as") for d in designs(list(frame)).items()]:
            rng = np.random.default_rng(seed + i)
            hits, points, widths = 0, [], []
            for _ in range(sims):
                x, g = simulate(ids, frame, u, donors, rng, own if model == "observed_as" else None)
                q = Panel(x, g, u)
                one = np.ones((1, len(q.x)))
                points.append(difference(q, one)[0])
                c_ = q.counts(reps, rng)
                c_ = c_[q.weights(c_, "user").sum(axis=1) > 0]
                lo, hi = np.percentile(difference(q, c_), [1.25, 98.75])
                hits += lo > 0
                widths.append(hi - lo)
            rows.append(dict(country=c, model=model, design=name, probes=len(ids), ases=len({frame[p] for p in ids}),
                             power=hits / sims, median_point=float(np.median(points)),
                             point_p10=float(np.percentile(points, 10)), point_p90=float(np.percentile(points, 90)),
                             median_interval_width=float(np.median(widths))))
            print(rows[-1], flush=True)
    with (out / "power.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("dataset", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--inputs", type=Path, default=Path("data"))
    args = ap.parse_args()
    run(json.loads(args.dataset.read_bytes()), args.inputs, args.output)

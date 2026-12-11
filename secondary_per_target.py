"""EXPLORATORY, chosen after seeing the primary results.

The primary analysis summarises each probe by the median of its 56 cells across
both targets. When a probe's latency to the two anycast services differs widely,
that median falls between them and describes neither. This script repeats the
primary estimators separately for each target, on the same complete probes,
with the same seeds, replicate count and decision thresholds. It does not
change or replace the prespecified primary result.
"""
import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from acquire import COUNTRIES, HOURS, dates, midnight, save
from analyze import MIN_AS, MIN_PROBES, MIN_RETENTION, estimates, statistics_for


def material(a, b):
    return abs(b - a) >= 10 or abs(100 * (b - a) / a) >= 10


def run(data, out, reps=1500, seed=4729):
    out.mkdir(parents=True, exist_ok=True)
    days = dates(data["start"])
    targets = sorted(int(m) for m in data["targets"])
    slots = [(m, midnight(d) + 3600 * h) for m in targets for d in days for h in HOURS]
    matrix, asns = defaultdict(dict), {}
    for c, p, asn, mid, ts, val in data["cells"]:
        matrix[c, p][mid, ts] = val
        asns[c, p] = asn
    rows, checks, decisions = [], [], []
    for i, c in enumerate(COUNTRIES):
        cohort = data["selected"][c]
        complete = [p for p in cohort if len(matrix[c, p]) == len(slots)]
        groups = [asns[c, p] for p in complete]
        eligible = (len(complete) >= MIN_PROBES and len(set(groups)) >= MIN_AS
                    and len(complete) / len(cohort) >= MIN_RETENTION)
        if not eligible:
            continue
        for mid in targets:
            own = [s for s in slots if s[0] == mid]
            full = np.array([[matrix[c, p][s] for s in own] for p in complete])
            point, draws = statistics_for(np.median(full, axis=1), groups, reps, seed + i)
            delta, paired = point[1] - point[0], draws[:, 1] - draws[:, 0]
            for j, q in enumerate((50, 75, 95)):
                row = dict(country=c, target=mid, percentile=q, probes=len(complete), ases=len(set(groups)))
                for name, value, sample in (("probe", point[0, j], draws[:, 0, j]),
                                            ("as_balanced", point[1, j], draws[:, 1, j]),
                                            ("delta", delta[j], paired[:, j]),
                                            ("pct_delta", 100 * delta[j] / point[0, j],
                                             100 * paired[:, j] / draws[:, 0, j])):
                    row[name] = value
                    row[name + "_low"], row[name + "_high"] = np.percentile(sample, [2.5, 97.5])
                rows.append(row)
            stable = True
            for d in days:
                start = midnight(d)
                keep = [not start <= s[1] < start + 86400 for s in own]
                values = np.median(full[:, keep], axis=1)
                order = np.argsort(values)
                _, ids = np.unique(np.array(groups)[order], return_inverse=True)
                a, b = estimates(values[order], ids, np.ones(len(order)))[:, 0]
                checks.append(dict(country=c, target=mid, omitted_day=start, probe_ms=a, as_ms=b, delta_ms=b - a))
                stable &= material(a, b) and np.sign(b - a) == np.sign(delta[0])
            p50 = rows[-3]
            precise = (p50["delta_low"] > -10 and p50["delta_high"] < 10
                       and p50["pct_delta_low"] > -10 and p50["pct_delta_high"] < 10)
            decisions.append(dict(country=c, target=mid,
                                  decision=("material and robust" if material(*point[:, 0]) and stable
                                            else "within margins" if precise else "inconclusive")))
    fields = ["country", "target", "percentile", "probes", "ases"] + [
        k + s for k in ("probe", "as_balanced", "delta", "pct_delta") for s in ("", "_low", "_high")]
    for name, f, r in (("per_target_estimates.csv", fields, rows),
                       ("per_target_leave_one_day_out.csv",
                        ["country", "target", "omitted_day", "probe_ms", "as_ms", "delta_ms"], checks),
                       ("per_target_decisions.csv", ["country", "target", "decision"], decisions)):
        with (out / name).open("w", newline="") as fh:
            w = csv.DictWriter(fh, f)
            w.writeheader()
            w.writerows(r)
    save(out / "README.json", dict(status="EXPLORATORY (post hoc)", reps=reps, seed=seed,
                                   note=__doc__.strip(), panel=data["panel"], targets=data["targets"]))
    return rows, decisions


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("dataset", type=Path)
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    run(json.loads(args.dataset.read_bytes()), args.output)

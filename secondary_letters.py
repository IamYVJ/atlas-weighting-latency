"""EXPLORATORY: probe, AS-balanced and user-weighted p50 for all twelve root letters (ROBUSTNESS_PLAN.md item 17).

Uses the K/F dataset and the ten-letter dataset from secondary_roots.py. Per letter,
a probe is complete with all 28 cells. Runs offline from the datasets and data/.
"""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from acquire import COUNTRIES
from robustness import Panel, holm, shift, users
from secondary_roots import LETTERS

NAMES = {1001: "K", 1004: "F", **LETTERS}


def run(datasets, inputs, out, reps=1500, seed=4729):
    out.mkdir(parents=True, exist_ok=True)
    cells, asn, selected = defaultdict(list), {}, {}
    for data in datasets:
        selected = data["selected"]
        for c, p, a, mid, ts, v in data["cells"]:
            cells[c, p, mid].append(v)
            asn[c, p] = a
    rows = []
    for i, c in enumerate(COUNTRIES):
        u = users(inputs, c)
        for mid, letter in NAMES.items():
            ids = [p for p in selected[c] if len(cells[c, p, mid]) == 28]
            ases = {asn[c, p] for p in ids}
            row = dict(country=c, letter=letter, msm=mid, complete=len(ids), ases=len(ases),
                       eligible=len(ids) >= 20 and len(ases) >= 10)
            if len(ases) > 1:
                q = Panel([np.median(cells[c, p, mid]) for p in ids], [asn[c, p] for p in ids], u)
                for name, scheme, ref in (("A-P", "as", "probe"), ("U-P", "user", "probe"), ("U-A", "user", "as")):
                    r = shift(q, scheme, reps, seed + i, reference=ref)
                    if name == "A-P":
                        row["probe_ms"] = r["reference_ms"]
                    row[f"{name}"], row[f"{name}_low"], row[f"{name}_high"], row[f"{name}_p"] = \
                        r["delta"], r["low"], r["high"], r["p"]
            rows.append(row)
    family = [(r, k) for r in rows if r["eligible"] for k in ("U-P", "U-A")]
    for (r, k), kept in zip(family, holm([r[f"{k}_p"] for r, k in family])):
        r[f"{k}_holm"] = bool(kept)
    summary = []
    for c in COUNTRIES:
        ok = [r for r in rows if r["country"] == c and r["eligible"]]
        summary.append(dict(country=c, letters=len(ok), u_minus_a_positive=sum(r["U-A"] > 0 for r in ok),
                            u_minus_a_excl_zero=sum(r["U-A_low"] > 0 for r in ok),
                            a_minus_p_negative=sum(r["A-P"] < 0 for r in ok),
                            u_minus_p_positive=sum(r["U-P"] > 0 for r in ok),
                            holm_survivors=";".join(f"{r['letter']}:{k}" for r in ok for k in ("U-P", "U-A")
                                                    if r.get(f"{k}_holm"))))
    for name, data in (("letters", rows), ("letters_summary", summary)):
        with (out / f"{name}.csv").open("w", newline="") as fh:
            w = csv.DictWriter(fh, list(dict.fromkeys(k for r in data for k in r)))
            w.writeheader()
            w.writerows(data)
    return rows, summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output", type=Path)
    ap.add_argument("--datasets", type=Path, nargs="+",
                    default=[Path("work/2025-12-01/root/dataset.json"), Path("work/2025-12-01/roots12/dataset.json")])
    ap.add_argument("--inputs", type=Path, default=Path("data"))
    args = ap.parse_args()
    run([json.loads(p.read_bytes()) for p in args.datasets], args.inputs, args.output)

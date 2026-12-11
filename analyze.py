"""Analyze a completed dataset on a prespecified rectangular panel."""
import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from acquire import COUNTRIES, HOURS, dates, midnight, save

MIN_PROBES, MIN_AS, MIN_RETENTION = 20, 10, 0.5


def estimates(latency, group, count):
    """Weighted inverse empirical CDF. Arrays sorted in ascending latency order."""
    # Each cluster copy has its original size under within-AS resampling.
    point_weights = (count, count / np.bincount(group)[group])
    def quantiles(weights):
        cdf = weights.cumsum()
        return latency[np.searchsorted(cdf, np.array([.5, .75, .95]) * cdf[-1] - 1e-12)]
    return np.array([quantiles(w) for w in point_weights])


def statistics_for(values, labels, reps, seed):
    order = np.argsort(values)
    values = np.array(values)[order]
    _, group = np.unique(np.array(labels)[order], return_inverse=True)
    members = [np.flatnonzero(group == i) for i in range(group.max()+1)]
    sizes = np.array([len(m) for m in members])
    point = estimates(values, group, np.ones(len(values)))
    rng = np.random.default_rng(seed)
    draws = []
    for _ in range(reps):
        copies = rng.multinomial(len(members), np.ones(len(members))/len(members))
        counts = np.zeros(len(values), dtype=int)
        for inds, n, k in zip(members, sizes, copies):
            if k:
                counts[inds] = rng.multinomial(int(k*n), np.ones(n)/n)
        draws.append(estimates(values, group, counts))
    return point, np.array(draws)


def write_table(path, fields, rows):
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fields)
        writer.writeheader()
        writer.writerows(rows)


def analyze(data, out, reps=1500, seed=4729):
    if reps < 1:
        raise ValueError("reps must be positive")
    out.mkdir(parents=True, exist_ok=True)
    days = dates(data["start"])
    slots = [(int(m), midnight(d)+3600*h) for m in data["targets"] for d in days for h in HOURS]
    if len(data["targets"]) < 2 or len(set(data["targets"].values())) != len(data["targets"]):
        raise ValueError("Need distinct target addresses")
    support = set(slots)
    matrix = defaultdict(dict)
    asns = {}
    for c, p, asn, mid, ts, val in data["cells"]:
        key, slot = (c,p), (mid,ts)
        if (slot not in support or p not in data["selected"][c] or slot in matrix[key]
                or asns.setdefault(key, asn) != asn or not np.isfinite(val) or val <= 0):
            raise ValueError("Invalid cell, duplicated cell, or unstable ASN")
        matrix[key][slot] = val
    coverage, cells, results, checks = [], [], [], []
    for i, c in enumerate(COUNTRIES):
        cohort = data["selected"][c]
        complete = [p for p in cohort if len(matrix[c,p]) == len(slots)]
        for mid, ts in slots:
            available = [p for p in cohort if (mid,ts) in matrix[c,p]]
            cells.append(dict(country=c, measurement=mid, utc_epoch=ts, selected=len(cohort),
                              validated_probes=len(available), validated_asns=len({asns[c,p] for p in available})))
        groups = [asns[c,p] for p in complete]
        sizes = Counter(groups)
        retention = len(complete)/len(cohort) if cohort else 0
        eligible = len(complete)>=MIN_PROBES and len(sizes)>=MIN_AS and retention>=MIN_RETENTION
        summary = dict(country=c, frame=data["frame_sizes"][c], selected=len(cohort), any_valid=sum(bool(matrix[c,p]) for p in cohort),
                       complete=len(complete), represented_as=len(sizes), retention=retention,
                       as_hhi=sum((n/len(complete))**2 for n in sizes.values()) if sizes else None,
                       eligible=eligible, decision="insufficient coverage")
        coverage.append(summary)
        if not eligible:
            continue
        full = np.array([[matrix[c,p][s] for s in slots] for p in complete])
        point, draws = statistics_for(np.median(full, axis=1), groups, reps, seed+i)
        delta = point[1]-point[0]
        paired = draws[:,1]-draws[:,0]
        for j, q in enumerate((50,75,95)):
            row = dict(country=c, percentile=q)
            for name, value, sample in (("probe",point[0,j],draws[:,0,j]), ("as_balanced",point[1,j],draws[:,1,j]),
                                        ("delta",delta[j],paired[:,j]), ("pct_delta",100*delta[j]/point[0,j],
                                                                      100*paired[:,j]/draws[:,0,j])):
                row[name] = value
                row[name+"_low"], row[name+"_high"] = np.percentile(sample,[2.5,97.5])
            results.append(row)
        def material(a,b):
            return abs(b-a)>=10 or abs(100*(b-a)/a)>=10
        stable = True
        for label, items, axis in (("target",sorted({s[0] for s in slots}),0),
                                  ("day",[midnight(d) for d in days],1)):
            for item in items:
                keep = [s[0]!=item if axis==0 else not item<=s[1]<item+86400 for s in slots]
                values = np.median(full[:,keep],axis=1)
                order = np.argsort(values)
                _, ids = np.unique(np.array(groups)[order],return_inverse=True)
                a,b = estimates(values[order],ids,np.ones(len(order)))[:,0]
                checks.append(dict(country=c,omitted=label,value=item,delta_ms=b-a,probe_ms=a,as_ms=b))
                stable &= material(a,b) and np.sign(b-a)==np.sign(delta[0])
        p50 = results[-3]
        equivalent = (p50["delta_low"] > -10 and p50["delta_high"] < 10 and
                      p50["pct_delta_low"] > -10 and p50["pct_delta_high"] < 10)
        summary["decision"] = ("material and robust" if material(*point[:,0]) and stable
                               else "within margins" if equivalent else "inconclusive")
    as_rows = []
    for c in COUNTRIES:
        complete_asns = Counter(asns[c,p] for p in data["selected"][c] if len(matrix[c,p]) == len(slots))
        total = sum(complete_asns.values())
        for asn, n in sorted(complete_asns.items()):
            as_rows.append(dict(country=c, asn=asn, probes=n, probe_share=n/total,
                                balanced_share=1/len(complete_asns)))
    write_table(out/"as_coverage.csv", ["country","asn","probes","probe_share","balanced_share"], as_rows)
    write_table(out/"coverage.csv", coverage[0].keys(), coverage)
    write_table(out/"support.csv", cells[0].keys(), cells)
    fields = ["country","percentile"]+[k+s for k in ("probe","as_balanced","delta","pct_delta") for s in ("","_low","_high")]
    write_table(out/"estimates.csv", fields, results)
    write_table(out/"leave_one_out.csv", ["country","omitted","value","delta_ms","probe_ms","as_ms"], checks)
    useful = {r["country"] for r in coverage if r["decision"] in ("within margins","material and robust")}
    decision = bool(useful & {"IN","BR","ZA"}) and bool(useful & {"DE","US"})
    status = "GO" if decision else "NO-GO"
    if data["source"] != "historical" or reps < 1000:
        status = "TEST ONLY"
    save(out/"decision.json", dict(status=status, source=data["source"], start=data["start"], panel=data["panel"],
                                    targets=data["targets"], reps=reps, seed=seed, audit=data["audit"]))
    fig, ax = plt.subplots(figsize=(7,4))
    ax.bar(COUNTRIES,[r["selected"] for r in coverage],label="Selected",color="#bbc9d2")
    ax.bar(COUNTRIES,[r["complete"] for r in coverage],label="Complete panel",color="#086b71")
    ax.set(ylabel="Probes",title=f'{data["source"].upper()} | {data["panel"]} panel coverage')
    ax.legend()
    fig.tight_layout()
    fig.savefig(out/"coverage.png",dpi=150)
    plt.close(fig)
    fig,ax=plt.subplots(figsize=(7,4))
    for r in results:
        if r["percentile"] == 50:
            ax.plot([r["delta_low"],r["delta_high"]],[r["country"]]*2,color="#157580")
            ax.plot(r["delta"],r["country"],"o",color="#173d55")
    if not results:
        ax.text(.5,.5,"No country met the coverage thresholds",transform=ax.transAxes,ha="center")
    ax.axvline(0,color="grey",linestyle=":")
    ax.set(xlabel="AS-balanced minus probe-weighted median RTT (ms)",title=f'{data["source"].upper()} | paired 95% cluster intervals')
    fig.tight_layout()
    fig.savefig(out/"median_shift.png",dpi=150)
    plt.close(fig)
    return coverage, results


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dataset",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--reps",type=int,default=1500)
    p.add_argument("--seed",type=int,default=4729)
    args = p.parse_args()
    raw = args.dataset.read_bytes()
    analyze(json.loads(raw),args.output,args.reps,args.seed)
    save(args.output/"input.json", {"sha256": hashlib.sha256(raw).hexdigest(), "file": args.dataset.name})

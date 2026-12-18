"""EXPLORATORY robustness checks listed in ROBUSTNESS_PLAN.md.

User weighting, network type, interval-based materiality, continuous
estimators, bootstrap coverage, relaxed completeness, interception, sample
cap and source-address stability. The prespecified result is not changed.

The analysis runs offline from the dataset and the files in data/. Use
--prepare to rebuild those files, which needs network access or the raw cache.
"""
import argparse
import csv
import hashlib
import json
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from acquire import (API, ARCHIVE, COUNTRIES, HOURS, ROOTS, WINDOW, Cache, cohort, dates,
                     midnight, ping_cell, save)

APNIC = "https://stats.labs.apnic.net/cgi-bin/aspop?c={}&d=01/12/2025&f=j"
TARGETS = {1001: "K", 1004: "F"}
ACCESS, ACCESS_LOW = 0.1, 0.01  # percent of the country's estimated users
INTERCEPTED = {62590, 61480}
VIOLATORS = ("https://raw.githubusercontent.com/kizhikevich/violating_ripe_probes/"
             "abd1930905b299f277e81ef451edbd66e10108b7/probe_ids_{}.txt")
LISTS = ("20251201", "20251215", "20260101")  # 20251215 covers 1-7 December 2025
SAME_SITE = (("US", 1001, "us-mia"), ("DE", 1001, "de-fra"), ("DE", 1004, "fra/cf"), ("ZA", 1001, "za-jnb"))


def users(inputs, country):
    """{asn: percent of the country's estimated users}"""
    payload = json.loads((inputs / f"apnic_{country}.json").read_bytes())
    if payload["Date"] != "01/12/2025":
        raise ValueError(f"APNIC returned {payload['Date']}")
    return {r["AS"]: float(r["Percent of CC Pop"]) for r in payload["Data"] if r["CC"] == country}


class Panel:
    """Probe summaries sorted by value, with AS groups and per-AS user weight."""

    def __init__(self, values, labels, user=None):
        order = np.argsort(values, kind="stable")
        self.x = np.asarray(values, float)[order]
        self.asn, self.g = np.unique(np.asarray(labels)[order], return_inverse=True)
        self.n = np.bincount(self.g)
        self.u = np.array([(user or {}).get(int(a), 0.0) for a in self.asn])

    def counts(self, reps, rng):
        """Two-stage resampling: ASes, then probes within each drawn AS."""
        a = len(self.n)
        copies = rng.multinomial(a, np.ones(a) / a, size=reps)
        out = copies[:, self.g].copy()
        for i in np.flatnonzero(self.n > 1):
            idx = np.flatnonzero(self.g == i)
            out[:, idx] = rng.multinomial(copies[:, i] * self.n[i], np.ones(self.n[i]) / self.n[i])
        return out

    def weights(self, counts, scheme):
        if scheme == "probe":
            return counts.astype(float)
        per_as = counts / self.n[self.g]
        return per_as if scheme == "as" else per_as * self.u[self.g]


def median(x, w):
    """Weighted inverse-CDF median per row, as in analyze.estimates."""
    cdf = np.cumsum(w, axis=1)
    return x[np.argmax(cdf >= 0.5 * cdf[:, -1:] - 1e-12, axis=1)]


def interpolated(x, w):
    """Weighted median with linear interpolation between weight midpoints."""
    out = []
    for row in w:
        k = row > 0
        mid = np.cumsum(row[k]) - row[k] / 2
        out.append(np.interp(0.5 * row.sum(), mid, x[k]))
    return np.array(out)


def geometric(x, w):
    return np.exp((w * np.log(x)).sum(axis=1) / w.sum(axis=1))


def shift(panel, scheme, reps, seed, stat=median, reference="probe"):
    """Point and interval for scheme minus the reference weighting."""
    one = np.ones((1, len(panel.x)), dtype=int)
    base = stat(panel.x, panel.weights(one, reference))[0]
    alt = stat(panel.x, panel.weights(one, scheme))[0]
    c = panel.counts(reps, np.random.default_rng(seed))
    w = panel.weights(c, scheme)
    ok = w.sum(axis=1) > 0
    d = stat(panel.x, w[ok]) - stat(panel.x, panel.weights(c[ok], reference))
    lo, hi = np.percentile(d, [2.5, 97.5])
    return dict(reference_ms=base, alt_ms=alt, delta=alt - base, low=lo, high=hi, pct=100 * (alt - base) / base,
                p=two_sided(d))


def two_sided(d):
    return float(min(1.0, 2 * min(np.mean(d <= 0), np.mean(d >= 0))))


def holm(pvalues, level=0.05):
    """Holm step-down: which hypotheses are rejected at family-wise `level`."""
    order = np.argsort(pvalues, kind="stable")
    keep = np.zeros(len(pvalues), bool)
    for rank, i in enumerate(order):
        if pvalues[i] > level / (len(pvalues) - rank):
            break
        keep[i] = True
    return keep


def mean(x, w):
    return (w * x).sum(axis=1) / w.sum(axis=1)


def group_difference(first, second, reps, seed, stat=interpolated):
    """Difference in a probe-weighted statistic between two groups, each resampled by AS then probe."""
    rng = np.random.default_rng(seed)
    out = []
    for values, labels in (first, second):
        q = Panel(values, labels)
        point = stat(q.x, np.ones((1, len(q.x))))[0]
        out.append((point, stat(q.x, q.counts(reps, rng).astype(float))))
    d = out[0][1] - out[1][1]
    lo, hi = np.percentile(d, [2.5, 97.5])
    return dict(first=out[0][0], second=out[1][0], delta=out[0][0] - out[1][0], low=lo, high=hi, p=two_sided(d))


def coverage(panel, outer, inner, seed, scheme="as"):
    """Share of nominal 95% intervals containing the known shift of a pseudo-population."""
    rng = np.random.default_rng(seed)
    one = np.ones((1, len(panel.x)), dtype=int)
    truth = (median(panel.x, panel.weights(one, scheme)) - median(panel.x, panel.weights(one, "probe")))[0]
    members = [panel.x[panel.g == i] for i in range(len(panel.n))]
    hit = zero = 0
    for _ in range(outer):
        pick = rng.integers(len(members), size=len(members))
        if scheme == "user" and not panel.u[pick].any():
            continue
        sample = Panel(np.concatenate([members[i] for i in pick]),
                       np.concatenate([np.full(len(members[i]), j) for j, i in enumerate(pick)]),
                       {j: panel.u[i] for j, i in enumerate(pick)})
        c = sample.counts(inner, rng)
        c = c[sample.weights(c, scheme).sum(axis=1) > 0]
        d = median(sample.x, sample.weights(c, scheme)) - median(sample.x, sample.weights(c, "probe"))
        lo, hi = np.percentile(d, [2.5, 97.5])
        hit += lo <= truth <= hi
        zero += lo <= 0 <= hi
    return truth, hit / outer, zero / outer


def concentration(asns):
    n = np.array(list(Counter(asns).values()))
    p = n / n.sum()
    return dict(probes=int(n.sum()), ases=len(n), hhi=float((p ** 2).sum()), top=float(p.max()),
                single_probe_share=float((n == 1).sum() / n.sum()), single_as_share=float((n == 1).mean()),
                tv=float(0.5 * np.abs(p - 1 / len(n)).sum()))


def source_changes(cache, data, archives):
    """Distinct public result sources per probe-day, replaying cached ping results."""
    seen = defaultdict(set)
    for c, probes in data["selected"].items():
        for i, d in enumerate(dates(data["start"])):
            eligible = {p: 1 for p in probes
                        if (q := archives[i].get(p, {})).get("country_code") == c
                        and q.get("asn_v4") == archives[0][p]["asn_v4"] and q.get("is_anchor") is False}
            for h in HOURS:
                ts = midnight(d) + h * 3600
                for mid, ip in ROOTS.items():
                    recs = cache.get(f"{API}measurements/{mid}/results/", start=ts, stop=ts + WINDOW,
                                     probe_ids=",".join(map(str, eligible)))
                    for p, bursts in ping_cell(recs, eligible, mid, ip, ts)[0].items():
                        seen[p, i].update(b[0] for b in bursts)
    per_probe = defaultdict(set)
    for (p, _), s in seen.items():
        per_probe[p] |= s
    return dict(distinct_probe_source_days=sum(map(len, seen.values())), probe_days=len(seen), probe_days_with_change=sum(len(s) > 1 for s in seen.values()),
                probes=len(per_probe), probes_with_change_in_week=sum(len(s) > 1 for s in per_probe.values()))


def prepare(data, cache, inputs):
    """Save APNIC estimates, the probe frame (ID, country, ASN) and source stability."""
    inputs.mkdir(parents=True, exist_ok=True)
    for c in COUNTRIES:
        save(inputs / f"apnic_{c}.json", cache.get(APNIC.format(c)))
    archives = [{p["id"]: p for p in cache.get(ARCHIVE + d.strftime("%Y/%m/%Y%m%d.json.bz2"))["objects"]}
                for d in dates(data["start"])]
    full = cohort(archives[0], None)
    save(inputs / "frame.json", {c: {str(p): archives[0][p]["asn_v4"] for p in full[c]} for c in COUNTRIES})
    save(inputs / "source_stability.json", source_changes(cache, data, archives))
    flags = {}
    for day in LISTS:
        req = urllib.request.Request(VIOLATORS.format(day), headers={"User-Agent": "AtlasBiasPilot/1.0"})
        body = urllib.request.urlopen(req, timeout=60).read()
        ids = {int(t) for t in body.decode().replace(",", " ").split() if t.isdigit()}
        cohort_ids = {p for c in COUNTRIES for p in data["selected"][c]}
        flags[day] = dict(url=VIOLATORS.format(day), sha256=hashlib.sha256(body).hexdigest(),
                          listed=len(ids), cohort_probes_listed=sorted(ids & cohort_ids))
    save(inputs / "location_flags.json", flags)


def run(data, inputs, site_rows, out, reps=1500, seed=4729, outer=1000, inner=1000):
    sites = {(int(r["probe"]), int(r["target"])): r["modal_site"] for r in site_rows}
    out.mkdir(parents=True, exist_ok=True)
    cells, asn = defaultdict(lambda: defaultdict(list)), {}
    for c, p, a, mid, ts, v in data["cells"]:
        cells[c, p][mid].append(v)
        asn[c, p] = a
    frame = {c: {int(p): a for p, a in v.items()} for c, v in json.loads((inputs / "frame.json").read_bytes()).items()}
    shifts, types, cover, caps, frankfurt, loo = [], [], [], [], [], []
    for i, c in enumerate(COUNTRIES):
        u = users(inputs, c)
        complete = [p for p in data["selected"][c] if all(len(cells[c, p][m]) == 28 for m in TARGETS)]
        for name, ids in (("frame", frame[c]), ("selected", data["selected"][c]), ("complete", complete)):
            caps.append(dict(country=c, set=name, **concentration([frame[c][p] for p in ids])))
        for mid, svc in TARGETS.items():
            def panel(ids):
                return Panel([np.median(cells[c, p][mid]) for p in ids], [asn[c, p] for p in ids], u)

            def add(check, ids, scheme="as", stat=median, reference="probe"):
                q = panel(ids)
                shifts.append(dict(check=check, country=c, service=svc, probes=len(ids), ases=len(q.n),
                                   **shift(q, scheme, reps, seed + i, stat, reference)))
            base = panel(complete)
            add("as_balanced", complete)
            add("user_weighted", complete, "user")
            add("user_minus_as", complete, "user", reference="as")
            add("user_interpolated", complete, "user", interpolated)
            for a in base.asn[base.u > 0]:
                q = panel([p for p in complete if asn[c, p] != a])
                r = shift(q, "user", 1, 0)
                loo.append(dict(country=c, service=svc, omitted_as=int(a), user_pct=u[int(a)],
                                probe_ms=r["reference_ms"], user_ms=r["alt_ms"], delta=r["delta"]))
            add("interpolated", complete, stat=interpolated)
            add("geometric_mean", complete, stat=geometric)
            add("complete_26_of_28", [p for p in data["selected"][c] if len(cells[c, p][mid]) >= 26])
            if c == "ZA":
                add("without_intercepted", [p for p in complete if p not in INTERCEPTED])
            for cut in (ACCESS, ACCESS_LOW):
                acc = [p for p in complete if u.get(asn[c, p], 0) >= cut]
                oth = [p for p in complete if u.get(asn[c, p], 0) < cut]
                add(f"access_only_{cut}", acc)
                ases = {asn[c, p] for p in complete}
                types.append(dict(country=c, service=svc, threshold_pct=cut, access_probes=len(acc),
                                  other_probes=len(oth), access_probe_weight=len(acc) / len(complete),
                                  access_as_weight=len({asn[c, p] for p in acc}) / len(ases),
                                  access_median=float(np.median([np.median(cells[c, p][mid]) for p in acc])),
                                  other_median=float(np.median([np.median(cells[c, p][mid]) for p in oth])),
                                  user_coverage_pct=sum(u.get(a, 0) for a in ases),
                                  probes_without_apnic=sum(asn[c, p] not in u for p in complete)))
            for scheme in ("as", "user"):
                t, hit, zero = coverage(base, outer, inner, seed + i, scheme)
                cover.append(dict(country=c, service=svc, scheme=scheme, known_shift=t, coverage=hit, contains_zero=zero))
            if c == "DE":
                for site in (("de-fra",) if svc == "K" else ("fra/cf", "fra/isc")):
                    at = [p for p in complete if sites.get((p, mid)) == site]
                    for label, test in (("access", True), ("other", False)):
                        for multi in (True, False):
                            v = [np.median(cells[c, p][mid]) for p in at
                                 if (u.get(asn[c, p], 0) >= ACCESS) is test
                                 and bool(base.n[list(base.asn).index(asn[c, p])] > 1) is multi]
                            frankfurt.append(dict(service=svc, site=site, type=label, multi_probe_as=multi,
                                                  probes=len(v), median=float(np.median(v)) if v else None))
    family = [r for r in shifts if r["check"] in ("as_balanced", "user_weighted", "user_minus_as")]
    for r, kept in zip(family, holm([r["p"] for r in family])):
        r["holm_family"], r["holm_reject"] = "A", bool(kept)
    same_site = []
    for c, mid, place in SAME_SITE:
        rows = [r for r in site_rows if r["country"] == c and int(r["target"]) == mid and r["modal_site"] == place]
        groups = [([float(r["rtt"]) for r in rows if r["multi_probe_as"] == m], [int(r["asn"]) for r in rows if r["multi_probe_as"] == m])
                  for m in ("True", "False")]
        same_site.append(dict(comparison=f"{c} {TARGETS[mid]} at {place}, median ms", multi_probes=len(groups[0][0]),
                              multi_ases=len(set(groups[0][1])), single_probes=len(groups[1][0]),
                              single_ases=len(set(groups[1][1])), **group_difference(*groups, reps, seed)))
    rows = [r for r in site_rows if r["country"] == "US" and r["target"] == "1001" and r["modal_site"] != "unknown"
            and not r["modal_site"].startswith("non-root")]
    groups = [([float(not r["modal_site"].startswith("us-")) for r in rows if r["multi_probe_as"] == m],
               [int(r["asn"]) for r in rows if r["multi_probe_as"] == m]) for m in ("True", "False")]
    same_site.append(dict(comparison="US K share routed abroad", multi_probes=len(groups[0][0]), multi_ases=len(set(groups[0][1])),
                          single_probes=len(groups[1][0]), single_ases=len(set(groups[1][1])),
                          **group_difference(*groups, reps, seed, stat=mean)))
    for r, kept in zip(same_site, holm([r["p"] for r in same_site])):
        r["holm_family"], r["holm_reject"] = "B", bool(kept)
    flags = json.loads((inputs / "location_flags.json").read_bytes())
    flagged = set(flags["20251215"]["cohort_probes_listed"])
    flagged_any = {p for f in flags.values() for p in f["cohort_probes_listed"]}
    for name, drop in (("without_flagged_location", flagged), ("without_flagged_location_any_list", flagged_any)):
        for i, c in enumerate(COUNTRIES):
            u = users(inputs, c)
            complete = [p for p in data["selected"][c] if all(len(cells[c, p][m]) == 28 for m in TARGETS)]
            if not set(complete) & drop:
                continue
            kept_ids = [p for p in complete if p not in drop]
            for mid, svc in TARGETS.items():
                q = Panel([np.median(cells[c, p][mid]) for p in kept_ids], [asn[c, p] for p in kept_ids], u)
                for scheme in ("as", "user"):
                    shifts.append(dict(check=f"{name}_{scheme}", country=c, service=svc, probes=len(kept_ids),
                                       ases=len(q.n), **shift(q, scheme, reps, seed + i)))
    for name, rows in (("shifts", shifts), ("network_type", types), ("bootstrap_coverage", cover),
                       ("concentration", caps), ("frankfurt", frankfurt),
                       ("user_leave_one_as_out", loo), ("same_site", same_site)):
        with (out / f"{name}.csv").open("w", newline="") as fh:
            w = csv.DictWriter(fh, list(dict.fromkeys(k for r in rows for k in r)))
            w.writeheader()
            w.writerows(rows)
    save(out / "README.json", dict(status="EXPLORATORY (post hoc)", plan="ROBUSTNESS_PLAN.md", reps=reps, seed=seed,
                                   outer=outer, inner=inner))
    return shifts, types, cover, caps


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("dataset", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--sites", type=Path, default=Path("output/root/sites/probe_sites.csv"))
    ap.add_argument("--inputs", type=Path, default=Path("data"))
    ap.add_argument("--prepare", action="store_true", help="rebuild the files in --inputs first")
    ap.add_argument("--work", type=Path, default=Path("work"))
    args = ap.parse_args()
    data = json.loads(args.dataset.read_bytes())
    if args.prepare:
        prepare(data, Cache(args.work / "cache"), args.inputs)
    with args.sites.open() as fh:
        site_rows = list(csv.DictReader(fh))
    run(data, args.inputs, site_rows, args.output)

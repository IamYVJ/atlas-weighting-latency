"""Confirmation week, 11-17 January 2027. Implements CONFIRMATION_PLAN.md.

Steps: `users` (before the week), `acquire` (from 19 January 2027), `analyze` (offline).
`trial` checks the live pipeline on a few probes outside the confirmation sample
and prints counts only. Cleaning and attribution are acquire.acquire, unchanged.
"""
import argparse
import csv
import hashlib
import ipaddress
import json
import sys
import tempfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import numpy as np

import acquire as pilot
from acquire import API, BGP, COUNTRIES, WINDOW, Cache, midnight, ping_cell, save, snapshots
from robustness import Panel, median

START = "2027-01-11"
EARLIEST = datetime(2027, 1, 19, tzinfo=timezone.utc)  # cached responses are permanent, so wait for late results
SALT = "atlas-confirm-2027"
CAPS = {"DE": 200, "US": 200, "IN": 60, "BR": 60, "ZA": 60}
PRIMARY = 1004
HYPOTHESES = {"H1": "US", "H2": "DE"}
LEVELS = (0.0125, 0.025)  # Holm over two hypotheses, one-sided family-wise 0.025
REPS, SEED = 2000, 2027
MIN_PROBES, MIN_AS = 20, 10
USERS_DATE = "01/01/2027"
APNIC = "https://stats.labs.apnic.net/cgi-bin/aspop?c={}&d={}&f=j"
LETTERS = {1009: "A", 1010: "B", 1011: "C", 1012: "D", 1013: "E", 1004: "F",
           1015: "H", 1005: "I", 1016: "J", 1001: "K", 1008: "L", 1006: "M"}
TARGETS = {1009: "198.41.0.4", 1010: "170.247.170.2", 1011: "192.33.4.12", 1012: "199.7.91.13",
           1013: "192.203.230.10", 1004: "192.5.5.241", 1015: "198.97.190.53", 1005: "192.36.148.17",
           1016: "192.58.128.30", 1001: "193.0.14.129", 1008: "199.7.83.42", 1006: "202.12.27.33"}


# ---------------------------------------------------------------- acquisition

def sampler(salt=SALT, caps=CAPS):
    """acquire.cohort with this plan's hash salt and per-country caps."""
    def cohort(first, cap=caps):
        out = {}
        for c in COUNTRIES:
            pool = [p["id"] for p in first.values() if p.get("country_code") == c
                    and p.get("status") == 1 and p.get("is_anchor") is False and p.get("asn_v4")]
            ranked = sorted(pool, key=lambda p: hashlib.sha256(f"{salt}/{p}".encode()).digest())
            out[c] = ranked[:cap[c]] if cap else ranked
        return out
    return cohort


def warm(cache, days, hours, cohort, workers=4):
    """Fill the cache concurrently. pilot.acquire then replays it, so a miss here costs time only."""
    hist = snapshots(cache, days)
    jobs = []
    for c, probes in cohort(hist[0]).items():
        for i, d in enumerate(days):
            eligible = {}
            for p in probes:
                original, now = hist[0][p], hist[i].get(p, {})
                if now.get("country_code") == c and now.get("asn_v4") == original["asn_v4"] and now.get("is_anchor") is False:
                    eligible[p] = original["asn_v4"]
            if eligible:
                jobs += [(eligible, mid, midnight(d) + 3600 * h) for h in hours for mid in TARGETS]

    def pings(job):
        eligible, mid, ts = job
        records = cache.get(f"{API}measurements/{mid}/results/", start=ts, stop=ts + WINDOW,
                            probe_ids=",".join(map(str, eligible)))
        found = set()
        for bursts in ping_cell(records, eligible, mid, TARGETS[mid], ts)[0].values():
            sources = {b[0] for b in bursts}
            if len(sources) == 1:
                try:
                    if ipaddress.IPv4Address(source := sources.pop()).is_global:
                        found.add((source, ts))
                except (ValueError, TypeError):
                    pass
        return found

    def progress(label, results, total):
        for n, r in enumerate(results, 1):
            if n % 200 == 0 or n == total:
                print(f"{label} {n}/{total}", file=sys.stderr, flush=True)
            yield r

    with ThreadPoolExecutor(workers) as pool:
        lookups = sorted(set().union(*progress("ping requests", pool.map(pings, jobs), len(jobs))))
        for _ in progress("BGP lookups", pool.map(
                lambda k: cache.get(BGP, resource=k[0], timestamp=k[1], unix_timestamps="true") and None,
                lookups), len(lookups)):
            pass


def check_targets():
    """Uses a new cache each time: the working cache would replay the answers saved by an earlier run."""
    with tempfile.TemporaryDirectory() as tmp:
        fresh = Cache(Path(tmp))
        for mid, ip in TARGETS.items():
            if fresh.get(f"{API}measurements/{mid}/").get("target_ip") != ip:
                raise ValueError(f"Measurement {mid} no longer targets {ip}: record a deviation before continuing")


def collect(cache, folder, start, cohort, days=None, hours=pilot.HOURS, fast=True):
    days = days or pilot.dates(start)
    if fast:
        check_targets()
        warm(cache, days, hours, cohort)
    with patch.object(pilot, "ROOTS", TARGETS), patch.object(pilot, "cohort", cohort), \
            patch.object(pilot, "dates", lambda _: days), patch.object(pilot, "HOURS", hours):
        data = pilot.acquire(cache, folder, start, "root", 0)
    return {**data, "panel": "confirm"}


def fetch_users(folder, day):
    """Save the APNIC estimates. Not cached: an early request may be answered with another date."""
    with tempfile.TemporaryDirectory() as tmp:
        payloads = {c: Cache(Path(tmp)).get(APNIC.format(c, day)) for c in COUNTRIES}
    for c, payload in payloads.items():
        if payload.get("Date") != day or not any(r["CC"] == c for r in payload["Data"]):
            raise ValueError(f"APNIC has no {c} estimates for {day}: returned {payload.get('Date')}")
    for c, payload in payloads.items():
        save(folder / f"apnic_{c}.json", payload)


def load_users(folder, c, day):
    payload = json.loads((folder / f"apnic_{c}.json").read_bytes())
    if payload["Date"] != day:
        raise ValueError(f"{c}: expected APNIC estimates for {day}, found {payload['Date']}")
    return {r["AS"]: float(r["Percent of CC Pop"]) for r in payload["Data"] if r["CC"] == c}


# ------------------------------------------------------------------- analysis

def compare(values, labels, u, reps=REPS, seed=SEED):
    """Three medians, their paired differences and intervals, and the one-sided p for U-A."""
    q = Panel(values, labels, u)
    one, drawn = np.ones((1, len(q.x)), dtype=int), q.counts(reps, np.random.default_rng(seed))
    row = dict(users_covered_pct=float(q.u.sum()))
    has_users = bool(q.u.any())
    row["effective_ases"] = float(q.u.sum() ** 2 / (q.u ** 2).sum()) if has_users else 0.0
    schemes = ("probe", "as") + (("user",) if has_users else ())
    for s in schemes:
        row[f"{s}_ms"] = float(median(q.x, q.weights(one, s))[0])
    kept = drawn[q.weights(drawn, "user").sum(axis=1) > 0] if has_users else drawn
    row["draws_kept"] = len(kept)
    for name, alt, ref in (("A-P", "as", "probe"), ("U-P", "user", "probe"), ("U-A", "user", "as")):
        if alt not in schemes:
            continue
        c = kept if alt == "user" else drawn
        d = median(q.x, q.weights(c, alt)) - median(q.x, q.weights(c, ref))
        row[name] = row[f"{alt}_ms"] - row[f"{ref}_ms"]
        row[f"{name}_low"], row[f"{name}_high"] = map(float, np.percentile(d, [2.5, 97.5]))
        if name == "U-A":
            row["U-A_p_one_sided"] = float(np.mean(d <= 0))
    return row


def decide(pvalues):
    """Holm step-down. An untested hypothesis (None) stays in the family and is never confirmed."""
    order = sorted(pvalues, key=lambda h: (pvalues[h] is None, pvalues[h] or 0.0, h))
    out, going = {}, True
    for level, h in zip(LEVELS, order):
        p = pvalues[h]
        going = going and p is not None and p <= level
        out[h] = dict(country=HYPOTHESES[h], p_one_sided=p, level=level,
                      decision="not tested" if p is None else "confirmed" if going else "not confirmed")
    return dict(sorted(out.items()))


def summaries(data):
    """{(country, target): {probe: median RTT}} for probes with every cell of that target, and {probe: ASN}."""
    need = len(pilot.dates(data["start"])) * len(pilot.HOURS)
    cells, asn = defaultdict(dict), {}
    for c, p, a, mid, ts, v in data["cells"]:
        if ts in cells[c, mid, p] or asn.setdefault(p, a) != a:
            raise ValueError("Duplicated cell or unstable ASN")
        cells[c, mid, p][ts] = v
    out = {(c, mid): {} for c in COUNTRIES for mid in LETTERS}
    for (c, mid, p), v in cells.items():
        if len(v) == need:
            out[c, mid][p] = float(np.median(list(v.values())))
    return out, asn


def analyze(data, user_shares, out, exclude=None, reps=REPS):
    """exclude: {label: probe IDs} for sensitivity rows on the primary target."""
    out.mkdir(parents=True, exist_ok=True)
    rtt, asn = summaries(data)
    rows, checks, pvalues = [], [], {}

    def row(c, mid, ids):
        ases = {asn[p] for p in ids}
        base = dict(country=c, letter=LETTERS[mid], msm=mid, selected=len(data["selected"][c]), complete=len(ids),
                    ases=len(ases), eligible=len(ids) >= MIN_PROBES and len(ases) >= MIN_AS)
        if len(ases) > 1:
            base |= compare([rtt[c, mid][p] for p in ids], [asn[p] for p in ids], user_shares[c], reps)
        return base

    for c in COUNTRIES:
        for mid in LETTERS:
            rows.append(row(c, mid, sorted(rtt[c, mid])))
    primary = {r["country"]: r for r in rows if r["msm"] == PRIMARY}
    for h, c in HYPOTHESES.items():
        r = primary[c]
        pvalues[h] = r.get("U-A_p_one_sided") if r["eligible"] else None
        ids = sorted(rtt[c, PRIMARY])
        for label, drop in (exclude or {}).items():
            checks.append(dict(check=label, **row(c, PRIMARY, [p for p in ids if p not in drop])))
        for a in sorted({asn[p] for p in ids}):
            if user_shares[c].get(a, 0) > 0:
                checks.append(dict(check=f"without AS{a}", **row(c, PRIMARY, [p for p in ids if asn[p] != a])))
    counts = {c: sum(r.get("U-A", 0) > 0 for r in rows if r["country"] == c and r["eligible"]) for c in COUNTRIES}
    result = dict(hypotheses=decide(pvalues), letters_with_positive_U_minus_A=counts,
                  letters_eligible={c: sum(r["eligible"] for r in rows if r["country"] == c) for c in COUNTRIES},
                  reps=reps, seed=SEED, frame_sizes=data["frame_sizes"], audit=data["audit"])
    for name, table in (("estimates", rows), ("sensitivity", checks)):
        with (out / f"{name}.csv").open("w", newline="") as fh:
            w = csv.DictWriter(fh, list(dict.fromkeys(k for r in table for k in r)) or ["check"])
            w.writeheader()
            w.writerows(table)
    save(out / "decision.json", result)
    return rows, checks, result


# ----------------------------------------------------------------------- CLI

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("step", choices=["users", "acquire", "analyze", "trial"])
    ap.add_argument("--work", type=Path, default=Path("work"))
    ap.add_argument("--inputs", type=Path, default=Path("data/confirm"))
    ap.add_argument("--output", type=Path, default=Path("output/confirm"))
    ap.add_argument("--users-date", default=USERS_DATE, help="only for the fallback stated in the plan")
    ap.add_argument("--trial-day", default="2026-12-15")
    args = ap.parse_args()
    dataset = args.work / START / "confirm" / "dataset.json"
    cache = Cache(args.work / "cache")
    if args.step == "users":
        fetch_users(args.inputs, args.users_date)
    elif args.step == "acquire":
        if datetime.now(timezone.utc) < EARLIEST:
            raise SystemExit(f"The week is not complete. Run from {EARLIEST:%d %B %Y} UTC.")
        save(dataset, collect(cache, dataset.parent, START, sampler()))
    elif args.step == "analyze":
        exclude = {"without pilot probes": {p for v in json.loads(
            (args.work / "2025-12-01/root/dataset.json").read_bytes())["selected"].values() for p in v}}
        flagged = args.inputs / "flagged_probes.json"
        if flagged.exists():
            exclude["without flagged locations"] = set(json.loads(flagged.read_bytes()))
        shares = {c: load_users(args.inputs, c, args.users_date) for c in COUNTRIES}
        result = analyze(json.loads(dataset.read_bytes()), shares, args.output, exclude)[2]
        print(json.dumps(result, indent=2))
    else:
        days = pilot.dates(args.trial_day)[:1]
        real = sampler()
        first = snapshots(cache, days)[0]
        reserved = {p for v in real(first).values() for p in v}
        spare = sampler("trial", {c: 3 for c in COUNTRIES})

        def cohort(snapshot, cap={c: 3 for c in COUNTRIES}):
            return spare({k: v for k, v in snapshot.items() if k not in reserved}, cap)
        data = collect(cache, args.work / "trial", args.trial_day, cohort, days, (0,))
        seen = {(c, p, m) for c, p, _, m, _, _ in data["cells"]}
        print(json.dumps(dict(cells=len(seen), possible=sum(map(len, data["selected"].values())) * len(TARGETS),
                              audit=data["audit"], frame_sizes=data["frame_sizes"]), indent=2))


if __name__ == "__main__":
    main()

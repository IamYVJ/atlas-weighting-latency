"""EXPLORATORY: can a daily prefix-to-AS file replace per-cell RIPEstat lookups? (ROBUSTNESS_PLAN.md item 20)

Replays every root-panel cell from the raw cache (needs work/cache) and compares the
RIPEstat origin decision with one from CAIDA RouteViews prefix2as for the same UTC day.
Writes only aggregate counts, no addresses.
"""
import argparse
import gzip
import ipaddress
import json
from collections import Counter
from pathlib import Path

from acquire import (API, BGP, COUNTRIES, HOURS, ROOTS, WINDOW, Cache, dated_routes, dates, midnight,
                     origin_status, ping_cell, save, snapshots)

FILES = {"2025-12-01": "routeviews-rv2-20251201-1600", "2025-12-02": "routeviews-rv2-20251202-0400",
         "2025-12-03": "routeviews-rv2-20251203-1200", "2025-12-04": "routeviews-rv2-20251204-1000",
         "2025-12-05": "routeviews-rv2-20251205-1200", "2025-12-06": "routeviews-rv2-20251206-1200",
         "2025-12-07": "routeviews-rv2-20251207-1200"}


def load(path):
    table = {}
    with gzip.open(path, "rt") as fh:
        for line in fh:
            net, length, origin = line.split()
            table[(int(ipaddress.IPv4Address(net)), int(length))] = origin
    return table


def pfx2as_status(table, ip, asn):
    value = int(ipaddress.IPv4Address(ip))
    for length in range(32, -1, -1):
        mask = (0xFFFFFFFF << (32 - length)) & 0xFFFFFFFF if length else 0
        origin = table.get((value & mask, length))
        if origin is None:
            continue
        parts = set(origin.replace(",", "_").split("_"))
        if len(parts) != 1:
            return "ambiguous_origin"
        return "valid" if parts == {str(asn)} else "asn_mismatch"
    return "no_route"


def run(data, cache, tables, out):
    days = dates(data["start"])
    hist = snapshots(cache, days)
    pairs = Counter()
    for c, probes in data["selected"].items():
        for i, d in enumerate(days):
            table = load(tables / f"{FILES[d.isoformat()]}.pfx2as.gz")
            eligible = {p: hist[0][p]["asn_v4"] for p in probes
                        if (q := hist[i].get(p, {})).get("country_code") == c
                        and q.get("asn_v4") == hist[0][p]["asn_v4"] and q.get("is_anchor") is False}
            for h in HOURS:
                ts = midnight(d) + h * 3600
                for mid, target in ROOTS.items():
                    records = cache.get(f"{API}measurements/{mid}/results/", start=ts, stop=ts + WINDOW,
                                        probe_ids=",".join(map(str, eligible)))
                    for p, bursts in ping_cell(records, eligible, mid, target, ts)[0].items():
                        sources = {b[0] for b in bursts}
                        if len(sources) != 1:
                            continue
                        source = sources.pop()
                        try:
                            if not ipaddress.IPv4Address(source).is_global:
                                continue
                        except (ValueError, TypeError):
                            continue
                        routes, _ = dated_routes(cache.get(BGP, resource=source, timestamp=ts,
                                                           unix_timestamps="true"), ts)
                        pairs[origin_status(source, eligible[p], routes), pfx2as_status(table, source, eligible[p])] += 1
    total = sum(pairs.values())
    agree_valid = sum(n for (a, b), n in pairs.items() if (a == "valid") == (b == "valid"))
    result = {"cells": total, "agree_on_valid": agree_valid, "agreement": agree_valid / total,
              "ripestat_valid": sum(n for (a, _), n in pairs.items() if a == "valid"),
              "pfx2as_valid": sum(n for (_, b), n in pairs.items() if b == "valid"),
              "pairs": {f"ripestat={a} | pfx2as={b}": n for (a, b), n in sorted(pairs.items())}}
    save(out, result)
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("dataset", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--tables", type=Path, default=Path("work/pfx2as"))
    ap.add_argument("--work", type=Path, default=Path("work"))
    args = ap.parse_args()
    print(json.dumps(run(json.loads(args.dataset.read_bytes()), Cache(args.work / "cache"), args.tables, args.output), indent=2))

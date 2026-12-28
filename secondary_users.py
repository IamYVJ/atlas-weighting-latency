"""EXPLORATORY (post hoc): sensitivity of the user-weighted estimates (ROBUSTNESS_PLAN.md item 18).

(a) log-normal noise on APNIC user shares, (b) APNIC estimates from other dates,
(c) network type from PeeringDB. Runs offline from data/; --prepare fetches inputs.
The PeeringDB file is not redistributed: without it, (c) is skipped.
"""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from acquire import COUNTRIES, Cache, save
from robustness import ACCESS, TARGETS, Panel, median, shift, users

APNIC_AT = "https://stats.labs.apnic.net/cgi-bin/aspop?c={}&d={}&f=j"
OTHER_DATES = {"20251101": "01/11/2025", "20260101": "01/01/2026"}
PEERINGDB = "https://www.peeringdb.com/api/net"
SIGMA = np.log(1.2)


def panel_cells(data):
    cells, asn = defaultdict(lambda: defaultdict(list)), {}
    for c, p, a, mid, ts, v in data["cells"]:
        cells[c, p][mid].append(v)
        asn[c, p] = a
    complete = {c: [p for p in data["selected"][c] if all(len(cells[c, p][m]) == 28 for m in TARGETS)]
                for c in COUNTRIES}
    return cells, asn, complete


def prepare(data, cache, inputs):
    _, asn, complete = panel_cells(data)
    for tag, day in OTHER_DATES.items():
        for c in COUNTRIES:
            payload = cache.get(APNIC_AT.format(c, day))
            if payload["Date"] != day:
                raise ValueError(f"APNIC returned {payload['Date']} for {day}")
            save(inputs / f"apnic_{c}_{tag}.json", payload)
    ases = sorted({asn[c, p] for c in COUNTRIES for p in complete[c]})
    rows = cache.get(PEERINGDB, asn__in=",".join(map(str, ases)), fields="asn,info_type,info_types")["data"]
    save(inputs / "peeringdb_types.json", {str(r["asn"]): {"info_types": r.get("info_types") or
                                                         ([r["info_type"]] if r.get("info_type") else [])}
                                           for r in rows})


def users_at(inputs, country, tag):
    payload = json.loads((inputs / f"apnic_{country}_{tag}.json").read_bytes())
    return {r["AS"]: float(r["Percent of CC Pop"]) for r in payload["Data"] if r["CC"] == country}


def points(q):
    one = np.ones((1, len(q.x)))
    p, a, u = (median(q.x, q.weights(one, s))[0] for s in ("probe", "as", "user"))
    return p, a, u


def run(data, inputs, out, draws=1000, reps=1500, seed=4729):
    out.mkdir(parents=True, exist_ok=True)
    cells, asn, complete = panel_cells(data)
    source = inputs / "peeringdb_types.json"
    pdb = json.loads(source.read_bytes()) if source.exists() else None
    if pdb is None:
        print(f"{source} not found: skipping the PeeringDB check. Run with --prepare to download it.")
    noise, dated, types = [], [], []
    for i, c in enumerate(COUNTRIES):
        u = users(inputs, c)
        ids = complete[c]
        for mid, svc in TARGETS.items():
            x, g = [np.median(cells[c, p][mid]) for p in ids], [asn[c, p] for p in ids]
            q = Panel(x, g, u)
            p0, a0, u0 = points(q)
            rng = np.random.default_rng(seed + i)
            base_u = q.u.copy()
            up, ua = [], []
            for _ in range(draws):
                q.u = base_u * np.exp(rng.normal(0, SIGMA, len(base_u)))
                _, _, uu = points(q)
                up.append(uu - p0)
                ua.append(uu - a0)
            q.u = base_u
            up, ua = np.array(up), np.array(ua)
            for name, d, ref in (("U-P", up, u0 - p0), ("U-A", ua, u0 - a0)):
                noise.append(dict(country=c, service=svc, contrast=name, point=ref,
                                  same_sign_share=float(np.mean(np.sign(d) == np.sign(ref))) if ref else None,
                                  low=float(np.percentile(d, 2.5)), high=float(np.percentile(d, 97.5))))
            for tag in OTHER_DATES:
                qd = Panel(x, g, users_at(inputs, c, tag))
                for scheme, ref in (("user", "probe"), ("user", "as")):
                    r = shift(qd, scheme, reps, seed + i, reference=ref)
                    dated.append(dict(apnic=tag, country=c, service=svc, contrast=f"U-{ref[0].upper()}",
                                      delta=r["delta"], low=r["low"], high=r["high"]))
            if pdb is None:
                continue
            acc = [p for p in ids if "Cable/DSL/ISP" in pdb.get(str(asn[c, p]), {}).get("info_types", [])]
            r = shift(Panel([np.median(cells[c, p][mid]) for p in acc], [asn[c, p] for p in acc]), "as", reps, seed + i) \
                if len({asn[c, p] for p in acc}) > 1 else {}
            ases = {asn[c, p] for p in ids}
            apnic_access = {a for a in ases if u.get(a, 0) >= ACCESS}
            pdb_access = {a for a in ases if "Cable/DSL/ISP" in pdb.get(str(a), {}).get("info_types", [])}
            types.append(dict(country=c, service=svc, ases=len(ases), in_peeringdb=sum(str(a) in pdb for a in ases),
                              apnic_access=len(apnic_access), peeringdb_access=len(pdb_access),
                              both=len(apnic_access & pdb_access),
                              apnic_only=";".join(map(str, sorted(apnic_access - pdb_access))),
                              peeringdb_only=";".join(map(str, sorted(pdb_access - apnic_access))),
                              access_probes=len(acc), as_minus_probe=r.get("delta"), low=r.get("low"), high=r.get("high")))
    for name, rows in (("user_noise", noise), ("user_dates", dated), ("peeringdb_types", types)):
        if not rows:
            continue
        with (out / f"{name}.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, list(rows[0]))
            w.writeheader()
            w.writerows(rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("dataset", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--inputs", type=Path, default=Path("data"))
    ap.add_argument("--prepare", action="store_true")
    ap.add_argument("--work", type=Path, default=Path("work"))
    args = ap.parse_args()
    data = json.loads(args.dataset.read_bytes())
    if args.prepare:
        prepare(data, Cache(args.work / "cache"), args.inputs)
    run(data, args.inputs, args.output)

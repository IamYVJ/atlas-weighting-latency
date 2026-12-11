"""EXPLORATORY, chosen after seeing the primary results.

Which anycast site did each cohort probe reach? Uses Atlas built-in DNS
measurements 10301 (K-root) and 10304 (F-root), CHAOS TXT hostname.bind every
240 s, in the same 15-minute windows as the ping panel. For each probe and
service, the modal site across the week is compared with the probe's ping
summary, by multi-probe versus single-probe AS, on the complete ping panel.
"""
import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from acquire import API, COUNTRIES, HOURS, WINDOW, Cache, dates, midnight, save

CHAOS = {1001: 10301, 1004: 10304}


def site(name, ping_mid):
    """Map a hostname.bind answer to a site label."""
    name = name.strip().lower()
    if ping_mid == 1001:
        m = re.search(r"\.([a-z]{2}-[a-z0-9]+)\.k\.ripe\.net$", name)
        return m.group(1) if m else "non-root:" + name
    m = re.match(r"^([a-z]{3})\d*[a-z]?\.(cf\.)?f\.root-servers\.org$", name)
    if not m:
        return "non-root:" + name
    return m.group(1) + ("/cf" if m.group(2) else "/isc")


def download(cache, data):
    """Return {(country, probe, ping_mid): Counter(site)} over all windows."""
    sites = defaultdict(Counter)
    audit = Counter()
    for c in COUNTRIES:
        probes = data["selected"][c]
        for d in dates(data["start"]):
            for h in HOURS:
                ts = midnight(d) + h * 3600
                for ping_mid, dns_mid in CHAOS.items():
                    records = cache.get(f"{API}measurements/{dns_mid}/results/", start=ts, stop=ts + WINDOW,
                                        probe_ids=",".join(map(str, probes)))
                    for r in records:
                        if r.get("prb_id") not in probes or not ts <= r.get("timestamp", -1) < ts + WINDOW:
                            audit["outside_request"] += 1
                            continue
                        answers = (r.get("result") or {}).get("answers") or []
                        names = [x for a in answers if a.get("TYPE") == "TXT" for x in a.get("RDATA", [])]
                        if len(names) != 1:
                            audit["no_single_answer"] += 1
                            continue
                        sites[c, r["prb_id"], ping_mid][site(names[0], ping_mid)] += 1
                        audit["answers"] += 1
    return sites, audit


def analyse(data, sites, out):
    cells, asn = defaultdict(lambda: defaultdict(list)), {}
    for c, p, a, mid, ts, v in data["cells"]:
        cells[c, p][mid].append(v)
        asn[c, p] = a
    probe_rows, group_rows = [], []
    for c in COUNTRIES:
        complete = [p for p in data["selected"][c] if all(len(cells[c, p][m]) == 28 for m in CHAOS)]
        size = Counter(asn[c, p] for p in complete)
        for mid in CHAOS:
            for p in complete:
                seen = sites.get((c, p, mid), Counter())
                modal, n = seen.most_common(1)[0] if seen else ("unknown", 0)
                probe_rows.append(dict(country=c, target=mid, probe=p, asn=asn[c, p],
                                       multi_probe_as=size[asn[c, p]] > 1, rtt=float(np.median(cells[c, p][mid])),
                                       modal_site=modal, modal_share=n / sum(seen.values()) if seen else 0,
                                       distinct_sites=len(seen)))
    for (c, mid), rows in _groupby(probe_rows, ("country", "target")).items():
        for label, sel in (("multi", True), ("single", False)):
            g = [r for r in rows if r["multi_probe_as"] is sel]
            top = Counter(r["modal_site"] for r in g).most_common(3)
            group_rows.append(dict(country=c, target=mid, group=label, probes=len(g),
                                   median_rtt=float(np.median([r["rtt"] for r in g])),
                                   distinct_modal_sites=len({r["modal_site"] for r in g}),
                                   top_sites="; ".join(f"{s} ({n})" for s, n in top)))
        # Same-site comparison at each site used by both groups.
        for s in sorted({r["modal_site"] for r in rows}):
            m = [r["rtt"] for r in rows if r["modal_site"] == s and r["multi_probe_as"]]
            o = [r["rtt"] for r in rows if r["modal_site"] == s and not r["multi_probe_as"]]
            if len(m) >= 3 and len(o) >= 3:
                group_rows.append(dict(country=c, target=mid, group=f"same site {s}", probes=len(m) + len(o),
                                       median_rtt=float(np.median(m) - np.median(o)), distinct_modal_sites=1,
                                       top_sites=f"multi n={len(m)} median {np.median(m):.2f}; "
                                                 f"single n={len(o)} median {np.median(o):.2f}"))
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in (("probe_sites.csv", probe_rows), ("site_groups.csv", group_rows)):
        with (out / name).open("w", newline="") as fh:
            w = csv.DictWriter(fh, list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    return probe_rows, group_rows


def _groupby(rows, keys):
    out = defaultdict(list)
    for r in rows:
        out[tuple(r[k] for k in keys)].append(r)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("dataset", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--work", type=Path, default=Path("work"))
    args = ap.parse_args()
    data = json.loads(args.dataset.read_bytes())
    sites, audit = download(Cache(args.work / "cache"), data)
    analyse(data, sites, args.output)
    save(args.output / "README.json", dict(status="EXPLORATORY (post hoc)", chaos_measurements=CHAOS,
                                           audit=dict(audit), note=__doc__.strip()))

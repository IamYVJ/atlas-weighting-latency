"""Historical Atlas pilot. All network operations are public GET requests."""
import argparse
import bz2
import hashlib
import ipaddress
import json
import math
import os
import ssl
import sys
import statistics
import tempfile
import time
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from http.client import IncompleteRead
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

API = "https://atlas.ripe.net/api/v2/"
ARCHIVE = "https://ftp.ripe.net/ripe/atlas/probes/archive/"
BGP = "https://stat.ripe.net/data/bgp-state/data.json"
COUNTRIES = ("IN", "BR", "ZA", "DE", "US")
ROOTS = {1001: "193.0.14.129", 1004: "192.5.5.241"}
HOURS = (0, 6, 12, 18)
WINDOW = 900
CAP = 60


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
    os.replace(f.name, path)


def save(path, obj):
    atomic(path, json.dumps(obj, indent=2, allow_nan=False).encode())


class Cache:
    def __init__(self, directory):
        self.directory = directory

    def get(self, url, **params):
        if params:
            url += "?" + urlencode(params)
        key = hashlib.sha256(url.encode()).hexdigest()
        path = self.directory / key
        receipt = path.with_suffix(".json")
        if receipt.exists() and path.exists():
            data = path.read_bytes()
            if hashlib.sha256(data).hexdigest() != json.loads(receipt.read_text())["sha256"]:
                raise ValueError(f"Cache integrity failure {path}")
        else:
            for attempt in range(6):
                try:
                    with urlopen(Request(url, headers={"User-Agent": "AtlasBiasPilot/1.0"}), timeout=90) as response:
                        data = response.read()
                    result = decode(url, data)
                    break
                except (URLError, ConnectionError, TimeoutError, IncompleteRead, EOFError,
                        json.JSONDecodeError, UnicodeDecodeError) as err:
                    if isinstance(getattr(err, "reason", None), ssl.SSLCertVerificationError):
                        raise
                    if isinstance(err, HTTPError) and err.code not in (429, 500, 502, 503, 504):
                        raise
                    if attempt == 5:
                        raise
                    delay = err.headers.get("Retry-After", "") if isinstance(err, HTTPError) else ""
                    seconds = int(delay) if delay.isdigit() else 2 ** (attempt + 1)
                    endpoint = urlsplit(url)
                    print(f"{endpoint.netloc}{endpoint.path}: {type(err).__name__}. "
                          f"Retry {attempt+1}/5 in {seconds}s.", file=sys.stderr, flush=True)
                    time.sleep(seconds)
            atomic(path, data)
            save(receipt, {"url": url, "sha256": hashlib.sha256(data).hexdigest(),
                           "retrieved_utc": datetime.now(timezone.utc).isoformat()})
            time.sleep(0.15)
            return result
        return decode(url, data)


def decode(url, data):
    return json.loads(bz2.decompress(data) if url.endswith(".bz2") else data)


def dates(start):
    return [date.fromisoformat(start) + timedelta(days=i) for i in range(7)]


def epoch(value):
    if isinstance(value, (int, float)) or str(value).isdigit():
        return int(value)
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return int(stamp.timestamp())


def midnight(d):
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())


def anchor_candidates(cache, start, pages):
    """Bounded metadata-only screen in registry order. Keep stopped records."""
    url = API + "anchor-measurements/?" + urlencode({"include": "measurement,target", "page_size": 100})
    rows = []
    for _ in range(pages):
        page = cache.get(url)
        for link in page["results"]:
            m, a = link["measurement"], link["target"]
            if isinstance(m, str):
                m = cache.get(m)
            if isinstance(a, str):
                a = cache.get(a)
            if m.get("type") != "ping" or m.get("af") != 4:
                continue
            end = midnight(start) + 7 * 86400
            if epoch(m["start_time"]) > midnight(start) or (m.get("stop_time") and epoch(m["stop_time"]) < end):
                continue
            ip = a.get("ip_v4")
            if not ip or ip not in (m.get("target_ip"), m.get("target")):
                continue
            if a.get("date_live") and date.fromisoformat(a["date_live"][:10]) > start:
                continue
            rows.append({"id": m["id"], "anchor": a["id"], "ip": ip, "mesh": link["is_mesh"],
                         "country": a.get("country"), "name": a.get("fqdn")})
        url = page["next"]
        if not url:
            break
    return rows


def snapshots(cache, days):
    out = []
    for d in days:
        payload = cache.get(ARCHIVE + d.strftime("%Y/%m/%Y%m%d.json.bz2"))
        out.append({p["id"]: p for p in payload["objects"]})
    return out


def cohort(first, cap=CAP):
    chosen = {}
    for c in COUNTRIES:
        pool = [p["id"] for p in first.values() if p.get("country_code") == c
                and p.get("status") == 1 and p.get("is_anchor") is False and p.get("asn_v4")]
        ranked = sorted(pool, key=lambda p: hashlib.sha256(f"atlas-pilot-1/{p}".encode()).digest())
        chosen[c] = ranked[:cap]
    return chosen


def dated_routes(payload, ts):
    """Return routes and provenance. Require a dated response or a dated API echo."""
    body = payload.get("data")
    if payload.get("status") != "ok" or not isinstance(body, dict) or not isinstance(body.get("bgp_state"), list):
        raise ValueError("RIPEstat did not return a successful BGP state response")
    times = [body[k] for k in ("query_time", "timestamp", "query_starttime", "query_endtime")
             if body.get(k) is not None]
    evidence = "bgp_snapshot_time" if times else "bgp_request_echo_only"
    params = payload.get("query_parameters") or {}
    echo = params.get("timestamp")
    if echo is not None:
        times.extend(echo if isinstance(echo, list) else [echo])
    if not times:
        raise ValueError(f"RIPEstat returned no verifiable snapshot time for {ts}. "
                         f"Data keys: {sorted(body)}. Parameter keys: {sorted(params)}.")
    if any(epoch(t) != ts for t in times):
        raise ValueError(f"RIPEstat timestamp mismatch: expected {ts}, received {times}")
    return body["bgp_state"], evidence


def origin_status(ip, asn, routes):
    """Use the longest covering route. Treat ambiguous paths as unvalidated."""
    address = ipaddress.IPv4Address(ip)
    best, origins = -1, set()
    for row in routes:
        net = ipaddress.ip_network(row["target_prefix"])
        if address not in net or net.prefixlen < best:
            continue
        if net.prefixlen > best:
            best, origins = net.prefixlen, set()
        path = row.get("path") or []
        origin = str(path[-1]) if path else "?"
        origins.add(int(origin) if origin.isdigit() else None)
    if not origins:
        return "no_route"
    if len(origins) != 1 or None in origins:
        return "ambiguous_origin"
    return "valid" if origins == {asn} else "asn_mismatch"


def ping_cell(records, probes, mid, ip, ts):
    """Reduce bursts within a specific 15-minute window. Reject conflicting duplicates."""
    seen, audit = {}, Counter()
    for r in records:
        pid, stamp = r.get("prb_id"), r.get("timestamp")
        if (pid not in probes or r.get("msm_id") != mid or r.get("type") != "ping"
                or r.get("af") != 4 or not isinstance(stamp, int) or not ts <= stamp < ts + WINDOW):
            audit["outside_request"] += 1
            continue
        if r.get("dst_addr") != ip:
            audit["destination_other_or_missing"] += 1
            continue
        packets = [v for packet in r.get("result", []) if isinstance(packet, dict)
                   and type(v := packet.get("rtt")) in (int, float) and math.isfinite(v) and v > 0]
        val = (r.get("from"), statistics.median(packets) if packets else None)
        key = (pid, stamp)
        if key in seen:
            audit["duplicate"] += 1
            if seen[key] != val:
                seen[key] = None
        else:
            seen[key] = val
    by_probe = defaultdict(list)
    for (pid, _), val in seen.items():
        if val is None or val[1] is None:
            audit["conflict_or_no_reply"] += 1
        else:
            by_probe[pid].append(val)
    return by_probe, audit


def acquire(cache, directory, start, panel, pages):
    days = dates(start)
    targets = ROOTS.copy()
    if panel == "anchor":
        rows = anchor_candidates(cache, days[0], pages)
        save(directory / "anchor_candidates.json", rows)
        targets = {}
        for row in sorted(rows, key=lambda r: r["id"]):
            if row["mesh"] is False and row["ip"] not in targets.values():
                targets[row["id"]] = row["ip"]
            if len(targets) == 2:
                break
        if len(targets) < 2:
            raise ValueError("Anchor screen found fewer than two distinct non-mesh targets. See candidate file.")
    for mid in targets:
        m = cache.get(f"{API}measurements/{mid}/")
        if m["id"] != mid or m["af"] != 4 or m["type"] != "ping":
            raise ValueError(f"Measurement metadata mismatch for {mid}")
    hist = snapshots(cache, days)
    selected = cohort(hist[0])
    cells, audits, validations = [], Counter(), {}
    for c, probes in selected.items():
        for i, d in enumerate(days):
            print(f"{panel} | {c} | {d} UTC", file=sys.stderr, flush=True)
            eligible = {}
            for p in probes:
                original, now = hist[0][p], hist[i].get(p, {})
                if now.get("country_code") == c and now.get("asn_v4") == original["asn_v4"] and now.get("is_anchor") is False:
                    eligible[p] = original["asn_v4"]
                else:
                    audits["unstable_or_missing_probe_day"] += 1
            if not eligible:
                continue
            for h in HOURS:
                ts = midnight(d) + h * 3600
                for mid, target in targets.items():
                    records = cache.get(f"{API}measurements/{mid}/results/", start=ts, stop=ts+WINDOW,
                                        probe_ids=",".join(map(str, eligible)))
                    groups, audit = ping_cell(records, eligible, mid, target, ts)
                    audits.update(audit)
                    for p, bursts in groups.items():
                        sources = {b[0] for b in bursts}
                        if len(sources) != 1:
                            audits["source_changed_in_cell"] += 1
                            continue
                        source = sources.pop()
                        try:
                            address = ipaddress.IPv4Address(source)
                            if not address.is_global:
                                raise ValueError
                        except (ValueError, TypeError):
                            audits["no_public_source"] += 1
                            continue
                        key = (source, eligible[p], ts)
                        if key not in validations:
                            bgp = cache.get(BGP, resource=source, timestamp=ts, unix_timestamps="true")
                            routes, evidence = dated_routes(bgp, ts)
                            audits[evidence] += 1
                            validations[key] = origin_status(source, eligible[p], routes)
                        status = validations[key]
                        audits[status] += 1
                        if status == "valid":
                            cells.append([c, p, eligible[p], mid, ts, statistics.median(b[1] for b in bursts)])
    return {"source": "historical", "start": start, "panel": panel, "targets": targets,
            "frame_sizes": {c: len(v) for c,v in cohort(hist[0], None).items()},
            "selected": selected, "cells": cells, "audit": dict(audits)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", default="2025-12-01")
    parser.add_argument("--panel", choices=["root", "anchor"], default="root")
    parser.add_argument("--discover", action="store_true")
    parser.add_argument("--pages", type=int, default=10)
    parser.add_argument("--work", type=Path, default=Path("work"))
    args = parser.parse_args()
    cache = Cache(args.work / "cache")
    folder = args.work / args.start / args.panel
    if args.discover:
        save(folder / "anchor_candidates.json", anchor_candidates(cache, dates(args.start)[0], args.pages))
    else:
        save(folder / "dataset.json", acquire(cache, folder, args.start, args.panel, args.pages))

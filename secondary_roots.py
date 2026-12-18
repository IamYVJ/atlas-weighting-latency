"""EXPLORATORY (post hoc): the primary pipeline applied to ten more root letters.

Item 17 of ROBUSTNESS_PLAN.md. Reuses acquire.acquire unchanged, substituting
the target list, so cleaning, cohort and dated BGP attribution are identical.
"""
import argparse
from pathlib import Path

import acquire

LETTERS = {1009: "A", 1010: "B", 1011: "C", 1012: "D", 1013: "E",
           1015: "H", 1005: "I", 1016: "J", 1008: "L", 1006: "M"}


def targets(cache):
    out = {}
    for mid in LETTERS:
        m = cache.get(f"{acquire.API}measurements/{mid}/")
        if m["id"] != mid or m["af"] != 4 or m["type"] != "ping" or not m.get("target_ip"):
            raise ValueError(f"Measurement metadata mismatch for {mid}")
        out[mid] = m["target_ip"]
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--start", default="2025-12-01")
    ap.add_argument("--work", type=Path, default=Path("work"))
    args = ap.parse_args()
    cache = acquire.Cache(args.work / "cache")
    acquire.ROOTS = targets(cache)
    folder = args.work / args.start / "roots12"
    data = acquire.acquire(cache, folder, args.start, "root", 10)
    data["panel"] = "roots12"
    data["letters"] = {str(k): v for k, v in LETTERS.items()}
    acquire.save(folder / "dataset.json", data)

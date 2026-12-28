import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

import acquire as pilot
import confirm
from acquire import COUNTRIES, dates, midnight
from confirm import LETTERS, TARGETS, analyze, collect, compare, decide, load_users, sampler
from robustness import Panel, shift
from test_pipeline import Fixture


def dataset(rtts):
    """rtts: {country: [(asn, rtt), ...]}; every probe complete for every letter."""
    stamps = [midnight(d) + 3600 * h for d in dates(confirm.START) for h in pilot.HOURS]
    cells, selected = [], {}
    for i, c in enumerate(COUNTRIES):
        selected[c] = [1000 * i + j for j in range(len(rtts[c]))]
        cells += [[c, p, a, m, ts, v] for p, (a, v) in zip(selected[c], rtts[c]) for m in LETTERS for ts in stamps]
    return dict(start=confirm.START, selected=selected, cells=cells, frame_sizes={}, audit={})


class ConfirmTests(unittest.TestCase):
    def test_targets_match_the_pilot(self):
        self.assertEqual({m: TARGETS[m] for m in pilot.ROOTS}, pilot.ROOTS)
        ten = json.loads(Path("work/2025-12-01/roots12/dataset.json").read_bytes())
        self.assertEqual({m: TARGETS[m] for m in TARGETS if m not in pilot.ROOTS},
                         {int(k): v for k, v in ten["targets"].items()})
        self.assertEqual({k: v for k, v in LETTERS.items() if k not in pilot.ROOTS},
                         {int(k): v for k, v in ten["letters"].items()})

    def test_sample_caps_salt_and_full_frame(self):
        first = {i: dict(id=i, country_code=c, status=1, is_anchor=False, asn_v4=1)
                 for n, c in enumerate(COUNTRIES) for i in range(n * 1000, n * 1000 + 300)}
        chosen = sampler()(first)
        self.assertEqual({c: len(v) for c, v in chosen.items()}, confirm.CAPS)
        self.assertEqual({len(v) for v in sampler()(first, None).values()}, {300})
        self.assertNotEqual(chosen["DE"][:60], pilot.cohort(first)["DE"])

    def test_collect_equals_the_pilot_pipeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(confirm, "TARGETS", pilot.ROOTS):
                got = collect(Fixture(), Path(tmp), "2025-12-01", sampler(), fast=False)
            want = pilot.acquire(Fixture(), Path(tmp), "2025-12-01", "root", 1)
        self.assertEqual(sorted(got["cells"]), sorted(want["cells"]))
        self.assertIsNot(pilot.ROOTS, TARGETS)

    def test_changed_target_is_caught(self):
        class Fresh:
            def __init__(self, folder):
                pass

            def get(self, url):
                mid = int(url.rstrip("/").split("/")[-1])
                return {"target_ip": moved.get(mid, TARGETS[mid])}
        with patch.object(confirm, "Cache", Fresh):
            moved = {}
            confirm.check_targets()
            moved = {1004: "192.0.2.1"}
            with self.assertRaises(ValueError):
                confirm.check_targets()

    def test_warm_requests_everything_acquire_needs(self):
        class Recorder(Fixture):
            def __init__(self):
                self.asked = set()

            def get(self, url, **params):
                self.asked.add((url, tuple(sorted(params.items()))))
                return super().get(url, **params)
        with tempfile.TemporaryDirectory() as tmp, patch.object(confirm, "TARGETS", pilot.ROOTS):
            warmed, plain = Recorder(), Recorder()
            confirm.warm(warmed, dates("2025-12-01"), pilot.HOURS, sampler())
            collect(plain, Path(tmp), "2025-12-01", sampler(), fast=False)
        missing = {u for u, _ in plain.asked - warmed.asked}
        self.assertEqual(missing, {f"{pilot.API}measurements/{m}/" for m in pilot.ROOTS})

    def test_compare_matches_the_pilot_estimator(self):
        rng = np.random.default_rng(1)
        labels = [a for a in range(15) for _ in range(1 + a % 4)]
        values, u = rng.lognormal(2, 1, len(labels)), {a: a + 1.0 for a in range(15)}
        new, old = compare(values, labels, u, 500, 7), shift(Panel(values, labels, u), "user", 500, 7, reference="as")
        self.assertAlmostEqual(new["U-A"], old["delta"])
        self.assertAlmostEqual(new["U-A_low"], old["low"])
        self.assertAlmostEqual(new["U-A_high"], old["high"])
        self.assertAlmostEqual(new["users_covered_pct"], 120)

    def test_holm_order_levels_and_untested(self):
        d = lambda us, de: [v["decision"] for v in decide({"H1": us, "H2": de}).values()]
        self.assertEqual(d(0.0125, 0.025), ["confirmed", "confirmed"])
        self.assertEqual(d(0.02, 0.0), ["confirmed", "confirmed"])
        self.assertEqual(d(0.02, 0.02), ["not confirmed", "not confirmed"])
        self.assertEqual(d(0.0, 0.03), ["confirmed", "not confirmed"])
        self.assertEqual(d(None, 0.02), ["not tested", "not confirmed"])
        self.assertEqual(d(None, 0.01), ["not tested", "confirmed"])
        self.assertEqual(d(None, None), ["not tested", "not tested"])

    def test_known_effect_null_and_coverage(self):
        slow_big = [(a, 50.0 + a) for a in range(3) for _ in range(5)] + [(a, 5.0 + a / 10) for a in range(3, 28)]
        flat = [(a, 10.0) for a in range(25)]
        few = [(a, 10.0 + a) for a in range(5) for _ in range(6)]
        data = dataset({"US": slow_big, "DE": flat, "IN": few, "BR": flat, "ZA": flat})
        shares = {c: {a: 30.0 if a < 3 else 0.1 for a in range(28)} for c in COUNTRIES}
        with tempfile.TemporaryDirectory() as tmp:
            rows, checks, result = analyze(data, shares, Path(tmp), {"drop": set()}, reps=300)
        h = result["hypotheses"]
        self.assertGreater(next(r for r in rows if r["country"] == "US" and r["letter"] == "F")["U-A"], 30)
        self.assertEqual(h["H2"]["decision"], "not confirmed")  # identical medians give p = 1
        self.assertEqual(h["H2"]["p_one_sided"], 1.0)
        self.assertFalse(next(r for r in rows if r["country"] == "IN")["eligible"])
        self.assertEqual({c["check"] for c in checks if c["country"] == "US"},
                         {"drop"} | {f"without AS{a}" for a in range(28)})
        data["selected"]["US"], data["cells"] = [], [r for r in data["cells"] if r[0] != "US"]
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(analyze(data, shares, Path(tmp), reps=50)[2]["hypotheses"]["H1"]["decision"], "not tested")

    def test_incomplete_probe_is_dropped_for_that_letter_only(self):
        data = dataset({c: [(a, 10.0) for a in range(12)] for c in COUNTRIES})
        data["cells"].remove(next(r for r in data["cells"] if r[1] == 0 and r[3] == 1004))
        rtt, _ = confirm.summaries(data)
        self.assertNotIn(0, rtt["IN", 1004])
        self.assertIn(0, rtt["IN", 1001])

    def test_wrong_apnic_date_is_refused(self):
        with self.assertRaises(ValueError):
            load_users(Path("data"), "DE", confirm.USERS_DATE)

    def test_acquisition_waits_for_the_week_to_end(self):
        with patch("sys.argv", ["confirm.py", "acquire"]), patch.object(confirm, "datetime") as clock:
            clock.now.return_value = confirm.EARLIEST.replace(day=18)
            with self.assertRaises(SystemExit):
                confirm.main()


if __name__ == "__main__":
    unittest.main()

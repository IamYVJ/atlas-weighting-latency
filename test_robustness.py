import unittest

import numpy as np

from analyze import statistics_for
from robustness import Panel, concentration, geometric, group_difference, holm, interpolated, median, shift

VALUES, LABELS = [10] * 11 + [80] * 10, [0] * 11 + list(range(1, 11))


class RobustnessTests(unittest.TestCase):
    def test_known_shifts(self):
        self.assertEqual(shift(Panel(VALUES, LABELS), "as", 50, 1)["delta"], 70)
        # AS 0 holds 60% of users, so user weighting stays at its latency.
        heavy = {0: 60, **{i: 4 for i in range(1, 11)}}
        self.assertEqual(shift(Panel(VALUES, LABELS, heavy), "user", 50, 1)["delta"], 0)
        light = {0: 40, **{i: 6 for i in range(1, 11)}}
        self.assertEqual(shift(Panel(VALUES, LABELS, light), "user", 50, 1)["delta"], 70)

    def test_point_matches_prespecified_code(self):
        rng = np.random.default_rng(0)
        x, g = rng.lognormal(2, 1, 60), rng.integers(0, 20, 60)
        point = statistics_for(x, g, 2, 1)[0]
        got = shift(Panel(x, g), "as", 20, 1)
        self.assertEqual((got["reference_ms"], got["alt_ms"]), (point[0, 0], point[1, 0]))

    def test_unlisted_as_gets_zero_user_weight(self):
        q = Panel([1, 5, 9], [1, 2, 3], {1: 50})
        self.assertEqual(median(q.x, q.weights(np.ones((1, 3), int), "user"))[0], 1)

    def test_resampling_keeps_cluster_totals(self):
        q = Panel(VALUES, LABELS)
        c = q.counts(200, np.random.default_rng(3))
        self.assertTrue(((c[:, q.g == list(q.asn).index(0)].sum(axis=1) % 11) == 0).all())
        self.assertTrue(np.allclose(q.weights(c, "as").sum(axis=1), 11))

    def test_continuous_estimators(self):
        w = np.ones((1, 4))
        self.assertAlmostEqual(interpolated(np.array([1., 2, 4, 8]), w)[0], 3)
        self.assertAlmostEqual(geometric(np.array([1., 2, 4, 8]), w)[0], 2 ** 1.5)

    def test_concentration(self):
        r = concentration([1, 1, 1, 2])
        self.assertAlmostEqual(r["hhi"], 0.625)
        self.assertAlmostEqual(r["tv"], 0.25)

    def test_holm(self):
        self.assertEqual(list(holm([0.01, 0.04, 0.03, 0.2])), [True, False, False, False])
        self.assertEqual(list(holm([0.001, 0.01, 0.02])), [True, True, True])

    def test_group_difference(self):
        r = group_difference(([5, 5, 7], [1, 1, 2]), ([2, 2], [3, 4]), 200, 1)
        self.assertEqual((r["first"], r["second"], r["delta"]), (5, 2, 3))
        self.assertGreater(r["low"], 0)


if __name__ == "__main__":
    unittest.main()

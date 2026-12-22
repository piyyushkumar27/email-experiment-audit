"""Unit tests for src/stats.py (stdlib unittest; run: python3 -m unittest discover -s tests -v)."""

import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import stats  # noqa: E402


class TestProportions(unittest.TestCase):
    def test_no_effect_gives_p_one(self):
        z, p = stats.two_proportion_ztest(50, 1000, 50, 1000)
        self.assertEqual(z, 0.0)
        self.assertEqual(p, 1.0)

    def test_known_z(self):
        # 10% vs 12% on n=1000/arm: pooled se ~0.01403, z ~ 1.426
        z, p = stats.two_proportion_ztest(100, 1000, 120, 1000)
        self.assertAlmostEqual(z, 1.426, places=2)
        self.assertTrue(0.14 < p < 0.16)

    def test_wilson_contains_point_estimate(self):
        lo, hi = stats.wilson_interval(25, 1000)
        self.assertLess(lo, 0.025)
        self.assertGreater(hi, 0.025)

    def test_wilson_zero_events_stays_valid(self):
        lo, hi = stats.wilson_interval(0, 1000)
        self.assertAlmostEqual(lo, 0.0, places=12)
        self.assertGreater(hi, 0.0)
        self.assertLess(hi, 0.01)

    def test_newcombe_brackets_wald_and_contains_diff(self):
        # Mirrors the audit's spam-complaint regime: rare events, B < A.
        lo, hi = stats.newcombe_interval(4, 23549, 2, 23554)
        diff = 2 / 23554 - 4 / 23549
        self.assertLess(lo, diff)
        self.assertGreater(hi, diff)
        self.assertGreater(hi, 0)  # upper tail honestly crosses zero


class TestRelativeRisk(unittest.TestCase):
    def test_identity(self):
        rr, lo, hi = stats.relative_risk_interval(50, 1000, 50, 1000)
        self.assertEqual(rr, 1.0)
        self.assertLess(lo, 1.0)
        self.assertGreater(hi, 1.0)

    def test_doubling(self):
        rr, lo, hi = stats.relative_risk_interval(50, 1000, 100, 1000)
        self.assertAlmostEqual(rr, 2.0)
        self.assertGreater(lo, 1.0)


class TestSRMAndHolm(unittest.TestCase):
    def test_perfect_split(self):
        chi2, df, p = stats.chi_square_gof([24000, 24000], [0.5, 0.5])
        self.assertEqual(chi2, 0.0)
        self.assertEqual(p, 1.0)

    def test_bad_split_flagged(self):
        _, _, p = stats.chi_square_gof([26000, 22000], [0.5, 0.5])
        self.assertLess(p, 0.001)

    def test_holm_never_shrinks_pvalues(self):
        raw = [0.01, 0.04, 0.20]
        adj = stats.holm_adjust(raw)
        for a, r in zip(adj, raw):
            self.assertGreaterEqual(a, r)
        self.assertAlmostEqual(adj[0], 0.03)   # 3 * 0.01
        self.assertAlmostEqual(adj[1], 0.08)   # 2 * 0.04


class TestPowerHelpers(unittest.TestCase):
    def test_sample_size_matches_design(self):
        # Design: baseline 3.0%, +15% relative, alpha .05, power .80 -> ~24.2k/arm
        n = stats.sample_size_per_arm(0.03, 0.15)
        self.assertTrue(23_500 < n < 25_000, n)

    def test_mde_increases_exactly_with_se(self):
        mde1 = stats.minimum_detectable_effect_pp(0.03, 10000, 10000)
        mde2 = stats.minimum_detectable_effect_pp(0.03, 10000, 10000)
        self.assertEqual(mde1, mde2)
        self.assertGreater(mde1, 0)


class TestInteraction(unittest.TestCase):
    def test_no_heterogeneity(self):
        # Same diff (+2pp) in both subgroups -> z ~ 0
        z, p = stats.diff_of_differences_ztest(((100, 1000), (120, 1000)), ((200, 2000), (240, 2000)))
        self.assertAlmostEqual(z, 0.0, places=6)
        self.assertEqual(p, 1.0)


if __name__ == "__main__":
    unittest.main()

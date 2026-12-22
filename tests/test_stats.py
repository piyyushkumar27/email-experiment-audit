"""Unit tests for experiment_audit.stats estimators."""

import numpy as np

from experiment_audit import stats


def test_welch_known_diff():
    rng = np.random.default_rng(7)
    a = rng.normal(10, 2, 500)
    b = rng.normal(9, 2, 500)
    diff, lo, hi, p, se = stats.welch_compare(a, b)
    assert abs(diff - (a.mean() - b.mean())) < 1e-12
    assert lo < diff < hi and se > 0
    assert 0 <= p <= 1


def test_newcombe_bounds_contain_diff():
    treat = np.array([1] * 120 + [0] * 880, dtype=float)
    control = np.array([1] * 90 + [0] * 910, dtype=float)
    diff, lo, hi, p, se = stats.prop_compare(treat, control)
    assert abs(diff - 0.03) < 1e-12
    assert lo <= diff <= hi
    assert -1 <= lo and hi <= 1


def test_compare_metric_dispatch():
    rng = np.random.default_rng(1)
    r = stats.compare_metric(rng.normal(5, 1, 300), rng.normal(4, 1, 300), "mean")
    assert r["diff"] > 0 and r["ci_low"] > 0


def test_holm_adjust_monotone_and_bounded():
    p = [0.001, 0.01, 0.04, 0.20]
    adj = stats.holm_adjust(p)
    assert len(adj) == 4
    assert all(a >= raw for a, raw in zip(adj, p))
    assert all(0 <= a <= 1 for a in adj)
    assert abs(adj[0] - 4 * 0.001) < 1e-12


def test_mde_from_se():
    assert abs(stats.mde_from_se(1.0) - (1.959964 + 0.841621)) < 1e-5


def test_bayes_prop_diff_sane():
    b = stats.bayes_prop_diff(90, 1000, 120, 1000)
    assert b["posterior_mean_diff"] > 0
    assert b["ci_low"] < b["posterior_mean_diff"] < b["ci_high"]
    assert 0.5 < b["prob_greater_than_zero"] <= 1.0

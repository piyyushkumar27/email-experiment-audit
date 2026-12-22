"""Core two-arm comparison statistics (moved from scripts/analyze.py).

Estimators (exactly as used for the Hillstrom headline numbers):
  mean metrics        Welch two-sample t interval/test
  proportion metrics  Newcombe hybrid-score 95% CI + pooled two-proportion
                      z-test p-value (via the normal survival function to
                      avoid 0.0 underflow for huge z)

Plus: Holm correction, MDE from an observed standard error, and Bayesian
posterior summaries for a difference of proportions / means (flat priors).
Standard library + numpy/scipy only.
"""

from __future__ import annotations

import math

import numpy as np
from scipy import stats

Z_975 = float(stats.norm.ppf(0.975))
Z_80 = float(stats.norm.ppf(0.80))


def welch_compare(treat: np.ndarray, control: np.ndarray):
    """Mean difference (treat - control), Welch 95% CI/p. Returns tuple
    (diff, ci_low, ci_high, p_value, se_diff)."""
    res = stats.ttest_ind(treat, control, equal_var=False)
    n1, n2 = len(treat), len(control)
    v1, v2 = treat.var(ddof=1), control.var(ddof=1)
    se = math.sqrt(v1 / n1 + v2 / n2)
    if se == 0:
        return float(treat.mean() - control.mean()), 0.0, 0.0, 1.0, 0.0
    df = (v1 / n1 + v2 / n2) ** 2 / ((v1 / n1) ** 2 / (n1 - 1) + (v2 / n2) ** 2 / (n2 - 1))
    diff = float(treat.mean() - control.mean())
    crit = float(stats.t.ppf(0.975, df))
    return diff, diff - crit * se, diff + crit * se, float(res.pvalue), float(se)


def _wilson(x: int, n: int):
    z = Z_975
    p = x / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = (z / denom) * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, centre - half), min(1.0, centre + half)


def prop_compare(treat: np.ndarray, control: np.ndarray):
    """Difference of proportions: Newcombe CI + pooled z p-value.
    Returns (diff, ci_low, ci_high, p_value, se_diff_unpooled)."""
    x1, n1 = int(round(float(control.sum()))), len(control)
    x2, n2 = int(round(float(treat.sum()))), len(treat)
    p1, p2 = x1 / n1, x2 / n2
    diff = p2 - p1
    lo1, hi1 = _wilson(x1, n1)
    lo2, hi2 = _wilson(x2, n2)
    ci_low = diff - math.sqrt((p2 - lo2) ** 2 + (hi1 - p1) ** 2)
    ci_high = diff + math.sqrt((hi2 - p2) ** 2 + (p1 - lo1) ** 2)
    p_pool = (x1 + x2) / (n1 + n2)
    se_pool = math.sqrt(p_pool * (1 - p_pool) * (1 / n1 + 1 / n2))
    z = diff / se_pool if se_pool else 0.0
    p_value = float(2 * stats.norm.sf(abs(z)))
    se = math.sqrt(p2 * (1 - p2) / n2 + p1 * (1 - p1) / n1)
    return float(diff), float(ci_low), float(ci_high), p_value, float(se)


def compare_metric(treat: np.ndarray, control: np.ndarray, kind: str) -> dict:
    """Dispatch on metric kind ('mean' -> Welch, 'proportion' -> Newcombe)."""
    treat = np.asarray(treat, dtype=float)
    control = np.asarray(control, dtype=float)
    if kind == "proportion":
        diff, lo, hi, p, se = prop_compare(treat, control)
    else:
        diff, lo, hi, p, se = welch_compare(treat, control)
    return {
        "diff": diff, "ci_low": lo, "ci_high": hi, "p_value": p, "se_diff": se,
        "control_mean": float(control.mean()), "treatment_mean": float(treat.mean()),
        "control_n": int(len(control)), "treatment_n": int(len(treat)),
    }


def holm_adjust(pvalues: list[float]) -> list[float]:
    """Holm step-down adjusted p-values, in original order."""
    m = len(pvalues)
    order = sorted(range(m), key=lambda i: pvalues[i])
    adjusted = [0.0] * m
    running = 0.0
    for rank, idx in enumerate(order):
        running = max(running, min(1.0, (m - rank) * pvalues[idx]))
        adjusted[idx] = running
    return adjusted


def mde_from_se(se_diff: float, alpha: float = 0.05, power: float = 0.80) -> float:
    """Normal-approximation minimum detectable effect at the observed SE."""
    return float((stats.norm.ppf(1 - alpha / 2) + stats.norm.ppf(power)) * se_diff)


def bayes_prop_diff(x_control, n_control, x_treat, n_treat, draws=20000, seed=0):
    """Posterior for p_treat - p_control under independent Beta(1,1) priors."""
    rng = np.random.default_rng(seed)
    pc = rng.beta(1 + x_control, 1 + n_control - x_control, size=draws)
    pt = rng.beta(1 + x_treat, 1 + n_treat - x_treat, size=draws)
    d = pt - pc
    return {
        "posterior_mean_diff": float(d.mean()),
        "ci_low": float(np.quantile(d, 0.025)),
        "ci_high": float(np.quantile(d, 0.975)),
        "prob_greater_than_zero": float((d > 0).mean()),
    }


def bayes_mean_diff(mean_control, var_control, n_control,
                    mean_treat, var_treat, n_treat, draws=20000, seed=0):
    """Posterior for mean_treat - mean_control under flat priors (normal approx
    with observed variances)."""
    rng = np.random.default_rng(seed)
    dc = rng.normal(mean_control, math.sqrt(var_control / n_control), size=draws)
    dt = rng.normal(mean_treat, math.sqrt(var_treat / n_treat), size=draws)
    d = dt - dc
    return {
        "posterior_mean_diff": float(d.mean()),
        "ci_low": float(np.quantile(d, 0.025)),
        "ci_high": float(np.quantile(d, 0.975)),
        "prob_greater_than_zero": float((d > 0).mean()),
    }

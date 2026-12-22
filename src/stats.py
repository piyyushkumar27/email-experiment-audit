"""Small, dependency-free statistics helpers for two-proportion experiments.

Everything here is implemented on the Python standard library so the audit
can be reproduced anywhere with ``python3`` alone (no pandas / scipy needed).

Methods
-------
- Two-proportion pooled z-test (score test) for the p-value.
- Wilson score interval for a single proportion.
- Newcombe hybrid score interval (Method 10) for the difference of two
  proportions -- preferred over the Wald interval for low-rate metrics
  such as unsubscribe / spam complaints.
- Log-method interval for the relative risk (uplift).
- Chi-square goodness-of-fit for the sample-ratio-mismatch (SRM) check.
- Holm step-down correction for a family of secondary tests.
- Normal-approximation sample-size / minimum-detectable-effect helpers.
"""

from __future__ import annotations

import math
from statistics import NormalDist

_NORM = NormalDist()


def norm_cdf(z: float) -> float:
    return _NORM.cdf(z)


def norm_ppf(p: float) -> float:
    return _NORM.inv_cdf(p)


def two_sided_p_from_z(z: float) -> float:
    return 2.0 * (1.0 - norm_cdf(abs(z)))


def wilson_interval(successes: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    """Wilson score interval for a binomial proportion."""
    if n == 0:
        return (math.nan, math.nan)
    z = norm_ppf(1.0 - alpha / 2.0)
    p = successes / n
    denom = 1.0 + z * z / n
    centre = (p + z * z / (2.0 * n)) / denom
    half = (z / denom) * math.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n))
    return (max(0.0, centre - half), min(1.0, centre + half))


def newcombe_interval(
    x1: int, n1: int, x2: int, n2: int, alpha: float = 0.05
) -> tuple[float, float]:
    """Newcombe (Method 10) interval for p2 - p1.

    Arm 1 is the control, arm 2 is the treatment.
    """
    lo1, hi1 = wilson_interval(x1, n1, alpha)
    lo2, hi2 = wilson_interval(x2, n2, alpha)
    p1 = x1 / n1 if n1 else math.nan
    p2 = x2 / n2 if n2 else math.nan
    diff = p2 - p1
    lower = diff - math.sqrt((p2 - lo2) ** 2 + (hi1 - p1) ** 2)
    upper = diff + math.sqrt((hi2 - p2) ** 2 + (p1 - lo1) ** 2)
    return (lower, upper)


def two_proportion_ztest(
    x1: int, n1: int, x2: int, n2: int
) -> tuple[float, float]:
    """Pooled two-proportion z-test. Returns (z, two-sided p) for p2 vs p1."""
    if n1 == 0 or n2 == 0:
        return (math.nan, math.nan)
    p_pool = (x1 + x2) / (n1 + n2)
    se = math.sqrt(p_pool * (1.0 - p_pool) * (1.0 / n1 + 1.0 / n2))
    if se == 0:
        return (0.0, 1.0)
    z = (x2 / n2 - x1 / n1) / se
    return (z, two_sided_p_from_z(z))


def relative_risk_interval(
    x1: int, n1: int, x2: int, n2: int, alpha: float = 0.05
) -> tuple[float, float, float]:
    """Relative risk p2/p1 with log-method interval. Returns (rr, lo, hi)."""
    p1 = x1 / n1
    p2 = x2 / n2
    rr = p2 / p1 if p1 > 0 else math.nan
    if x1 == 0 or x2 == 0 or p1 == 0 or p2 == 0:
        return (rr, math.nan, math.nan)
    z = norm_ppf(1.0 - alpha / 2.0)
    se_log = math.sqrt(1.0 / x2 - 1.0 / n2 + 1.0 / x1 - 1.0 / n1)
    lo = math.exp(math.log(rr) - z * se_log)
    hi = math.exp(math.log(rr) + z * se_log)
    return (rr, lo, hi)


def chi_square_gof(observed: list[int], expected_props: list[float]) -> tuple[float, int, float]:
    """Chi-square goodness-of-fit. Returns (chi2, df, p-value).

    Only df=1 is needed for a two-arm SRM check, but the survival function
    for general df uses the regularised upper incomplete gamma via
    ``math.gammainc``-equivalent series; we restrict to df=1 (exact via
    erfc) and df=2 (exact via exp) to stay dependency-free.
    """
    total = sum(observed)
    chi2 = 0.0
    for obs, prop in zip(observed, expected_props):
        exp = total * prop
        chi2 += (obs - exp) ** 2 / exp
    df = len(observed) - 1
    if df == 1:
        p = math.erfc(math.sqrt(chi2 / 2.0))
    elif df == 2:
        p = math.exp(-chi2 / 2.0)
    else:
        raise ValueError("chi_square_gof supports df=1 or df=2 only")
    return (chi2, df, p)


def holm_adjust(pvalues: list[float]) -> list[float]:
    """Holm step-down adjusted p-values, returned in the original order."""
    m = len(pvalues)
    order = sorted(range(m), key=lambda i: pvalues[i])
    adjusted = [0.0] * m
    running_max = 0.0
    for rank, idx in enumerate(order):
        val = min(1.0, (m - rank) * pvalues[idx])
        running_max = max(running_max, val)
        adjusted[idx] = running_max
    return adjusted


def sample_size_per_arm(
    p_control: float,
    relative_mde: float,
    alpha: float = 0.05,
    power: float = 0.80,
) -> int:
    """Per-arm n (delivered) to detect a relative MDE, normal approximation."""
    p_treat = p_control * (1.0 + relative_mde)
    z_alpha = norm_ppf(1.0 - alpha / 2.0)
    z_beta = norm_ppf(power)
    p_bar = (p_control + p_treat) / 2.0
    numerator = (
        z_alpha * math.sqrt(2.0 * p_bar * (1.0 - p_bar))
        + z_beta
        * math.sqrt(p_control * (1.0 - p_control) + p_treat * (1.0 - p_treat))
    ) ** 2
    return math.ceil(numerator / (p_treat - p_control) ** 2)


def minimum_detectable_effect_pp(
    p_control: float, n1: int, n2: int, alpha: float = 0.05, power: float = 0.80
) -> float:
    """Smallest absolute effect (proportion units) detectable at given power."""
    z_alpha = norm_ppf(1.0 - alpha / 2.0)
    z_beta = norm_ppf(power)
    se = math.sqrt(p_control * (1.0 - p_control) * (1.0 / n1 + 1.0 / n2))
    return (z_alpha + z_beta) * se


def diff_of_differences_ztest(
    a: tuple[int, int], b: tuple[int, int]
) -> tuple[float, float]:
    """Test whether (p2-p1) in subgroup 1 differs from that in subgroup 2.

    Each argument is ((x_control, n_control), (x_treat, n_treat)).
    Uses unpooled standard errors (Wald), appropriate for an interaction
    *screen* that is explicitly labelled exploratory in the report.
    """
    (x1a, n1a), (x2a, n2a) = a
    (x1b, n1b), (x2b, n2b) = b

    def diff_se(x1, n1, x2, n2):
        p1, p2 = x1 / n1, x2 / n2
        se = math.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
        return (p2 - p1), se

    d1, s1 = diff_se(x1a, n1a, x2a, n2a)
    d2, s2 = diff_se(x1b, n1b, x2b, n2b)
    se = math.sqrt(s1**2 + s2**2)
    if se == 0:
        return (0.0, 1.0)
    z = (d1 - d2) / se
    return (z, two_sided_p_from_z(z))

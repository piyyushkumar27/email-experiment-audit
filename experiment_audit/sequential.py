"""Group-sequential checking with Pocock constant bounds.

Method (documented assumption): K interim looks at information fractions
t_1 < ... < t_K = 1 (cumulative fractions of the final sample, in file
order — these datasets carry no usable arrival timestamp, so looks are
defined by cumulative sample fraction, the standard information-time
parameterisation). The cumulative z-statistics Z_k are jointly normal with
cov(Z_i, Z_j) = sqrt(t_i / t_j) for i <= j. The Pocock bound c* is the
constant critical value with P(max_k |Z_k| > c*) = alpha, found by
bisection using inclusion-exclusion over multivariate-normal rectangle
probabilities. The fixed-horizon primary test remains the decision basis;
this module reports when (if ever) the effect would have crossed early.
"""

from __future__ import annotations

import functools
import itertools
import math

import numpy as np
from scipy.stats import multivariate_normal


def _rect_prob(c: float, cov: np.ndarray) -> float:
    """P(all |Z_i| <= c) by inclusion-exclusion over MVN CDF corners."""
    k = len(cov)
    dist = multivariate_normal(mean=np.zeros(k), cov=cov)
    total = 0.0
    for bits in itertools.product([0, 1], repeat=k):
        x = np.array([c if b else -c for b in bits], dtype=float)
        sign = (-1) ** (k - sum(bits))
        total += sign * float(dist.cdf(x))
    return total


@functools.lru_cache(maxsize=None)
def pocock_bound(alpha: float, fractions: tuple[float, ...]) -> float:
    """Constant Pocock critical value for overall two-sided alpha."""
    fractions = tuple(float(f) for f in fractions)
    k = len(fractions)
    if k == 1:
        from scipy.stats import norm

        return float(norm.ppf(1 - alpha / 2))
    cov = np.array(
        [[math.sqrt(min(fractions[i], fractions[j]) / max(fractions[i], fractions[j]))
          for j in range(k)] for i in range(k)]
    )
    lo_b, hi_b = 0.1, 8.0
    for _ in range(60):
        mid = 0.5 * (lo_b + hi_b)
        if _rect_prob(mid, cov) < 1 - alpha:
            lo_b = mid
        else:
            hi_b = mid
    return float(0.5 * (lo_b + hi_b))


def evaluate_looks(z_values, fractions, alpha: float = 0.05) -> dict:
    """Compare per-look z-statistics against the Pocock bound."""
    bound = pocock_bound(alpha, tuple(fractions))
    looks = []
    first_crossing = None
    for i, (z, frac) in enumerate(zip(z_values, fractions), start=1):
        crossed = abs(z) >= bound
        if crossed and first_crossing is None:
            first_crossing = i
        looks.append({"look": i, "fraction": float(frac), "z": float(z),
                      "bound": float(bound), "crossed": bool(crossed)})
    return {"bound": float(bound), "looks": looks, "first_crossing": first_crossing,
            "alpha": float(alpha), "method": "Pocock constant bounds, Lan-DeMets information-time fractions"}

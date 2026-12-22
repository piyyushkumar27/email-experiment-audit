"""CUPED variance reduction (Deng et al., 2013).

For a pre-period covariate X (measured before randomisation, unaffected by
treatment):  Y_adj = Y - theta * (X - E[X]),  theta = cov(Y, X) / var(X)
estimated on the CONTROL arm only. The adjusted estimator is unbiased for
the same treatment effect with variance reduced by factor (1 - rho^2),
where rho = corr(Y, X) in control. Both raw and CUPED CIs are reported,
plus the variance-reduction percentage.

CUPED is only valid with a genuinely pre-treatment covariate; configs must
declare one (e.g. Hillstrom prior spend `history`). Post-treatment variables
must never be used — the CLI writes an explicit not-applied row instead.
"""

from __future__ import annotations

import numpy as np

from .stats import welch_compare


def cuped_theta(y_control: np.ndarray, x_control: np.ndarray) -> float:
    var_x = float(np.var(x_control, ddof=1))
    if var_x == 0:
        return 0.0
    cov = float(np.cov(y_control, x_control, ddof=1)[0, 1])
    return cov / var_x


def cuped_compare(y_treat, x_treat, y_control, x_control) -> dict:
    """Raw vs CUPED Welch comparisons for one treatment arm."""
    y_treat = np.asarray(y_treat, dtype=float)
    y_control = np.asarray(y_control, dtype=float)
    x_treat = np.asarray(x_treat, dtype=float)
    x_control = np.asarray(x_control, dtype=float)
    theta = cuped_theta(y_control, x_control)
    x_mean = float(x_control.mean())
    y_treat_adj = y_treat - theta * (x_treat - x_mean)
    y_control_adj = y_control - theta * (x_control - x_mean)

    raw = welch_compare(y_treat, y_control)
    adj = welch_compare(y_treat_adj, y_control_adj)

    def pooled_var(a, b):
        na, nb = len(a), len(b)
        return float(((na - 1) * a.var(ddof=1) + (nb - 1) * b.var(ddof=1)) / (na + nb - 2))

    var_raw = pooled_var(y_treat, y_control)
    var_adj = pooled_var(y_treat_adj, y_control_adj)
    var_reduction_pct = 100.0 * (1 - var_adj / var_raw) if var_raw > 0 else 0.0
    return {
        "theta": float(theta),
        "covariate_mean_control": x_mean,
        "variance_reduction_pct": float(var_reduction_pct),
        "raw_diff": raw[0], "raw_ci_low": raw[1], "raw_ci_high": raw[2], "raw_p_value": raw[3],
        "cuped_diff": adj[0], "cuped_ci_low": adj[1], "cuped_ci_high": adj[2], "cuped_p_value": adj[3],
    }

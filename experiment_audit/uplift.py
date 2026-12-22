"""Exploratory per-segment uplift via the transformed-outcome estimator.

For a segment with treatment propensity p (known by design / estimated
within segment), the transformed outcome
    Z = Y * (T - p) / (p * (1 - p))
has E[Z | segment] = E[Y|T=1,seg] - E[Y|T=0,seg] (the segment uplift) for
any outcome type. With a saturated segment model this equals the two-model
(difference-of-means) estimate; both columns are reported and must agree.
CIs: bootstrap (1000 resamples, seeded) for segment n <= 10,000;
normal-approximation on Z otherwise (identical to first order at those n).
p-values: two-sided z on Z's mean. The caller applies Holm across the
uplift family. All uplift results are EXPLORATORY (segments are screened,
not individually powered confirmatory tests).
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats


def transformed_outcome(y: np.ndarray, t: np.ndarray) -> np.ndarray:
    p = float(t.mean())
    if p <= 0 or p >= 1:
        raise ValueError("segment has only one arm present")
    return y * (t - p) / (p * (1 - p))


def segment_uplift(df: pd.DataFrame, config: dict, metric_key: str,
                     n_boot: int = 1000, seed: int = 42) -> pd.DataFrame:
    col = config["metrics"][metric_key]["column"]
    control_arm = config["control_arm"]
    rows = []
    rng = np.random.default_rng(seed)
    for seg_col in config.get("segments", []):
        values = sorted(df[seg_col].astype(str).unique())
        for value in values:
            seg = df[df[seg_col].astype(str) == value]
            seg_control = seg[seg["_arm"] == control_arm]
            if len(seg_control) < 30:
                continue
            for arm in config["treatment_arms"]:
                seg_treat = seg[seg["_arm"] == arm]
                if len(seg_treat) < 30:
                    continue
                sub = pd.concat([seg_treat, seg_control])
                y = sub[col].to_numpy(dtype=float)
                t = (sub["_arm"] == arm).to_numpy(dtype=float)
                z = transformed_outcome(y, t)
                uplift = float(z.mean())
                se = float(z.std(ddof=1) / np.sqrt(len(z)))
                zstat = uplift / se if se > 0 else 0.0
                p_value = float(2 * stats.norm.sf(abs(zstat)))
                if len(z) <= 10_000:
                    boots = rng.choice(z, size=(n_boot, len(z)), replace=True).mean(axis=1)
                    blo, bhi = float(np.quantile(boots, 0.025)), float(np.quantile(boots, 0.975))
                    ci_method = "bootstrap"
                else:
                    blo, bhi = uplift - 1.96 * se, uplift + 1.96 * se
                    ci_method = "normal_large_n"
                rows.append({
                    "segment_col": seg_col,
                    "segment": str(value),
                    "arm": arm,
                    "metric": metric_key,
                    "uplift": uplift,
                    "diff_means": float(seg_treat[col].mean() - seg_control[col].mean()),
                    "ci_low": float(uplift - 1.96 * se),
                    "ci_high": float(uplift + 1.96 * se),
                    "boot_ci_low": blo,
                    "boot_ci_high": bhi,
                    "ci_method": ci_method,
                    "p_value": p_value,
                    "n_treatment": int(len(seg_treat)),
                    "n_control": int(len(seg_control)),
                })
    out = pd.DataFrame(rows)
    if len(out):
        from .stats import holm_adjust

        out["p_holm"] = holm_adjust(out["p_value"].tolist())
    return out

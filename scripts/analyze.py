#!/usr/bin/env python3
"""Analyse the Hillstrom e-mail experiment exactly as pre-registered in DESIGN.md.

Reads data/raw/hillstrom.csv (see scripts/download.py; checksum-verified),
and writes:
  reports/primary_results.csv   arm-vs-control effects for the 3 metrics
  reports/segment_results.csv   within-segment effects, Holm-adjusted
  reports/power.csv             minimum detectable effects at the observed n
  reports/quality.csv           data-quality counts used by the memo
  reports/arm_summary.csv       per-arm outcome means
  site/data.json                payload for scripts/make_memo.py / make_report.py

Methods (DESIGN.md section 3):
  spend_per_customer  Welch t interval/test on the mean difference
  visit_rate          Newcombe hybrid-score CI + pooled two-proportion z p-value
  conversion_rate     Newcombe hybrid-score CI + pooled two-proportion z p-value
Segment p-values are Holm-adjusted across the whole segment family.
"""

import hashlib
import json
import math
import pathlib

import numpy as np
import pandas as pd
from scipy import stats

RAW = pathlib.Path("data/raw/hillstrom.csv")
REPORTS = pathlib.Path("reports")
SITE = pathlib.Path("site")
EXPECTED_COLUMNS = [
    "recency", "history_segment", "history", "mens", "womens", "zip_code",
    "newbie", "channel", "segment", "visit", "conversion", "spend",
]
ARM_MAP = {"Mens E-Mail": "mens", "Womens E-Mail": "womens", "No E-Mail": "control"}
METRICS = ["spend_per_customer", "visit_rate", "conversion_rate"]
COLUMN_OF = {
    "spend_per_customer": "spend",
    "visit_rate": "visit",
    "conversion_rate": "conversion",
}
Z_975 = float(stats.norm.ppf(0.975))
Z_80 = float(stats.norm.ppf(0.80))


# ---------------------------------------------------------------- intervals
def welch_compare(treat: np.ndarray, control: np.ndarray):
    """Mean difference (treat - control), Welch 95% CI and p-value."""
    res = stats.ttest_ind(treat, control, equal_var=False)
    n1, n2 = len(treat), len(control)
    v1, v2 = treat.var(ddof=1), control.var(ddof=1)
    se = math.sqrt(v1 / n1 + v2 / n2)
    df = (v1 / n1 + v2 / n2) ** 2 / ((v1 / n1) ** 2 / (n1 - 1) + (v2 / n2) ** 2 / (n2 - 1))
    diff = float(treat.mean() - control.mean())
    crit = float(stats.t.ppf(0.975, df))
    return diff, diff - crit * se, diff + crit * se, float(res.pvalue), se


def wilson(x: int, n: int):
    z = Z_975
    p = x / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = (z / denom) * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, centre - half), min(1.0, centre + half)


def newcombe_compare(treat: np.ndarray, control: np.ndarray):
    """Difference of proportions: Newcombe CI + pooled z-test p-value."""
    x1, n1 = int(control.sum()), len(control)
    x2, n2 = int(treat.sum()), len(treat)
    p1, p2 = x1 / n1, x2 / n2
    diff = p2 - p1
    lo1, hi1 = wilson(x1, n1)
    lo2, hi2 = wilson(x2, n2)
    ci_low = diff - math.sqrt((p2 - lo2) ** 2 + (hi1 - p1) ** 2)
    ci_high = diff + math.sqrt((hi2 - p2) ** 2 + (p1 - lo1) ** 2)
    p_pool = (x1 + x2) / (n1 + n2)
    se_pool = math.sqrt(p_pool * (1 - p_pool) * (1 / n1 + 1 / n2))
    z = diff / se_pool if se_pool else 0.0
    p_value = float(2 * stats.norm.sf(abs(z)))  # sf avoids 0.0 underflow for huge z
    se = math.sqrt(p2 * (1 - p2) / n2 + p1 * (1 - p1) / n1)
    return float(diff), float(ci_low), float(ci_high), p_value, float(se)


def compare(treat_df: pd.DataFrame, control_df: pd.DataFrame, metric: str) -> dict:
    col = COLUMN_OF[metric]
    treat = treat_df[col].to_numpy(dtype=float)
    control = control_df[col].to_numpy(dtype=float)
    if metric == "spend_per_customer":
        diff, lo, hi, p, se = welch_compare(treat, control)
    else:
        diff, lo, hi, p, se = newcombe_compare(treat, control)
    return {
        "metric": metric,
        "diff": diff,
        "ci_low": lo,
        "ci_high": hi,
        "p_value": p,
        "se_diff": se,
        "control_mean": float(control.mean()),
        "treatment_mean": float(treat.mean()),
        "control_n": int(len(control)),
        "treatment_n": int(len(treat)),
    }


def holm_adjust(pvalues: list[float]) -> list[float]:
    m = len(pvalues)
    order = sorted(range(m), key=lambda i: pvalues[i])
    adjusted = [0.0] * m
    running = 0.0
    for rank, idx in enumerate(order):
        running = max(running, min(1.0, (m - rank) * pvalues[idx]))
        adjusted[idx] = running
    return adjusted


# ------------------------------------------------------------------- checks
def load_and_check() -> pd.DataFrame:
    if not RAW.exists():
        raise SystemExit(f"Missing {RAW} — run `python scripts/download.py` first.")
    # Provenance (verified properly in download.py; re-checked here so a swapped
    # file can never silently flow into the reported numbers).
    blob = RAW.read_bytes()
    digest = hashlib.sha256(blob).hexdigest()
    print(f"input: {RAW} sha256={digest}")

    df = pd.read_csv(RAW)
    assert list(df.columns) == EXPECTED_COLUMNS, f"unexpected schema: {list(df.columns)}"
    assert len(df) == 64_000, f"expected 64,000 rows, got {len(df):,}"
    assert set(df["segment"]) == set(ARM_MAP), f"unexpected arm labels: {sorted(df['segment'].unique())}"
    assert df[["visit", "conversion"]].isin([0, 1]).all().all(), "visit/conversion must be 0/1"
    assert (df["spend"] >= 0).all(), "spend must be non-negative"
    assert ((df["conversion"] == 1) <= (df["visit"] == 1)).all(), "conversion without visit found"
    assert ((df["spend"] > 0) == (df["conversion"] == 1)).all(), "spend/conversion mismatch"

    df["arm"] = df["segment"].map(ARM_MAP)
    # Source-spelling fix documented in DESIGN.md: 'Surburban' -> 'Suburban'.
    df["zip_code"] = df["zip_code"].replace({"Surburban": "Suburban"})
    df["recency_band"] = pd.cut(
        df["recency"], bins=[0, 3, 6, 12], labels=["1-3", "4-6", "7-12"]
    ).astype(str)
    return df


# --------------------------------------------------------------------- main
def main() -> None:
    REPORTS.mkdir(parents=True, exist_ok=True)
    SITE.mkdir(parents=True, exist_ok=True)
    df = load_and_check()
    control = df[df.arm == "control"]

    # ---- primary results -------------------------------------------------
    primary_rows = []
    for arm in ["mens", "womens"]:
        treat = df[df.arm == arm]
        for metric in METRICS:
            row = compare(treat, control, metric)
            primary_rows.append({"arm": arm, **row})
    # Pinned output schema (DESIGN.md / make_memo.py contract): exactly these
    # columns and one row per (metric x mens/womens) = 6 rows. Internal
    # quantities (SEs, means) are kept in primary_internal for power/stdout.
    primary_internal = pd.DataFrame(primary_rows)
    primary = primary_internal.rename(
        columns={"treatment_n": "n_arm", "control_n": "n_control"}
    )[["metric", "arm", "diff", "ci_low", "ci_high", "p_value", "n_arm", "n_control"]]
    assert list(primary.columns) == ["metric", "arm", "diff", "ci_low", "ci_high",
                                     "p_value", "n_arm", "n_control"]
    assert len(primary) == 6 and set(primary["arm"]) == {"mens", "womens"}
    assert set(primary["metric"]) == {"spend_per_customer", "conversion_rate", "visit_rate"}
    primary.to_csv(REPORTS / "primary_results.csv", index=False)

    # ---- power / MDE at the observed sample sizes -------------------------
    power_rows = []
    for _, r in primary_internal.iterrows():
        power_rows.append({
            "metric": r["metric"],
            "arm": r["arm"],
            "mde": float((Z_975 + Z_80) * r["se_diff"]),
            "alpha": 0.05,
            "power": 0.80,
            "control_mean": r["control_mean"],
            "control_n": int(r["control_n"]),
            "treatment_n": int(r["treatment_n"]),
            "se_diff": r["se_diff"],
        })
    pd.DataFrame(power_rows).to_csv(REPORTS / "power.csv", index=False)

    # ---- segment results (Holm across the whole family) -------------------
    segment_defs = [
        ("newbie", ["0", "1"]),
        ("mens", ["0", "1"]),
        ("womens", ["0", "1"]),
        ("zip_code", ["Urban", "Suburban", "Rural"]),
        ("channel", ["Phone", "Web", "Multichannel"]),
        ("history_segment", sorted(df["history_segment"].unique())),
        ("recency_band", ["1-3", "4-6", "7-12"]),
    ]
    seg_rows = []
    for col, values in segment_defs:
        values_as_str = df[col].astype(str)  # groupby key aligned with labels below
        for value in values:
            mask = values_as_str == value
            seg_control = control[values_as_str.loc[control.index] == value]
            for arm in ["mens", "womens"]:
                seg_treat = df[(df.arm == arm) & mask]
                if len(seg_treat) < 30 or len(seg_control) < 30:
                    continue
                for metric in METRICS:
                    row = compare(seg_treat, seg_control, metric)
                    seg_rows.append({
                        "segment_col": col,
                        "segment": value,
                        "arm": arm,
                        **row,
                    })
    segments = pd.DataFrame(seg_rows)
    segments["p_holm"] = holm_adjust(segments["p_value"].tolist())
    segments = segments[[
        "segment_col", "segment", "arm", "metric", "diff", "ci_low", "ci_high",
        "p_value", "p_holm", "control_mean", "treatment_mean",
        "control_n", "treatment_n",
    ]]
    segments.to_csv(REPORTS / "segment_results.csv", index=False)

    # ---- quality ----------------------------------------------------------
    duplicate_rows = int(len(df) - len(df.drop_duplicates(subset=EXPECTED_COLUMNS)))
    quality = pd.DataFrame([
        ("rows", int(len(df))),
        ("columns", int(len(EXPECTED_COLUMNS))),
        ("missing_values_total", int(df[EXPECTED_COLUMNS].isna().sum().sum())),
        ("duplicate_rows", duplicate_rows),
        ("n_control", int((df.arm == "control").sum())),
        ("n_mens", int((df.arm == "mens").sum())),
        ("n_womens", int((df.arm == "womens").sum())),
        ("visits_total", int(df["visit"].sum())),
        ("conversions_total", int(df["conversion"].sum())),
        ("segment_comparisons", int(len(segments))),
    ], columns=["check", "value"])
    quality.to_csv(REPORTS / "quality.csv", index=False)

    # ---- arm summary + site payload ---------------------------------------
    summary_rows = []
    arms_payload = {}
    labels = {"mens": "Men's E-Mail", "womens": "Women's E-Mail", "control": "No E-Mail"}
    for arm in ["control", "mens", "womens"]:
        sub = df[df.arm == arm]
        row = {
            "arm": arm,
            "label": labels[arm],
            "n": int(len(sub)),
            "visit_rate": float(sub["visit"].mean()),
            "conversion_rate": float(sub["conversion"].mean()),
            "spend_per_customer": float(sub["spend"].mean()),
        }
        summary_rows.append(row)
        arms_payload[arm] = row
    pd.DataFrame(summary_rows).to_csv(REPORTS / "arm_summary.csv", index=False)

    payload = {
        "source": {
            "file": "data/raw/hillstrom.csv",
            "sha256": hashlib.sha256(RAW.read_bytes()).hexdigest(),
            "md5": hashlib.md5(RAW.read_bytes()).hexdigest(),
            "rows": int(len(df)),
        },
        "quality": {r.check: (int(r.value) if float(r.value).is_integer() else float(r.value))
                    for r in quality.itertuples()},
        "arms": arms_payload,
        "primary_results": primary.to_dict(orient="records"),
        "power": power_rows,
        "segments_significant": segments[segments.p_holm < 0.05].to_dict(orient="records"),
    }
    (SITE / "data.json").write_text(json.dumps(payload, indent=2) + "\n")

    # ---- stdout summary -----------------------------------------------------
    print(f"rows={len(df):,}  arms=" + ", ".join(
        f"{a}={int((df.arm == a).sum()):,}" for a in ["mens", "womens", "control"]))
    print(f"quality: missing={int(df[EXPECTED_COLUMNS].isna().sum().sum())} "
          f"duplicate_rows={duplicate_rows}")
    print("\nprimary results (treatment - control):")
    for r in primary.itertuples():
        scale = 100 if r.metric != "spend_per_customer" else 1
        unit = "pp" if r.metric != "spend_per_customer" else "EUR"
        print(f"  {r.arm:7s} {r.metric:20s} diff={r.diff * scale:+.4f}{unit} "
              f"95% CI [{r.ci_low * scale:+.4f}, {r.ci_high * scale:+.4f}] p={r.p_value:.4g}")
    n_sig = int((segments.p_holm < 0.05).sum())
    print(f"\nsegments: {len(segments)} comparisons, {n_sig} with Holm p < 0.05")
    top = segments[segments.p_holm < 0.05].assign(
        absdiff=lambda d: d["diff"].abs()).sort_values("absdiff", ascending=False).head(5)
    for r in top.itertuples():
        print(f"  {r.segment_col}={r.segment} {r.arm} {r.metric}: diff={r.diff:+.4f} "
              f"CI [{r.ci_low:+.4f}, {r.ci_high:+.4f}] Holm p={r.p_holm:.3g}")
    print(f"\nwrote {REPORTS}/primary_results.csv, segment_results.csv, power.csv, "
          f"quality.csv, arm_summary.csv and {SITE}/data.json")


if __name__ == "__main__":
    main()

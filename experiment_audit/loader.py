"""Dataset loading: CSV + schema/arm mapping + data-quality report.

Input handling only (no outcome analysis): reads the CSV, maps arms to the
config's arm keys (from a label column, or from one-hot dummy columns),
derives configured columns (subtractions, segment bins), coerces boolean
string metrics ("True"/"False") to 0/1, and produces the quality rows that
flow into reports/quality.csv. Fails loudly on schema/arm/metric problems.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy import stats


def _coerce_bool_strings(s: pd.Series) -> pd.Series:
    if s.dtype == object:
        vals = set(s.dropna().astype(str).unique())
        if vals and vals.issubset({"True", "False", "true", "false", "1", "0"}):
            return s.astype(str).str.lower().map({"true": 1, "false": 0, "1": 1, "0": 0})
    return s


def _derive_arm(df: pd.DataFrame, config: dict) -> pd.Series:
    if config.get("arm_one_hot"):
        arm = pd.Series(index=df.index, dtype=object)
        # First matching dummy in config order wins; each row should have
        # exactly one hot dummy (validated by the caller via counts).
        for col, arm_key in reversed(list(config["arm_one_hot"].items())):
            arm = pd.Series(np.where(df[col].astype(float) == 1, arm_key, arm), index=df.index, dtype=object)
        return arm
    col = config["arm_col"]
    mapping = {str(k): v for k, v in config["arm_map"].items()}
    return df[col].astype(str).map(mapping)


def load_experiment(input_path, config: dict):
    """Returns (df_with__arm_and_derived, quality_rows, metadata).

    quality_rows: list of {"check":..., "value":...} dicts.
    metadata: rows/columns/arm counts/provenance counts (no outcome stats).
    """
    df = pd.read_csv(input_path, low_memory=False)
    raw_columns = list(df.columns)
    duplicate_rows = int(len(df) - len(df.drop_duplicates()))
    missing_total = int(df.isna().sum().sum())

    # Metric columns must exist; coerce booleans/numerics.
    metric_cols = [m["column"] for m in config["metrics"].values()]
    for col in metric_cols:
        if col not in df.columns:
            raise ValueError(f"metric column {col!r} not in CSV columns {raw_columns}")
        df[col] = _coerce_bool_strings(df[col])
        coerced = pd.to_numeric(df[col], errors="coerce")
        if coerced.isna().any():
            raise ValueError(f"metric column {col!r} has non-numeric/missing values")
        df[col] = coerced.astype(float)

    for col in config.get("segments", []):
        base = col[:-5] if col.endswith("_band") else col
        if col not in df.columns and base not in df.columns and col not in (config.get("segment_bins") or {}):
            # segment column may be created by segment_bins below; otherwise must exist
            if base not in (config.get("segment_bins") or {}):
                raise ValueError(f"segment column {col!r} not in CSV and not derived by segment_bins")

    # Derived subtraction columns, e.g. age_2006 = 2006 - yob.
    for new_col, spec in (config.get("derived_subtract") or {}).items():
        src, constant = spec[0], float(spec[1])
        df[new_col] = constant - pd.to_numeric(df[src], errors="raise")

    # Segment bins: {col: n_quartile_bins} or {col: {edges, labels}} -> f"{col}_band"
    for col, spec in (config.get("segment_bins") or {}).items():
        band_col = f"{col}_band"
        if band_col in config.get("segments", []):
            target = band_col
        else:
            target = col  # bins replace the source column in-place naming below
            band_col = col
        if isinstance(spec, dict):
            df[band_col] = pd.cut(
                pd.to_numeric(df[col], errors="raise"),
                bins=[float(x) for x in spec["edges"]],
                labels=[str(x) for x in spec["labels"]],
            ).astype(str)
        else:
            n_bins = int(spec)
            df[band_col] = pd.qcut(
                pd.to_numeric(df[col], errors="raise"), q=n_bins, duplicates="drop", labels=False
            )
            df[band_col] = "Q" + (df[band_col].astype(int) + 1).astype(str)

    df["_arm"] = _derive_arm(df, config)
    arms_expected = [config["control_arm"]] + list(config["treatment_arms"])
    observed_arms = sorted(set(df["_arm"].dropna().unique()))
    if df["_arm"].isna().any() or set(observed_arms) != set(arms_expected):
        raise ValueError(
            f"arm mapping produced {observed_arms} (NaN rows: {int(df['_arm'].isna().sum())}); "
            f"expected {arms_expected}"
        )

    quality = [
        {"check": "rows", "value": int(len(df))},
        {"check": "columns", "value": int(len(raw_columns))},
        {"check": "missing_values_total", "value": missing_total},
        {"check": "duplicate_rows", "value": duplicate_rows},
    ]
    for arm in arms_expected:
        quality.append({"check": f"n_{arm}", "value": int((df["_arm"] == arm).sum())})

    shares = config.get("expected_shares") or {}
    if shares:
        obs = [int((df["_arm"] == a).sum()) for a in arms_expected]
        exp = [float(shares[a]) for a in arms_expected]
        # chi-square goodness of fit vs expected shares
        expected = [sum(obs) * e for e in exp]
        chi2 = float(sum((o - e) ** 2 / e for o, e in zip(obs, expected)))
        p = float(math.erfc(math.sqrt(chi2 / 2))) if len(obs) == 2 else None
        if p is not None:
            quality.append({"check": "srm_chi2", "value": chi2})
            quality.append({"check": "srm_p_value", "value": p})

    metadata = {
        "rows": int(len(df)),
        "columns": raw_columns,
        "arms": {a: int((df["_arm"] == a).sum()) for a in arms_expected},
        "input_path": str(input_path),
    }
    return df, quality, metadata

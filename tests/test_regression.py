"""Hillstrom regression gate (Task §6).

The toolkit pipeline must reproduce the pre-refactor Hillstrom results
EXACTLY: reports/primary_results.csv all 6 rows to 1e-9 (in practice bitwise)
and the MEMO decision line identical. Baselines:
  - tests/fixtures/hillstrom_expected_primary.csv (committed copy of the
    legacy root reports/primary_results.csv)
  - root MEMO.md decision line (still committed at repo root)
Skipped if data/raw/hillstrom.csv is absent (fetch via scripts/download.py).
"""

import pathlib

import numpy as np
import pandas as pd
import pytest

from experiment_audit.cli import load_config, run_experiment

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "hillstrom.csv"
EXPECTED = ROOT / "tests" / "fixtures" / "hillstrom_expected_primary.csv"


def decision_line(text: str) -> str:
    for line in text.splitlines():
        if line.startswith("**Ship") or line.startswith("**Do not"):
            return line
    raise AssertionError("no decision line found")


@pytest.mark.skipif(not RAW.exists(), reason="data/raw/hillstrom.csv not fetched")
def test_hillstrom_primary_reproduces_exactly(tmp_path):
    config = load_config(ROOT / "configs" / "hillstrom.yaml")
    out = tmp_path / "hillstrom"
    run_experiment(RAW, config, out)

    expected = pd.read_csv(EXPECTED)
    got = pd.read_csv(out / "reports" / "primary_results.csv")

    assert list(got.columns) == ["metric", "arm", "diff", "ci_low", "ci_high",
                                  "p_value", "n_arm", "n_control"]
    assert len(got) == 6
    assert sorted(got["metric"].unique()) == ["conversion_rate", "spend_per_customer", "visit_rate"]
    assert sorted(got["arm"].unique()) == ["mens", "womens"]
    for col in ["diff", "ci_low", "ci_high", "p_value", "n_arm", "n_control"]:
        assert np.max(np.abs(expected[col].to_numpy(float) - got[col].to_numpy(float))) <= 1e-9, col


@pytest.mark.skipif(not RAW.exists(), reason="data/raw/hillstrom.csv not fetched")
def test_hillstrom_memo_decision_line_identical(tmp_path):
    config = load_config(ROOT / "configs" / "hillstrom.yaml")
    out = tmp_path / "hillstrom"
    run_experiment(RAW, config, out)

    baseline_memo = (ROOT / "MEMO.md").read_text()
    new_memo = (out / "MEMO.md").read_text()
    assert decision_line(new_memo) == decision_line(baseline_memo)
    assert "€7,698.27 per 10,000 customers" in new_memo

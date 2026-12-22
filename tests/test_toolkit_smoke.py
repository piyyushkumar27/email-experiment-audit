"""End-to-end smoke tests on synthetic data + sequential bound references."""

import pathlib

import numpy as np
import pandas as pd
import pytest

from experiment_audit import sequential
from experiment_audit.cli import load_config, run_experiment

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_pocock_bound_references():
    # K=1 reduces to the fixed-horizon z bound; K=4 Pocock ~2.361 (standard tables).
    assert abs(sequential.pocock_bound(0.05, (1.0,)) - 1.959964) < 0.01
    assert abs(sequential.pocock_bound(0.05, (0.25, 0.5, 0.75, 1.0)) - 2.361) < 0.02


def _synthetic(tmp_path, effect):
    rng = np.random.default_rng(3)
    n = 4000
    rows = []
    for arm, mu in [("gate_30", 0.20), ("gate_40", 0.20 + effect)]:
        pre = rng.normal(50, 10, n)
        y = (rng.random(n) < mu).astype(int)
        rows.append(pd.DataFrame({"version": arm, "pre": pre, "retention_7": y,
                                  "retention_1": (rng.random(n) < 0.35).astype(int),
                                  "grp": rng.choice(["A", "B"], n)}))
    df = pd.concat(rows, ignore_index=True)
    path = tmp_path / "synth.csv"
    df.to_csv(path, index=False)
    config = {
        "experiment_id": "synth", "question": "synthetic?", "memo_title": "synthetic",
        "population_noun": "users",
        "dataset_name": "synthetic", "dataset_source": "test fixture",
        "arm_col": "version", "control_arm": "control", "treatment_arms": ["treatment"],
        "arm_map": {"gate_30": "control", "gate_40": "treatment"},
        "arm_labels": {"control": "gate_30 (control)", "treatment": "gate_40 (treatment)"},
        "margin": None,
        "primary_metric": "retention_7", "guardrail_metric": "retention_1",
        "secondary_metric": "",
        "metrics_order": ["retention_7", "retention_1"],
        "metrics": {
            "retention_7": {"column": "retention_7", "kind": "proportion", "format": "pp", "label": "7-day retention"},
            "retention_1": {"column": "retention_1", "kind": "proportion", "format": "pp", "label": "1-day retention"},
        },
        "segments": ["grp"], "covariate": "pre",
        "sequential_looks": [0.5, 1.0],
        "limitations": ["synthetic test only"],
    }
    return path, config


def test_synthetic_pipeline_positive_ships(tmp_path):
    path, config = _synthetic(tmp_path, effect=+0.05)
    out = tmp_path / "out"
    res = run_experiment(path, config, out)
    assert res["decision"]["kind"] == "ship_primary"
    for f in ["DESIGN.md", "MEMO.md", "reports/primary_results.csv",
              "reports/segment_results.csv", "reports/cuped_results.csv",
              "reports/sequential_results.csv", "reports/uplift_results.csv", "site/index.html"]:
        assert (out / f).exists(), f


def test_synthetic_pipeline_negative_no_ship_wording(tmp_path):
    path, config = _synthetic(tmp_path, effect=-0.05)
    out = tmp_path / "out"
    res = run_experiment(path, config, out)
    assert res["decision"]["kind"] == "no_ship"
    memo = (out / "MEMO.md").read_text()
    assert "significantly reduces" in memo


def test_config_parser_hillstrom():
    cfg = load_config(ROOT / "configs" / "hillstrom.yaml")
    assert cfg["treatment_arms"] == ["mens", "womens"]
    assert cfg["arm_map"]["No E-Mail"] == "control"
    assert cfg["metrics"]["spend_per_customer"]["kind"] == "mean"

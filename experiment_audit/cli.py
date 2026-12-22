"""CLI: `python -m experiment_audit run --input X --config Y.yaml --outdir Z`
and `python -m experiment_audit build-site --results R --site-dir site`.

run_experiment implements the fixed pipeline order that protects the
pre-registration discipline:
  1. loader     (CSV/schema/arm mapping/quality — counts only)
  2. prereg     (DESIGN.md written to outdir BEFORE outcome analysis)
  3. stats      (primary/secondary/guardrail comparisons, Holm segments, MDE)
  4. CUPED      (if a pre-period covariate is configured)
  5. sequential (Pocock diagnostic)
  6. uplift     (transformed-outcome per segment, exploratory)
  7. report     (MEMO.md + site/index.html; every number from the CSVs above)

Config format: JSON, or the documented YAML subset used in configs/*.yaml
(scalars, inline lists/dicts, nested block mappings, block lists of scalars).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import pathlib
import shutil
import sys

import numpy as np
import pandas as pd

from . import cuped as cuped_mod
from . import loader, prereg, report, sequential, stats, uplift


# ------------------------------------------------------------------ config io
def _split_top_level(s: str) -> list[str]:
    parts, depth, current, quote = [], 0, "", None
    for ch in s:
        if quote:
            current += ch
            if ch == quote:
                quote = None
            continue
        if ch in "\"'":
            quote = ch
            current += ch
        elif ch in "[{":
            depth += 1
            current += ch
        elif ch in "]}":
            depth -= 1
            current += ch
        elif ch == "," and depth == 0:
            parts.append(current.strip())
            current = ""
        else:
            current += ch
    if current.strip():
        parts.append(current.strip())
    return parts


def _scalar(token: str):
    token = token.strip()
    if token.startswith("[") and token.endswith("]"):
        inner = token[1:-1].strip()
        return [_scalar(p) for p in _split_top_level(inner)] if inner else []
    if token.startswith("{") and token.endswith("}"):
        inner = token[1:-1].strip()
        out = {}
        for part in _split_top_level(inner) if inner else []:
            k, _, v = part.partition(":")
            out[_scalar(k)] = _scalar(v)
        return out
    if len(token) >= 2 and token[0] == token[-1] and token[0] in "\"'":
        return token[1:-1]
    low = token.lower()
    if low in ("true", "yes"):
        return True
    if low in ("false", "no"):
        return False
    if low in ("null", "~", ""):
        return None
    try:
        return int(token)
    except ValueError:
        pass
    try:
        return float(token)
    except ValueError:
        return token


def parse_yaml_subset(text: str) -> dict:
    lines = []
    for raw in text.splitlines():
        if not raw.strip() or raw.strip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        lines.append((indent, raw.strip()))

    def parse_block(idx, base_indent):
        if idx >= len(lines):
            return None, idx
        if lines[idx][1].startswith("- "):
            items = []
            while idx < len(lines) and lines[idx][0] == base_indent and lines[idx][1].startswith("- "):
                items.append(_scalar(lines[idx][1][2:]))
                idx += 1
            return items, idx
        out = {}
        while idx < len(lines) and lines[idx][0] == base_indent and not lines[idx][1].startswith("- "):
            key_token, _, rest = lines[idx][1].partition(":")
            key = _scalar(key_token)
            rest = rest.strip()
            idx += 1
            if rest:
                out[key] = _scalar(rest)
            else:
                if idx < len(lines) and lines[idx][0] > base_indent:
                    out[key], idx = parse_block(idx, lines[idx][0])
                else:
                    out[key] = None
        return out, idx

    result, _ = parse_block(0, lines[0][0] if lines else 0)
    return result or {}


def load_config(path) -> dict:
    path = pathlib.Path(path)
    text = path.read_text()
    if path.suffix == ".json" or text.lstrip().startswith("{"):
        return json.loads(text)
    return parse_yaml_subset(text)


# -------------------------------------------------------------------- pipeline
def _sha256(path) -> str:
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def _md5(path) -> str:
    return hashlib.md5(pathlib.Path(path).read_bytes()).hexdigest()


def run_experiment(input_path, config: dict, outdir) -> dict:
    outdir = pathlib.Path(outdir)
    reports = outdir / "reports"
    site = outdir / "site"
    reports.mkdir(parents=True, exist_ok=True)
    site.mkdir(parents=True, exist_ok=True)

    # 1-2. Load (counts/schema only), then write DESIGN.md BEFORE analysis.
    df, quality_rows, metadata = loader.load_experiment(input_path, config)
    (outdir / "DESIGN.md").write_text(prereg.generate_design(config, metadata))

    control_arm = config["control_arm"]
    treatments = list(config["treatment_arms"])
    metrics = config["metrics"]
    metric_order = list(config.get("metrics_order", list(metrics.keys())))
    control_df = df[df["_arm"] == control_arm]

    def treat_df(arm):
        return df[df["_arm"] == arm]

    # 3. Primary/secondary/guardrail comparisons + power.
    primary_rows, power_rows = [], []
    for arm in treatments:
        tdf = treat_df(arm)
        for mkey in metric_order:
            mcfg = metrics[mkey]
            row = stats.compare_metric(
                tdf[mcfg["column"]].to_numpy(float),
                control_df[mcfg["column"]].to_numpy(float),
                mcfg["kind"],
            )
            primary_rows.append({
                "metric": mkey, "arm": arm,
                "diff": row["diff"], "ci_low": row["ci_low"], "ci_high": row["ci_high"],
                "p_value": row["p_value"], "n_arm": row["treatment_n"], "n_control": row["control_n"],
                "_se_diff": row["se_diff"], "_control_mean": row["control_mean"],
                "_treatment_mean": row["treatment_mean"],
            })
            power_rows.append({
                "metric": mkey, "arm": arm,
                "mde": stats.mde_from_se(row["se_diff"]),
                "alpha": 0.05, "power": 0.80,
                "control_mean": row["control_mean"],
                "control_n": row["control_n"], "treatment_n": row["treatment_n"],
                "se_diff": row["se_diff"],
            })

    # Segments (within-segment vs control, all metrics), Holm across family.
    seg_rows = []
    for seg_col in config.get("segments", []):
        for value in sorted(df[seg_col].astype(str).unique()):
            mask = df[seg_col].astype(str) == value
            seg_control = control_df[mask.loc[control_df.index]]
            for arm in treatments:
                seg_treat = treat_df(arm)[mask.loc[treat_df(arm).index]] if arm in set(df["_arm"]) else None
                # simpler & equivalent: subset df directly
                seg_treat = df[(df["_arm"] == arm) & mask]
                seg_control = df[(df["_arm"] == control_arm) & mask]
                if len(seg_treat) < 30 or len(seg_control) < 30:
                    continue
                for mkey in metric_order:
                    mcfg = metrics[mkey]
                    row = stats.compare_metric(
                        seg_treat[mcfg["column"]].to_numpy(float),
                        seg_control[mcfg["column"]].to_numpy(float),
                        mcfg["kind"],
                    )
                    seg_rows.append({
                        "segment_col": seg_col, "segment": str(value), "arm": arm,
                        "metric": mkey, "diff": row["diff"],
                        "ci_low": row["ci_low"], "ci_high": row["ci_high"],
                        "p_value": row["p_value"],
                        "control_mean": row["control_mean"],
                        "treatment_mean": row["treatment_mean"],
                        "control_n": row["control_n"], "treatment_n": row["treatment_n"],
                    })
    if seg_rows:
        for r, adj in zip(seg_rows, stats.holm_adjust([r["p_value"] for r in seg_rows])):
            r["p_holm"] = adj

    # 4. CUPED on the primary metric if a pre-period covariate is configured.
    cuped_rows = []
    covariate = config.get("covariate") or None
    primary_key = config["primary_metric"]
    if covariate:
        pcol = metrics[primary_key]["column"]
        for arm in treatments:
            res = cuped_mod.cuped_compare(
                treat_df(arm)[pcol].to_numpy(float), treat_df(arm)[covariate].to_numpy(float),
                control_df[pcol].to_numpy(float), control_df[covariate].to_numpy(float),
            )
            cuped_rows.append({"metric": primary_key, "arm": arm, **res})

    # 5. Sequential (Pocock) diagnostic on cumulative sample fractions.
    fractions = [float(f) for f in config.get("sequential_looks", [0.25, 0.5, 0.75, 1.0])]
    seq_rows, seq_by_arm = [], {}
    pcol = metrics[primary_key]["column"]
    pkind = metrics[primary_key]["kind"]
    for arm in treatments:
        zs = []
        t_all = treat_df(arm)
        for frac in fractions:
            nt = max(1, int(math.ceil(frac * len(t_all))))
            nc = max(1, int(math.ceil(frac * len(control_df))))
            row = stats.compare_metric(
                t_all[pcol].to_numpy(float)[:nt], control_df[pcol].to_numpy(float)[:nc], pkind
            )
            zs.append(row["diff"] / row["se_diff"] if row["se_diff"] else 0.0)
        ev = sequential.evaluate_looks(zs, fractions)
        seq_by_arm[arm] = ev
        for look in ev["looks"]:
            seq_rows.append({"arm": arm, "metric": primary_key, **look, "method": ev["method"]})

    # 6. Uplift (exploratory) on the primary metric.
    uplift_df = uplift.segment_uplift(df, config, primary_key)

    # Bayesian posterior summaries for the primary metric.
    bayes_rows = []
    for arm in treatments:
        tdf = treat_df(arm)
        if pkind == "proportion":
            b = stats.bayes_prop_diff(
                int(control_df[pcol].sum()), len(control_df),
                int(tdf[pcol].sum()), len(tdf),
            )
        else:
            b = stats.bayes_mean_diff(
                float(control_df[pcol].mean()), float(control_df[pcol].var(ddof=1)), len(control_df),
                float(tdf[pcol].mean()), float(tdf[pcol].var(ddof=1)), len(tdf),
            )
        bayes_rows.append({"metric": primary_key, "arm": arm, **b})

    # Arm summary.
    arm_summary = []
    for arm in [control_arm] + treatments:
        sub = df[df["_arm"] == arm]
        row = {"arm": arm, "label": report.arm_label(config, arm), "n": int(len(sub))}
        for mkey in metric_order:
            row[mkey] = float(sub[metrics[mkey]["column"]].mean())
        arm_summary.append(row)

    # Quality completion (segment comparison count used by memo/site).
    quality_rows = list(quality_rows) + [
        {"check": "segment_comparisons", "value": int(len(seg_rows))}
    ]
    quality_dict = {r["check"]: r["value"] for r in quality_rows}

    # Decision (pre-registered rule).
    decision = report.make_decision(config, primary_rows)

    # ---- write reports/*.csv (Hillstrom primary schema is pinned) ----
    primary_out = pd.DataFrame(primary_rows)[[
        "metric", "arm", "diff", "ci_low", "ci_high", "p_value", "n_arm", "n_control"
    ]]
    primary_out.to_csv(reports / "primary_results.csv", index=False)
    pd.DataFrame(seg_rows).to_csv(reports / "segment_results.csv", index=False)
    pd.DataFrame(power_rows).to_csv(reports / "power.csv", index=False)
    pd.DataFrame(quality_rows).to_csv(reports / "quality.csv", index=False)
    pd.DataFrame(arm_summary).to_csv(reports / "arm_summary.csv", index=False)
    cuped_cols = ["metric", "arm", "theta", "covariate_mean_control", "variance_reduction_pct",
                  "raw_diff", "raw_ci_low", "raw_ci_high", "raw_p_value",
                  "cuped_diff", "cuped_ci_low", "cuped_ci_high", "cuped_p_value"]
    pd.DataFrame(cuped_rows, columns=cuped_cols).to_csv(reports / "cuped_results.csv", index=False)
    pd.DataFrame(seq_rows).to_csv(reports / "sequential_results.csv", index=False)
    uplift_df.to_csv(reports / "uplift_results.csv", index=False)
    pd.DataFrame(bayes_rows).to_csv(reports / "bayes_results.csv", index=False)

    # ---- memo + site payload + page ----
    bundle = {
        "quality": quality_dict,
        "quality_rows": quality_rows,
        "primary": primary_rows,
        "segments": seg_rows,
        "power": power_rows,
        "cuped": cuped_rows,
        "sequential": {
            "bound": seq_by_arm[treatments[0]]["bound"] if treatments else 0.0,
            "fractions": fractions,
            "by_arm": seq_by_arm,
        },
        "uplift": uplift_df.to_dict(orient="records") if len(uplift_df) else [],
        "arm_summary": arm_summary,
        "decision": decision,
        "source": {
            "file": str(input_path),
            "sha256": _sha256(input_path),
            "md5": _md5(input_path),
        },
    }
    (outdir / "MEMO.md").write_text(report.build_memo(config, bundle))

    payload = {
        "experiment_id": config.get("experiment_id"),
        "title": config.get("memo_title"),
        "question": config.get("question"),
        "dataset": config.get("dataset_name"),
        "source": bundle["source"],
        "quality": quality_dict,
        "arms": {r["arm"]: r for r in arm_summary},
        "arm_labels": config.get("arm_labels", {}),
        "primary_results": [{k: r[k] for k in
                              ["metric", "arm", "diff", "ci_low", "ci_high", "p_value", "n_arm", "n_control"]}
                             for r in primary_rows],
        "decision": decision,
    }
    (site / "data.json").write_text(json.dumps(payload, indent=2) + "\n")
    (site / "index.html").write_text(report.build_site_html(config, bundle))

    print(f"experiment: {config.get('experiment_id')}  rows={metadata['rows']:,}  "
          f"arms={metadata['arms']}")
    for r in primary_rows:
        if r["metric"] == primary_key:
            print(f"  primary {r['arm']}: diff={r['diff']:+.6f} "
                  f"95% CI [{r['ci_low']:+.6f}, {r['ci_high']:+.6f}] p={r['p_value']:.4g}")
    print(f"decision: {decision['kind']} — {decision['headline']}")
    print(f"wrote {outdir}/DESIGN.md, MEMO.md, reports/*.csv, site/index.html")
    return {"decision": decision, "metadata": metadata, "outdir": str(outdir)}


# ------------------------------------------------------------------ site index
def build_site(results_dir, site_dir) -> dict:
    results_dir = pathlib.Path(results_dir)
    site_dir = pathlib.Path(site_dir)
    dest_root = site_dir / "experiments"
    dest_root.mkdir(parents=True, exist_ok=True)
    entries = []
    for exp_dir in sorted(p for p in results_dir.iterdir() if p.is_dir()):
        data_json = exp_dir / "site" / "data.json"
        index_html = exp_dir / "site" / "index.html"
        if not data_json.exists() or not index_html.exists():
            continue
        exp_id = exp_dir.name
        payload = json.loads(data_json.read_text())
        dest = dest_root / exp_id
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(index_html, dest / "index.html")
        shutil.copyfile(data_json, dest / "data.json")
        decision = payload.get("decision", {})
        arms = payload.get("arms", {})
        n_total = int(payload.get("quality", {}).get("rows", 0))
        # primary summary for the recommended / first treatment arm
        prim = [r for r in payload.get("primary_results", [])]
        summary = ""
        if prim:
            r = prim[0]
            summary = f"{r['arm']}: diff={r['diff']:+.4f} [{r['ci_low']:+.4f}, {r['ci_high']:+.4f}]"
        entries.append({
            "label": payload.get("title") or exp_id,
            "dataset": payload.get("dataset") or "",
            "arms": ", ".join(arms.keys()),
            "n": n_total,
            "primary_summary": summary,
            "decision_headline": decision.get("headline", ""),
            "href": f"experiments/{exp_id}/",
        })
    if not entries:
        raise SystemExit(f"no experiment results with site/ found under {results_dir}")
    (site_dir / "experiments.html").write_text(report.build_index_page(entries))
    print(f"wrote {site_dir}/experiments.html ({len(entries)} experiments) and per-experiment pages under {dest_root}")
    return {"entries": entries}


# ------------------------------------------------------------------------ cli
def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="experiment_audit")
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="run the pre-registered audit pipeline on one dataset")
    p_run.add_argument("--input", required=True, help="input CSV path")
    p_run.add_argument("--config", required=True, help="config YAML/JSON path")
    p_run.add_argument("--outdir", required=True, help="output directory (DESIGN.md, reports/, MEMO.md, site/)")

    p_idx = sub.add_parser("build-site", help="build multi-experiment index + copy per-experiment pages into site/")
    p_idx.add_argument("--results", required=True, help="directory containing per-experiment result dirs")
    p_idx.add_argument("--site-dir", required=True, help="site/ directory to populate (experiments.html + experiments/<id>/)")

    args = parser.parse_args(argv)
    if args.command == "run":
        config = load_config(args.config)
        run_experiment(args.input, config, args.outdir)
    elif args.command == "build-site":
        build_site(args.results, args.site_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())

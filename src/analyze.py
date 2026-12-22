"""Reproducible analysis for EMAIL-2026-014.

Run:  python3 src/analyze.py

Reads config/preregistration.json (the frozen decision rules) and
data/email_experiment.csv, runs data-quality / SRM checks, estimates the
primary metric, secondaries (Holm-adjusted), guardrails (non-inferiority
margins), pre-specified subgroups and sensitivities, applies the
pre-registered decision rule, and writes tables + figures to outputs/.

Standard library only.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stats  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "preregistration.json"
DATA_PATH = ROOT / "data" / "email_experiment.csv"
TABLES = ROOT / "outputs" / "tables"
FIGURES = ROOT / "outputs" / "figures"


# ---------------------------------------------------------------- helpers
def load_rows(path: Path) -> list[dict]:
    with path.open(newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for k in ("delivered", "bounced_hard", "opened", "clicked", "converted",
                  "unsubscribed", "spam_complaint", "suspected_bot_click"):
            r[k] = int(r[k])
    return rows


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def metric_counts(rows, numerator, denominator):
    """(events, denominator_n) for rows satisfying denominator predicate."""
    den = [r for r in rows if denominator(r)]
    events = sum(1 for r in den if numerator(r))
    return events, len(den)


def result(label, a_events, a_n, b_events, b_n, family, margin_pp=None):
    z, p = stats.two_proportion_ztest(a_events, a_n, b_events, b_n)
    lo, hi = stats.newcombe_interval(a_events, a_n, b_events, b_n)
    rr, rr_lo, rr_hi = stats.relative_risk_interval(a_events, a_n, b_events, b_n)
    row = {
        "metric": label,
        "family": family,
        "a_n": a_n, "a_events": a_events, "a_rate_pct": 100 * a_events / a_n if a_n else None,
        "b_n": b_n, "b_events": b_events, "b_rate_pct": 100 * b_events / b_n if b_n else None,
        "diff_pp": 100 * (b_events / b_n - a_events / a_n) if a_n and b_n else None,
        "diff_ci_low_pp": 100 * lo,
        "diff_ci_high_pp": 100 * hi,
        "relative_risk": rr,
        "relative_risk_ci_low": rr_lo,
        "relative_risk_ci_high": rr_hi,
        "uplift_pct": 100 * (rr - 1) if rr == rr else None,
        "z": z, "p_value": p,
    }
    if margin_pp is not None:
        row["margin_pp"] = margin_pp
        row["guardrail_pass"] = (100 * hi) < margin_pp
    return row


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        return
    fields: list[str] = []
    for r in rows:
        for k in r:
            if k not in fields:
                fields.append(k)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in fields})


def fmt(v, nd=3):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "n/a"
    return f"{v:.{nd}f}"


# ------------------------------------------------------------------- svg
def svg_open(width, height, title):
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="sans-serif">',
        "<style>.t{font-size:13px;fill:#222}.s{font-size:11px;fill:#555}"
        ".h{font-size:17px;font-weight:bold;fill:#111}</style>",
        f'<text x="20" y="26" class="h">{title}</text>',
    ]


def save_svg(path: Path, parts: list[str], width, height):
    body = "\n".join(parts + [f'<text x="20" y="{height - 8}" class="s">EMAIL-2026-014 · synthetic illustrative data · fixed-horizon analysis</text>', "</svg>"])
    path.write_text(body, encoding="utf-8")


def chart_primary_ci(primary, min_worth_pp, mde_pp):
    lo, hi, diff = primary["diff_ci_low_pp"], primary["diff_ci_high_pp"], primary["diff_pp"]
    xmin, xmax = min(-0.15, lo - 0.1), max(hi, mde_pp) + 0.18
    W, H, x0, x1, y = 760, 250, 70, 720, 130

    def X(v):
        return x0 + (v - xmin) / (xmax - xmin) * (x1 - x0)

    p = svg_open(W, H, "Primary metric: CTR difference (B - A), percentage points")
    p.append(f'<text x="{x0}" y="52" class="t">Newcombe 95% CI · zero = no effect · vertical refs: minimum worthwhile (+{min_worth_pp:.2f}pp) and design MDE (+{mde_pp:.2f}pp)</text>')
    for v in [xmin, 0.0, min_worth_pp, mde_pp, xmax]:
        p.append(f'<line x1="{X(v):.1f}" y1="80" x2="{X(v):.1f}" y2="170" stroke="#bbb" stroke-width="1"/>')
        p.append(f'<text x="{X(v):.1f}" y="190" text-anchor="middle" class="s">{v:+.2f}pp</text>')
    p.append(f'<line x1="{X(0):.1f}" y1="75" x2="{X(0):.1f}" y2="175" stroke="#333" stroke-width="2"/>')
    p.append(f'<line x1="{X(min_worth_pp):.1f}" y1="75" x2="{X(min_worth_pp):.1f}" y2="175" stroke="#777" stroke-dasharray="5,3"/>')
    p.append(f'<line x1="{X(mde_pp):.1f}" y1="75" x2="{X(mde_pp):.1f}" y2="175" stroke="#777" stroke-dasharray="5,3"/>')
    p.append(f'<line x1="{X(lo):.1f}" y1="{y}" x2="{X(hi):.1f}" y2="{y}" stroke="#1f5fa6" stroke-width="4"/>')
    p.append(f'<circle cx="{X(diff):.1f}" cy="{y}" r="7" fill="#1f5fa6"/>')
    p.append(f'<text x="{X(diff):.1f}" y="{y - 16}" text-anchor="middle" class="t">B-A = {diff:+.2f}pp</text>')
    p.append(f'<text x="{x0}" y="{y + 45}" class="s">95% CI [{lo:+.2f}, {hi:+.2f}]pp · two-sided p = {primary["p_value"]:.3f} · CI includes 0 but extends above the minimum worthwhile effect → pre-registered verdict: replicate, do not ship on this evidence</text>')
    save_svg(FIGURES / "primary_effect_ci.svg", p, W, H)


def chart_funnel(label_rates):
    W, H = 760, 345
    p = svg_open(W, H, "Funnel: % of delivered emails")
    p.append('<text x="20" y="52" class="t">Delivered → opened (diagnostic, MPP-inflated) → clicked → converted</text>')
    y = 90
    colors = {"A": "#8aa6c1", "B": "#1f5fa6"}
    for stage, ra, rb in label_rates:
        p.append(f'<text x="20" y="{y + 24}" class="t">{stage}</text>')
        y += 6
        for variant, rate in (("A", ra), ("B", rb)):
            w = max(2.0, rate / 100.0 * 520)
            p.append(f'<rect x="170" y="{y}" width="{w:.1f}" height="13" fill="{colors[variant]}"/>')
            p.append(f'<text x="{170 + w + 8:.1f}" y="{y + 11}" class="s">{variant} {rate:.2f}%</text>')
            y += 16
        y += 14
    save_svg(FIGURES / "funnel.svg", p, W, H)


def chart_forest(rows_for_plot):
    W, H = 760, 320
    vals = [r["diff_pp"] for r in rows_for_plot] + [r["diff_ci_low_pp"] for r in rows_for_plot] + [r["diff_ci_high_pp"] for r in rows_for_plot]
    xmin, xmax = math.floor(min(vals) * 10) / 10 - 0.1, math.ceil(max(vals) * 10) / 10 + 0.15
    x0, x1 = 200, 530

    def X(v):
        return x0 + (v - xmin) / (xmax - xmin) * (x1 - x0)

    p = svg_open(W, H, "CTR difference by tenure segment (exploratory)")
    p.append('<text x="20" y="52" class="t">Pre-specified subgroups · 95% Newcombe CIs · segment effects are hypothesis-generating only</text>')
    p.append(f'<line x1="{X(0):.1f}" y1="70" x2="{X(0):.1f}" y2="{H - 60}" stroke="#333" stroke-width="2"/>')
    y = 92
    for r in rows_for_plot:
        p.append(f'<text x="20" y="{y + 4}" class="t">{r["subgroup"]}</text>')
        p.append(f'<line x1="{X(r["diff_ci_low_pp"]):.1f}" y1="{y}" x2="{X(r["diff_ci_high_pp"]):.1f}" y2="{y}" stroke="#1f5fa6" stroke-width="3"/>')
        p.append(f'<circle cx="{X(r["diff_pp"]):.1f}" cy="{y}" r="5" fill="#1f5fa6"/>')
        p.append(f'<text x="{X(r["diff_ci_high_pp"]) + 10:.1f}" y="{y + 4}" class="s">{r["diff_pp"]:+.2f}pp [{r["diff_ci_low_pp"]:+.2f}, {r["diff_ci_high_pp"]:+.2f}]</text>')
        y += 42
    save_svg(FIGURES / "subgroup_forest.svg", p, W, H)


# ------------------------------------------------------------------- main
def main() -> None:
    TABLES.mkdir(parents=True, exist_ok=True)
    FIGURES.mkdir(parents=True, exist_ok=True)
    config = json.loads(CONFIG_PATH.read_text())
    rows = load_rows(DATA_PATH)
    a_all = [r for r in rows if r["variant"] == "A"]
    b_all = [r for r in rows if r["variant"] == "B"]
    delivered = lambda r: r["delivered"] == 1  # noqa: E731

    # ---- data-quality & SRM checks -------------------------------------
    ids = [r["user_id"] for r in rows]
    checks = []
    def check(name, passed, detail, critical=True):
        checks.append({"check": name, "critical": critical, "status": "PASS" if passed else "FAIL", "detail": detail})

    check("unique user_id", len(ids) == len(set(ids)), f"{len(ids)} rows, {len(set(ids))} unique ids")
    check("variant coding", {r["variant"] for r in rows} == {"A", "B"}, f"values={sorted({r['variant'] for r in rows})}")
    check("clicked only if delivered", all(r["clicked"] == 0 or r["delivered"] == 1 for r in rows), "0 violations" if all(r["clicked"] == 0 or r["delivered"] == 1 for r in rows) else "violations found")
    check("opened only if delivered", all(r["opened"] == 0 or r["delivered"] == 1 for r in rows), "0 violations" if all(r["opened"] == 0 or r["delivered"] == 1 for r in rows) else "violations found")
    check("unsubscribe/spam only if delivered", all((r["unsubscribed"] == 0 and r["spam_complaint"] == 0) or r["delivered"] == 1 for r in rows), "0 violations" if all((r["unsubscribed"] == 0 and r["spam_complaint"] == 0) or r["delivered"] == 1 for r in rows) else "violations found")
    check("bounced_hard == 1 - delivered", all(r["bounced_hard"] == 1 - r["delivered"] for r in rows), "holds for all rows" if all(r["bounced_hard"] == 1 - r["delivered"] for r in rows) else "mismatches found")
    check("bot flag only if clicked", all(r["suspected_bot_click"] == 0 or r["clicked"] == 1 for r in rows), "0 violations" if all(r["suspected_bot_click"] == 0 or r["clicked"] == 1 for r in rows) else "violations found")
    over = [r for r in rows if r["hours_to_click"] not in ("", None) and float(r["hours_to_click"]) > 168]
    check("clicks inside 7-day attribution window", not over, f"{len(over)} clicks beyond 168h")

    chi2, df, srm_p = stats.chi_square_gof([len(a_all), len(b_all)], config["randomization"]["allocation"])
    check("sample ratio mismatch (SRM), assigned 50/50", srm_p >= 0.001,
          f"A={len(a_all)} B={len(b_all)} chi2={chi2:.3f} df={df} p={srm_p:.4f} (fail threshold p<0.001)")

    # covariate balance (diagnostic, non-critical)
    for field in ("segment", "mail_client", "device"):
        cats = sorted({r[field] for r in rows})
        worst = 0.0
        for c in cats:
            pa = sum(1 for r in a_all if r[field] == c) / len(a_all)
            pb = sum(1 for r in b_all if r[field] == c) / len(b_all)
            worst = max(worst, abs(pb - pa) * 100)
        check(f"balance: {field}", worst < 1.0, f"max |B-A| share = {worst:.2f}pp across {cats}", critical=False)

    crit_fail = [c for c in checks if c["critical"] and c["status"] == "FAIL"]

    # ---- primary / secondary / guardrails ------------------------------
    pm = config["primary_metric"]
    ae, an = metric_counts(a_all, lambda r: r["clicked"] == 1, delivered)
    be, bn = metric_counts(b_all, lambda r: r["clicked"] == 1, delivered)
    primary = result(pm["name"], ae, an, be, bn, family="primary")

    secondary_defs = [
        ("open_rate_per_delivered", lambda r: r["opened"] == 1, delivered),
        ("click_to_open_rate", lambda r: r["clicked"] == 1 and r["opened"] == 1, lambda r: r["delivered"] == 1 and r["opened"] == 1),
        ("conversion_rate_per_delivered", lambda r: r["converted"] == 1, delivered),
    ]
    secondaries = []
    for name, num, den in secondary_defs:
        ae2, an2 = metric_counts(a_all, num, den)
        be2, bn2 = metric_counts(b_all, num, den)
        secondaries.append(result(name, ae2, an2, be2, bn2, family="secondary"))
    for row, adj in zip(secondaries, stats.holm_adjust([r["p_value"] for r in secondaries])):
        row["p_value_holm"] = adj

    guardrails = []
    for g in config["guardrails"]:
        col = "unsubscribed" if g["name"].startswith("unsubscribe") else "spam_complaint"
        ae3, an3 = metric_counts(a_all, lambda r, c=col: r[c] == 1, delivered)
        be3, bn3 = metric_counts(b_all, lambda r, c=col: r[c] == 1, delivered)
        guardrails.append(result(g["name"], ae3, an3, be3, bn3, family="guardrail", margin_pp=g["margin_pp"]))

    # ---- power / MDE -----------------------------------------------------
    planned_n = stats.sample_size_per_arm(pm["baseline_assumption"], pm["relative_mde"], pm["alpha"], pm["power"])
    achieved_mde = stats.minimum_detectable_effect_pp(primary["a_rate_pct"] / 100, an, bn, pm["alpha"], pm["power"])
    power_row = {
        "metric": pm["name"], "baseline_assumption_pct": 100 * pm["baseline_assumption"],
        "relative_mde_pct": 100 * pm["relative_mde"], "absolute_mde_at_design_pp": 100 * pm["baseline_assumption"] * pm["relative_mde"],
        "alpha": pm["alpha"], "power": pm["power"], "planned_delivered_per_arm": planned_n,
        "target_assigned_per_arm": config["randomization"]["target_assigned_per_arm"],
        "achieved_delivered_per_arm_A": an, "achieved_delivered_per_arm_B": bn,
        "achieved_mde_pp_at_control_rate": 100 * achieved_mde,
        "achieved_mde_relative_pct": 100 * achieved_mde / (primary["a_rate_pct"] / 100),
        "note": "Achieved MDE uses observed control rate; interpret via the CI, not post-hoc observed power.",
    }

    # ---- subgroups (pre-specified, exploratory) --------------------------
    subgroups = []
    segment_counts = {}
    for seg in ["new", "established", "dormant"]:
        sa = [r for r in a_all if r["segment"] == seg]
        sb = [r for r in b_all if r["segment"] == seg]
        ae4, an4 = metric_counts(sa, lambda r: r["clicked"] == 1, delivered)
        be4, bn4 = metric_counts(sb, lambda r: r["clicked"] == 1, delivered)
        row = result(pm["name"], ae4, an4, be4, bn4, family="subgroup_exploratory")
        row = {"subgroup": seg, **{k: v for k, v in row.items() if k != "metric"}}
        subgroups.append(row)
        segment_counts[seg] = ((ae4, an4), (be4, bn4))
    # interaction screens: each segment vs the rest (Wald diff-of-differences)
    interactions = []
    for seg, (sa_c, sb_c) in segment_counts.items():
        ra = [r for r in a_all if r["segment"] != seg]
        rb = [r for r in b_all if r["segment"] != seg]
        rest = (metric_counts(ra, lambda r: r["clicked"] == 1, delivered),
                metric_counts(rb, lambda r: r["clicked"] == 1, delivered))
        z, p = stats.diff_of_differences_ztest((sa_c, sb_c), (rest[0], rest[1]))
        interactions.append({"subgroup": f"{seg} vs rest", "z": z, "p_value": p,
                             "note": "exploratory Wald interaction screen; no multiplicity correction; hypothesis-generating only"})

    # ---- sensitivities ----------------------------------------------------
    def primary_with(row_filter, bot_zero=False):
        def clicks(r):
            if bot_zero and r["suspected_bot_click"] == 1:
                return 0
            return r["clicked"]
        ae5 = sum(clicks(r) for r in a_all if row_filter(r))
        an5 = sum(1 for r in a_all if row_filter(r))
        be5 = sum(clicks(r) for r in b_all if row_filter(r))
        bn5 = sum(1 for r in b_all if row_filter(r))
        return result(pm["name"], ae5, an5, be5, bn5, family="sensitivity")

    sens_bot = primary_with(delivered, bot_zero=True)
    sens_bot["sensitivity"] = "suspected bot clicks set to 0 (events excluded, denominators unchanged)"
    sens_apple = None
    ae6, an6 = metric_counts([r for r in a_all if r["mail_client"] != "apple_mail"],
                             lambda r: r["opened"] == 1, delivered)
    be6, bn6 = metric_counts([r for r in b_all if r["mail_client"] != "apple_mail"],
                             lambda r: r["opened"] == 1, delivered)
    sens_apple = result("open_rate_per_delivered (non-Apple clients only)", ae6, an6, be6, bn6, family="sensitivity")
    sens_apple["sensitivity"] = "open diagnostic excluding Apple Mail (MPP-affected) clients"

    # ---- decision rule (exactly as pre-registered) -----------------------
    min_worth = config["minimum_worthwhile_effect_pp"]
    guard_ok = all(g["guardrail_pass"] for g in guardrails)
    if crit_fail:
        verdict, rationale = "INVALID_DO_NOT_DECIDE", "Critical data-quality/SRM check failed; investigate before any decision."
    elif not guard_ok:
        verdict, rationale = "DO_NOT_SHIP", "Guardrail non-inferiority margin breached (see guardrail_results.csv)."
    elif primary["p_value"] < 0.05 and primary["diff_ci_low_pp"] > 0:
        verdict, rationale = "SHIP", "Primary CI excludes 0 in favour of B and guardrails pass."
    elif primary["diff_ci_high_pp"] < min_worth:
        verdict, rationale = "DO_NOT_SHIP", "Upper CI bound below minimum worthwhile effect: futility region reached; abandon B as designed."
    else:
        verdict, rationale = "EXTEND_REPLICATE", "Primary CI includes 0 but upper bound exceeds the minimum worthwhile effect: inconclusive. Run a fresh powered replication; do not ship on this evidence and do not cherry-pick secondaries/subgroups."

    decision = {
        "experiment_id": config["experiment_id"],
        "verdict": verdict,
        "rationale": rationale,
        "primary_metric": primary["metric"],
        "primary_diff_pp": primary["diff_pp"],
        "primary_ci_pp": [primary["diff_ci_low_pp"], primary["diff_ci_high_pp"]],
        "primary_p_value": primary["p_value"],
        "minimum_worthwhile_effect_pp": min_worth,
        "guardrails_pass": guard_ok,
        "critical_checks_failed": [c["check"] for c in crit_fail],
        "srm_p_value": srm_p,
        "input_files_sha256": {"data/email_experiment.csv": sha256(DATA_PATH), "config/preregistration.json": sha256(CONFIG_PATH), "PREREGISTRATION.md": sha256(ROOT / "PREREGISTRATION.md") if (ROOT / "PREREGISTRATION.md").exists() else None},
        "analysis_date": config["experiment_window"]["analysis_at"],
    }

    # ---- write outputs -----------------------------------------------------
    write_csv(TABLES / "data_quality_checks.csv", checks)
    write_csv(TABLES / "primary_result.csv", [{**primary, "mde_pp_at_design": 100 * pm["baseline_assumption"] * pm["relative_mde"]}])
    write_csv(TABLES / "secondary_results.csv", secondaries)
    write_csv(TABLES / "guardrail_results.csv", guardrails)
    write_csv(TABLES / "subgroup_results.csv", subgroups)
    write_csv(TABLES / "interaction_screens.csv", interactions)
    write_csv(TABLES / "sensitivity_results.csv", [sens_bot, sens_apple])
    write_csv(TABLES / "power_mde.csv", [power_row])
    (ROOT / "outputs" / "decision.json").write_text(json.dumps(decision, indent=2) + "\n")

    mde_pp = 100 * pm["baseline_assumption"] * pm["relative_mde"]
    chart_primary_ci(primary, min_worth, mde_pp)
    def pct(rows_, col, den):
        d = [r for r in rows_ if den(r)]
        return 100 * sum(r[col] for r in d) / len(d) if d else 0.0
    chart_funnel([
        ("Delivered", 100.0, 100.0),
        ("Opened (diagnostic)", pct(a_all, "opened", delivered), pct(b_all, "opened", delivered)),
        ("Clicked (primary numerator)", pct(a_all, "clicked", delivered), pct(b_all, "clicked", delivered)),
        ("Converted", pct(a_all, "converted", delivered), pct(b_all, "converted", delivered)),
    ])
    chart_forest(subgroups + [{"subgroup": "Overall (primary)", **primary}])

    print(f"Experiment {config['experiment_id']}")
    print(f"SRM p={srm_p:.4f} | critical DQ failures={len(crit_fail)}")
    print(f"Primary CTR: A={primary['a_rate_pct']:.3f}% (n={an:,})  B={primary['b_rate_pct']:.3f}% (n={bn:,})")
    print(f"  diff={primary['diff_pp']:+.3f}pp  95% CI [{primary['diff_ci_low_pp']:+.3f}, {primary['diff_ci_high_pp']:+.3f}]pp  "
          f"uplift={primary['uplift_pct']:+.1f}%  p={primary['p_value']:.4f}")
    for r in secondaries:
        print(f"  secondary {r['metric']}: diff={r['diff_pp']:+.3f}pp p={r['p_value']:.4f} Holm p={r['p_value_holm']:.4f}")
    for r in guardrails:
        print(f"  guardrail {r['metric']}: diff={r['diff_pp']:+.4f}pp upper95={r['diff_ci_high_pp']:+.4f}pp margin={r['margin_pp']}pp pass={r['guardrail_pass']}")
    print(f"VERDICT: {verdict} -- {rationale}")
    print(f"Tables -> {TABLES}  Figures -> {FIGURES}  Decision -> outputs/decision.json")


if __name__ == "__main__":
    main()

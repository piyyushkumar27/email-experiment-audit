"""Memo + site rendering for experiment_audit (presentation only).

Every number rendered here comes from the bundle built by cli.run_experiment
(primary/segment/power/quality/CUPED/sequential/uplift rows, themselves
written to reports/*.csv) — nothing is typed by hand. The site template is
the editorial research-brief design first built for the Hillstrom report,
parameterised per dataset (arms, metrics, formats, colours).
"""

from __future__ import annotations

import html
import json

REPO_URL = "https://github.com/piyyushkumar27/email-experiment-audit"
ARM_COLORS_DEFAULT = ["#1F5AA8", "#C25B56", "#0E5A5A", "#B07D2B", "#6A4C93"]


# ---------------------------------------------------------------- formatting
def money(x):
    return f"€{x:,.2f}"


def pp(x):
    return f"{x * 100:+.2f} pp"


def pct(x):
    return f"{x * 100:.2f}%"


def fmt_value(v, fmt):
    """Signed difference formatting by metric format."""
    if fmt == "money":
        return money(v)
    if fmt == "pp":
        return pp(v)
    if fmt == "pct":
        return f"{v * 100:+.2f}%"
    return f"{v:+,.2f}"


def fmt_level(v, fmt):
    """Unsigned level formatting (arm cards / bar labels)."""
    if fmt == "money":
        return money(v)
    if fmt in ("pp", "pct"):
        return pct(v)
    return f"{v:,.2f}"


def fmt_p(p):
    return "p<0.0001" if p < 0.0001 else f"p={p:.4f}"


def clean_segment_value(col, value):
    """'5) $500 - $750' -> '$500–$750' for history_segment; unchanged otherwise."""
    v = str(value)
    if str(col) == "history_segment":
        head, sep, tail = v.partition(") ")
        if sep and head.isdigit():
            v = tail
        v = v.replace(" - ", "–")
    return v


def segment_display(col, value):
    return f"{col} · {clean_segment_value(col, value)}"


def arm_label(config, arm):
    return (config.get("arm_labels") or {}).get(arm, arm)


def arm_color(config, arm):
    colors = config.get("arm_colors") or {}
    if arm in colors:
        return colors[arm]
    if arm == config.get("control_arm"):
        return "#9C9588"
    arms = [config.get("control_arm")] + list(config.get("treatment_arms", []))
    idx = arms.index(arm) - 1 if arm in arms else 0
    return ARM_COLORS_DEFAULT[max(0, idx) % len(ARM_COLORS_DEFAULT)]


# ------------------------------------------------------------------ decision
def make_decision(config: dict, primary_rows: list[dict]) -> dict:
    """Apply the pre-registered tiered rule (see prereg.generate_design)."""
    metrics = config["metrics"]
    primary_key = config["primary_metric"]
    guardrail_key = config.get("guardrail_metric") or ""
    secondary_key = config.get("secondary_metric") or ""
    per = int(config.get("expected_impact_per", 10000))
    noun = config.get("population_noun", "units")

    def find(metric, arm):
        for r in primary_rows:
            if r["metric"] == metric and r["arm"] == arm:
                return r
        return None

    def guardrail_pass(arm):
        if not guardrail_key:
            return True
        g = find(guardrail_key, arm)
        return g is not None and g["ci_high"] >= 0

    def decision_label(arm):
        return (config.get("arm_decision_labels") or {}).get(arm, arm_label(config, arm))

    for arm in config["treatment_arms"]:
        p = find(primary_key, arm)
        if p is not None and p["ci_low"] > 0 and guardrail_pass(arm):
            fmt = metrics[primary_key]["format"]
            label = metrics[primary_key]["label"]
            glabel = metrics[guardrail_key]["label"].replace(" ", "-") if guardrail_key else ""
            guard_sentence = (
                f", and the {glabel} guardrail does not decline significantly." if guardrail_key else "."
            )
            label_phrase = label.replace(" ", "-") if fmt == "money" else label
            sentence = (
                f"The 95% CI on {label_phrase} vs control is "
                f"[{fmt_value(p['ci_low'], fmt)}, {fmt_value(p['ci_high'], fmt)}] "
                f"(point estimate {fmt_value(p['diff'], fmt)}), excluding zero{guard_sentence}"
            )
            if fmt == "money":
                figure = f"€{p['diff'] * per:,.0f}"
                expected = f"Expected impact: about {money(p['diff'] * per)} per {per:,} {noun}."
            else:
                figure = f"{p['diff'] * per:,.0f}"
                expected = (
                    f"Expected impact: about {p['diff'] * per:,.0f} additional {label} "
                    f"outcomes per {per:,} {noun}."
                )
            return {
                "kind": "ship_primary", "arm": arm,
                "headline": f"Ship {decision_label(arm)}",
                "sentence": sentence, "expected_line": expected,
                "figure": figure, "figure_label": f"expected per {per:,} {noun}",
            }

    if secondary_key:
        for arm in config["treatment_arms"]:
            s = find(secondary_key, arm)
            p = find(primary_key, arm)
            if s is not None and s["ci_low"] > 0 and guardrail_pass(arm):
                fmt = metrics[secondary_key]["format"]
                slabel = metrics[secondary_key]["label"]
                plabel = metrics[primary_key]["label"]
                sentence = (
                    f"{slabel[0].upper() + slabel[1:]} lift is {fmt_value(s['diff'], fmt)} "
                    f"(95% CI [{fmt_value(s['ci_low'], fmt)}, {fmt_value(s['ci_high'], fmt)}]), "
                    f"but the {plabel} CI includes zero."
                )
                return {
                    "kind": "ship_secondary", "arm": arm,
                    "headline": f"Ship {decision_label(arm)} as an engagement play only",
                    "sentence": sentence,
                    "expected_line": f"Monitor {plabel}; do not promise revenue.",
                    "figure": f"{s['diff'] * per:,.0f}" if fmt != "money" else f"€{s['diff'] * per:,.0f}",
                    "figure_label": f"expected per {per:,} {noun}",
                }

    # Distinguish "significantly negative" from "inconclusive".
    neg_arm = None
    for arm in config["treatment_arms"]:
        p = find(primary_key, arm)
        if p is not None and p["ci_high"] < 0:
            neg_arm = (arm, p)
            break
    if neg_arm is not None:
        arm, p = neg_arm
        fmt = metrics[primary_key]["format"]
        label = metrics[primary_key]["label"]
        sentence = (
            f"{arm_label(config, arm)} significantly reduces {label}: "
            f"{fmt_value(p['diff'], fmt)} (95% CI [{fmt_value(p['ci_low'], fmt)}, "
            f"{fmt_value(p['ci_high'], fmt)}]), excluding zero on the downside. "
            "Do not ship — the primary metric moves the wrong way."
        )
    else:
        sentence = (
            f"No arm's {metrics[primary_key]['label']} 95% CI excludes zero with a clean "
            "guardrail. The experiment is inconclusive at this sample size — see "
            "'What would change the decision'."
        )
    return {
        "kind": "no_ship", "arm": None,
        "headline": "Do not ship any arm",
        "sentence": sentence,
        "expected_line": "",
        "figure": "—", "figure_label": "no ship recommendation",
    }


# ---------------------------------------------------------------------- memo
def build_memo(config: dict, bundle: dict) -> str:
    metrics = config["metrics"]
    primary_key = config["primary_metric"]
    guardrail_key = config.get("guardrail_metric") or ""
    secondary_key = config.get("secondary_metric") or ""
    qd = bundle["quality"]
    decision = bundle["decision"]
    noun = config.get("population_noun", "units")
    treatments = list(config["treatment_arms"])
    arms_all = [config["control_arm"]] + treatments

    def fmt_for(metric_key, v):
        return fmt_value(v, metrics[metric_key]["format"])

    def find(rows, metric, arm):
        for r in rows:
            if r["metric"] == metric and r["arm"] == arm:
                return r
        return None

    arm_counts = ", ".join(
        f"{(config.get('arm_short') or {}).get(a, a)} {int(qd.get('n_' + a, 0)):,}" for a in arms_all
    )
    arm_labels_joined = ", ".join(arm_label(config, a) for a in arms_all)
    guardrail_phrase = (
        f"guardrail {metrics[guardrail_key]['label']}; " if guardrail_key else ""
    )
    design_line = (
        f"{int(qd['rows']):,} {noun} randomised into {arm_labels_joined}. "
        f"Primary metric pre-registered as {metrics[primary_key]['label']}; "
        f"{guardrail_phrase}decision rule and segment analysis fixed in `DESIGN.md` "
        f"before results were examined."
    )
    dq_line = (
        f"{int(qd['rows']):,} rows; missing values {int(qd['missing_values_total'])}; "
        f"duplicate rows {int(qd['duplicate_rows'])} (identical rows on all columns — "
        f"retained, since the dataset is an experiment and dropping would break "
        f"randomisation); arms — {arm_counts}. No records dropped."
    )

    primary_lines = []
    for arm in treatments:
        r = find(bundle["primary"], primary_key, arm)
        if r is None:
            continue
        primary_lines.append(
            f"- {arm_label(config, arm)}: {fmt_for(primary_key, r['diff'])} "
            f"(95% CI [{fmt_for(primary_key, r['ci_low'])}, {fmt_for(primary_key, r['ci_high'])}], "
            f"{fmt_p(r['p_value'])})"
        )

    sig = [r for r in bundle.get("segments", []) if r.get("p_holm", 1) < 0.05]
    if sig:
        top = sorted(sig, key=lambda r: abs(r["diff"]), reverse=True)[:3]
        seg_lines = "\n".join(
            f"- `{r['segment_col']}={clean_segment_value(r['segment_col'], r['segment'])}`, "
            f"{arm_label(config, r['arm'])}: {r['metric']} difference "
            f"{fmt_for(r['metric'], r['diff'])} "
            f"(95% CI [{fmt_for(r['metric'], r['ci_low'])}, {fmt_for(r['metric'], r['ci_high'])}], "
            f"Holm p={r['p_holm']:.3g})"
            for r in top
        )
        seg_text = (
            f"{len(sig)} segment comparisons survive Holm correction at 0.05. "
            f"Largest effects:\n\n{seg_lines}"
        )
    else:
        seg_text = "No segment comparison survives Holm correction at 0.05 — report as no heterogeneous effect found."

    decision_text = f"**{decision['headline']}.** {decision['sentence']}"
    if decision.get("expected_line"):
        decision_text += f" {decision['expected_line']}"

    # CUPED section
    cuped_rows = bundle.get("cuped", [])
    if cuped_rows:
        cov_name = config.get("covariate") or ""
        cuped_lines = "\n".join(
            f"- {arm_label(config, r['arm'])}: theta={r['theta']:.3f} on `{cov_name}` (control-estimated), "
            f"variance reduction {r['variance_reduction_pct']:.1f}%; raw diff "
            f"{fmt_for(primary_key, r['raw_diff'])} (95% CI [{fmt_for(primary_key, r['raw_ci_low'])}, "
            f"{fmt_for(primary_key, r['raw_ci_high'])}]) -> CUPED diff "
            f"{fmt_for(primary_key, r['cuped_diff'])} (95% CI [{fmt_for(primary_key, r['cuped_ci_low'])}, "
            f"{fmt_for(primary_key, r['cuped_ci_high'])}])."
            for r in cuped_rows
        )
        cuped_section = (
            "## CUPED check\n\n"
            "Covariate-adjusted estimates (theta estimated on control; "
            "fixed-horizon CIs):\n\n" + cuped_lines
        )
    else:
        cuped_section = (
            "## CUPED check\n\n"
            "Not applied: no pre-period covariate configured for this dataset, "
            "so raw fixed-horizon estimates are reported."
        )

    # Sequential section
    seq = bundle.get("sequential") or {}
    if seq.get("by_arm"):
        seq_lines = []
        for arm_name, info in seq["by_arm"].items():
            fc = info.get("first_crossing")
            verdict = (
                f"would first have crossed at look {fc}" if fc
                else "never crossed the bound at any look"
            )
            seq_lines.append(f"- {arm_label(config, arm_name)}: {verdict}.")
        seq_section = (
            "## Sequential check\n\n"
            f"Pocock constant bounds (overall alpha = 0.05, information fractions "
            f"{seq.get('fractions')}, bound c={seq.get('bound', 0):.3f}; method documented in "
            "`experiment_audit.sequential`). The fixed-horizon decision above is unchanged:\n\n"
            + "\n".join(seq_lines)
        )
    else:
        seq_section = "## Sequential check\n\nNot computed."

    # Uplift section (exploratory)
    uplift_rows = bundle.get("uplift", [])
    if uplift_rows:
        sig_u = [r for r in uplift_rows if r.get("p_holm", 1) < 0.05]
        pool = sig_u if sig_u else uplift_rows
        pos = max(pool, key=lambda r: r["uplift"])
        neg = min(pool, key=lambda r: r["uplift"])
        def uline(tag, r):
            return (
                f"- {tag}: {segment_display(r['segment_col'], r['segment'])}, "
                f"{arm_label(config, r['arm'])}: uplift {fmt_for(r['metric'], r['uplift'])} "
                f"(95% CI [{fmt_for(r['metric'], r['ci_low'])}, {fmt_for(r['metric'], r['ci_high'])}], "
                f"Holm p={r.get('p_holm', float('nan')):.3g})"
            )
        up_section = (
            "## Uplift by segment (exploratory)\n\n"
            f"{len(sig_u)} of {len(uplift_rows)} segment uplift estimates survive Holm "
            f"correction. {'Largest Holm-significant' if sig_u else 'Largest observed (not Holm-significant)'} effects:\n\n"
            + uline("Most positive", pos) + "\n" + uline("Most negative", neg)
        )
    else:
        up_section = (
            "## Uplift by segment (exploratory)\n\n"
            "No segment uplift estimates computed (no segment columns configured)."
        )

    # What would change
    power = bundle.get("power", [])
    def mde(metric, arm):
        for r in power:
            if r["metric"] == metric and r["arm"] == arm:
                return r["mde"]
        return None

    first_arm = treatments[0] if treatments else None
    mde_primary = mde(primary_key, first_arm) if first_arm else None
    mde_parts = []
    if mde_primary is not None:
        mde_parts.append(
            f"a {metrics[primary_key]['label']} effect of about "
            f"{fmt_value(mde_primary, metrics[primary_key]['format'])}"
        )
    if secondary_key:
        mde_sec = mde(secondary_key, first_arm) if first_arm else None
        if mde_sec is not None:
            mde_parts.append(
                f"a {metrics[secondary_key]['label']} effect of about "
                f"{fmt_value(mde_sec, metrics[secondary_key]['format'])}"
            )
    guard_sentence = (
        f"A guardrail failure (significant {metrics[guardrail_key]['label']} decline) "
        "would also block any ship recommendation."
        if guardrail_key else "A guardrail failure would also block any ship recommendation."
    )
    change_text = (
        f"At the observed per-arm sample size, the experiment can detect "
        f"{' and '.join(mde_parts)} (α=0.05, power=0.80). An effect half that "
        f"size would need roughly 4× the customers. {guard_sentence}"
    )

    limitations = "\n".join(f"- {x}" for x in config.get("limitations", []))

    memo_title = config.get("memo_title") or config.get("question", "experiment")
    return f"""# Memo: {memo_title}

**Question:** {config.get('question', '')}

**Design:** {design_line}

**Data quality:** {dq_line}

## Primary result ({metrics[primary_key]['label']} vs control)
{chr(10).join(primary_lines)}

## Segment result
{seg_text}

## Decision
{decision_text}

{cuped_section}

{seq_section}

{up_section}

## What would change the decision
{change_text}

## What this cannot tell you
{limitations}
"""


# ------------------------------------------------------------------ site page
CSS = """
:root{
  --paper:#FAF7F2; --card:#FFFFFF; --ink:#1C1A16; --muted:#6F695D; --hairline:#E6DFD2;
  --accent:#0E5A5A;
  --serif:"Iowan Old Style","Palatino Linotype",Georgia,serif;
  --sans:system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
  --mono:ui-monospace,"SF Mono",Menlo,Consolas,monospace;
}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font-family:var(--sans);line-height:1.55}
main{max-width:860px;margin:0 auto;padding:40px 24px 64px}
.mono{font-family:var(--mono);font-variant-numeric:tabular-nums}
.kicker{font-family:var(--mono);font-size:12px;letter-spacing:.14em;color:var(--accent);margin:0 0 16px}
h1{font-family:var(--serif);font-weight:600;font-size:clamp(2rem,6vw,3.3rem);line-height:1.08;margin:0 0 16px}
.subtitle{font-size:1.08rem;color:#3d382e;max-width:46rem;margin:0 0 16px}
.meta{font-size:.92rem;color:var(--muted);margin:0 0 40px}
.meta a{color:var(--accent)}
.decision{background:var(--card);border:1px solid var(--hairline);border-left:4px solid var(--accent);
  border-radius:4px;padding:24px;display:flex;gap:32px;flex-wrap:wrap;align-items:center;margin:0 0 40px}
.decision .main{flex:1 1 320px;min-width:0}
.micro{font-family:var(--mono);font-size:11px;letter-spacing:.16em;color:var(--muted);margin:0 0 8px}
.decision h2{font-family:var(--serif);font-weight:600;font-size:clamp(1.6rem,4vw,2.3rem);line-height:1.15;margin:0 0 12px}
.decision p{margin:0;color:#3d382e}
.figure{text-align:right}
.figure .value{font-family:var(--mono);font-variant-numeric:tabular-nums;font-size:clamp(2.2rem,7vw,3.4rem);line-height:1;color:var(--accent)}
.figure .lab{font-size:.85rem;color:var(--muted);margin-top:8px}
h2.sec{font-family:var(--serif);font-weight:600;font-size:1.5rem;margin:40px 0 16px;padding-bottom:8px;border-bottom:1px solid var(--hairline)}
.sec-label{font-family:var(--mono);font-size:12px;letter-spacing:.14em;color:var(--accent);margin:0 0 4px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:16px}
.card{background:var(--card);border:1px solid var(--hairline);border-radius:4px;padding:16px 24px;text-decoration:none;color:inherit}
.card.muted{color:var(--muted)}
.card h3{font-size:1rem;margin:0 0 12px;display:flex;align-items:center;flex-wrap:wrap;gap:4px}
.card .big{font-size:1.9rem;line-height:1.1;margin:0 0 12px}
.card dl{margin:0}
.card dl>div{display:flex;justify-content:space-between;border-top:1px solid var(--hairline);padding:6px 0;font-size:.92rem}
.card dt{color:var(--muted)} .card dd{margin:0}
.dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:8px;flex:none}
.pill{background:var(--accent);color:#fff;font-family:var(--mono);font-size:10px;letter-spacing:.1em;padding:2px 8px;border-radius:999px;margin-left:8px}
.table-wrap{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:.94rem;background:var(--card);border:1px solid var(--hairline)}
th,td{padding:8px 12px;text-align:left;border-bottom:1px solid var(--hairline);vertical-align:top}
th{font-size:.78rem;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);font-weight:600}
td.num,th.num{text-align:right;white-space:nowrap}
.caption{color:var(--muted);font-size:.9rem;margin:8px 0 0}
figure.chart{background:var(--card);border:1px solid var(--hairline);border-radius:4px;padding:16px 24px;margin:24px 0 0}
figure.chart figcaption{font-family:var(--serif);font-weight:600;font-size:1.05rem;margin-bottom:8px}
figure.chart svg{width:100%;height:auto;display:block}
figure.chart svg text{font-family:var(--mono);font-size:13px;fill:var(--ink)}
figure.chart svg text.lab{font-family:var(--sans);font-size:13px}
.chart-note{color:var(--muted);font-size:.88rem;margin:8px 0 0}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:16px;margin:0 0 24px}
.stat{background:var(--card);border:1px solid var(--hairline);border-radius:4px;padding:16px 24px}
.stat-num{font-size:1.8rem;line-height:1.1}
.stat-lab{color:var(--muted);font-size:.85rem;margin-top:4px}
ul.limits{list-style:none;padding:0;margin:0}
ul.limits li{padding:8px 0 8px 20px;position:relative;border-bottom:1px solid var(--hairline)}
ul.limits li::before{content:"–";position:absolute;left:0;color:var(--muted)}
footer{max-width:860px;margin:0 auto;padding:16px 24px 40px;color:var(--muted);font-size:.87rem;border-top:1px solid var(--hairline)}
footer a{color:var(--accent)}
code{font-family:var(--mono);font-size:.9em}
@media (prefers-reduced-motion: reduce){
  *,*::before,*::after{transition:none!important;animation:none!important;scroll-behavior:auto!important}
}
@media (max-width:480px){
  main{padding:24px 16px 40px}
  .decision{padding:16px}
  .figure{text-align:left}
  .card,.stat,figure.chart{padding:16px}
}
"""

JS = r"""
(function(){
"use strict";
var data = JSON.parse(document.getElementById("chart-data").textContent);
function money(v){ return "€" + Number(v).toFixed(2); }
function pp(v){ return (v >= 0 ? "+" : "") + (v * 100).toFixed(2) + " pp"; }
function pct(v){ return (v >= 0 ? "+" : "") + (v * 100).toFixed(2) + "%"; }
function num(v){ return (v >= 0 ? "+" : "") + Number(v).toLocaleString("en-US",{minimumFractionDigits:2,maximumFractionDigits:2}); }
function plain(v){ return Number(v).toLocaleString("en-US",{minimumFractionDigits:2,maximumFractionDigits:2}); }
function fmtFor(format, signed){
  if (format === "money") return function(v){ return signed ? (v>=0?"+":"") + money(v).replace("€","€") : money(v); };
  if (format === "pp") return pp;
  if (format === "pct") return signed ? pct : function(v){ return (v*100).toFixed(2) + "%"; };
  return signed ? num : plain;
}
function svg(tag, attrs, text){
  var el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (var k in attrs) el.setAttribute(k, attrs[k]);
  if (text != null) el.textContent = text;
  return el;
}
function forest(chart){
  var box = document.getElementById(chart.id); if (!box) return;
  var rows = chart.rows; if (!rows.length) return;
  var f = fmtFor(chart.format, true);
  var vals = [0];
  rows.forEach(function(r){ vals.push(r.ci_low, r.ci_high); });
  var lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals);
  var pad = (hi - lo) * 0.15 || 0.01; lo -= pad; hi += pad;
  var W = 720, x0 = 150, x1 = 500, H = 64 + rows.length * 52;
  function X(v){ return x0 + (v - lo) / (hi - lo) * (x1 - x0); }
  var s = svg("svg", {viewBox:"0 0 " + W + " " + H, role:"img", "aria-label": chart.title});
  s.appendChild(svg("line", {x1:X(0), y1:18, x2:X(0), y2:H-34, stroke:"#6F695D", "stroke-width":1.5}));
  var y = 44;
  rows.forEach(function(r){
    s.appendChild(svg("text", {x:8, y:y+4, "class":"lab"}, r.label));
    s.appendChild(svg("line", {x1:X(r.ci_low), y1:y, x2:X(r.ci_high), y2:y, stroke:r.color, "stroke-width":3}));
    s.appendChild(svg("line", {x1:X(r.ci_low), y1:y-6, x2:X(r.ci_low), y2:y+6, stroke:r.color, "stroke-width":2}));
    s.appendChild(svg("line", {x1:X(r.ci_high), y1:y-6, x2:X(r.ci_high), y2:y+6, stroke:r.color, "stroke-width":2}));
    s.appendChild(svg("circle", {cx:X(r.diff), cy:y, r:5, fill:r.color}));
    s.appendChild(svg("text", {x:X(r.ci_high)+10, y:y+4}, f(r.diff) + " [" + f(r.ci_low) + ", " + f(r.ci_high) + "]"));
    y += 52;
  });
  s.appendChild(svg("text", {x:X(0), y:H-12, "text-anchor":"middle", "class":"lab"}, "no effect (0)"));
  box.appendChild(s);
}
function armBars(chart){
  var box = document.getElementById(chart.id); if (!box) return;
  var rows = chart.rows, W = 720, x0 = 170, x1 = 520, H = 34 + rows.length * 44;
  var f = fmtFor(chart.format, false);
  var max = Math.max.apply(null, rows.map(function(r){ return r.value; })) || 1;
  function X(v){ return x0 + v / max * (x1 - x0); }
  var s = svg("svg", {viewBox:"0 0 " + W + " " + H, role:"img", "aria-label": chart.title});
  var y = 24;
  rows.forEach(function(r){
    s.appendChild(svg("text", {x:8, y:y+16, "class":"lab"}, r.label));
    s.appendChild(svg("rect", {x:x0, y:y, width:Math.max(2, X(r.value)-x0), height:22, fill:r.color}));
    s.appendChild(svg("text", {x:X(r.value)+10, y:y+16}, f(r.value)));
    y += 44;
  });
  box.appendChild(s);
}
function segmentBars(chart){
  var box = document.getElementById(chart.id); if (!box) return;
  var rows = chart.rows; if (!rows.length) return;
  var f = fmtFor(chart.format, true);
  var vals = [0];
  rows.forEach(function(r){ vals.push(r.ci_low, r.ci_high, r.diff); });
  var lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals);
  var pad = (hi - lo) * 0.12 || 0.01; lo -= pad; hi += pad;
  var W = 720, x0 = 230, x1 = 560, H = 64 + rows.length * 36;
  function X(v){ return x0 + (v - lo) / (hi - lo) * (x1 - x0); }
  var s = svg("svg", {viewBox:"0 0 " + W + " " + H, role:"img", "aria-label": chart.title});
  s.appendChild(svg("line", {x1:X(0), y1:16, x2:X(0), y2:H-28, stroke:"#6F695D", "stroke-width":1.5}));
  var y = 40;
  rows.forEach(function(r){
    s.appendChild(svg("text", {x:x0-10, y:y+4, "class":"lab", "text-anchor":"end"}, r.label));
    var bx = Math.min(X(0), X(r.diff)), bw = Math.abs(X(r.diff) - X(0));
    s.appendChild(svg("rect", {x:bx, y:y-9, width:Math.max(2, bw), height:18, fill:r.color}));
    s.appendChild(svg("line", {x1:X(r.ci_low), y1:y, x2:X(r.ci_high), y2:y, stroke:r.color, "stroke-width":2}));
    s.appendChild(svg("line", {x1:X(r.ci_low), y1:y-5, x2:X(r.ci_low), y2:y+5, stroke:r.color, "stroke-width":2}));
    s.appendChild(svg("line", {x1:X(r.ci_high), y1:y-5, x2:X(r.ci_high), y2:y+5, stroke:r.color, "stroke-width":2}));
    s.appendChild(svg("text", {x:X(r.ci_high)+8, y:y+4}, f(r.diff)));
    y += 36;
  });
  box.appendChild(s);
}
(data.forests || []).forEach(forest);
if (data.arm_bars) armBars(data.arm_bars);
if (data.segments) segmentBars(data.segments);
})();
"""


def _dot(config, arm):
    return f'<span class="dot" style="background:{arm_color(config, arm)}" aria-hidden="true"></span>'


def build_site_html(config: dict, bundle: dict) -> str:
    esc = html.escape
    metrics = config["metrics"]
    primary_key = config["primary_metric"]
    guardrail_key = config.get("guardrail_metric") or ""
    secondary_key = config.get("secondary_metric") or ""
    decision = bundle["decision"]
    qd = bundle["quality"]
    noun = config.get("population_noun", "units")
    arms_all = [config["control_arm"]] + list(config["treatment_arms"])
    title = config.get("memo_title") or config.get("question", "Experiment")
    h1 = title[0].upper() + title[1:] if title else "Experiment"

    def fmt_for(metric_key, v):
        return fmt_value(v, metrics[metric_key]["format"])

    def fmt_level_for(metric_key, v):
        return fmt_level(v, metrics[metric_key]["format"])

    guardrail_phrase = (
        f", {metrics[guardrail_key]['label']} the guardrail," if guardrail_key else ","
    )
    subtitle = (
        f"{int(qd['rows']):,} {noun} were randomised into "
        f"{', '.join(arm_label(config, a) for a in arms_all)}. "
        f"{metrics[primary_key]['label'].capitalize()} was the pre-registered primary metric"
        f"{guardrail_phrase} and both the decision rule and segment analysis were fixed in "
        f'<a href="{REPO_URL}/blob/main/DESIGN.md">DESIGN.md</a> before results were examined.'
    )

    # cards
    cards = []
    for a in bundle.get("arm_summary", []):
        arm = a["arm"]
        pill = (
            '<span class="pill">RECOMMENDED</span>'
            if decision.get("arm") == arm and decision.get("kind") != "no_ship" else ""
        )
        muted = " muted" if arm == config["control_arm"] else ""
        dl_rows = "".join(
            f'<div><dt>{esc(metrics[m]["label"])}</dt>'
            f'<dd class="mono">{fmt_level_for(m, a[m])}</dd></div>'
            for m in config.get("metrics_order", list(metrics.keys()))
        )
        cards.append(
            f'<article class="card{muted}"><h3>{_dot(config, arm)}{esc(arm_label(config, arm))}{pill}</h3>'
            f'<div class="big mono">{fmt_level_for(primary_key, a[primary_key])}</div>'
            f'<dl><div><dt>{esc(noun.capitalize())}</dt><dd class="mono">{int(a["n"]):,}</dd></div>{dl_rows}</dl></article>'
        )

    # primary table
    prows = []
    for r in bundle["primary"]:
        prows.append(
            f'<tr><td>{_dot(config, r["arm"])}{esc(arm_label(config, r["arm"]))}</td>'
            f'<td>{esc(r["metric"])}</td>'
            f'<td class="num mono">{fmt_for(r["metric"], r["diff"])}</td>'
            f'<td class="num mono">[{fmt_for(r["metric"], r["ci_low"])}, {fmt_for(r["metric"], r["ci_high"])}]</td>'
            f'<td class="num mono">{fmt_p(r["p_value"])}</td></tr>'
        )

    # segment table (top 10 by |diff| among Holm-significant, as before)
    seg_rows_all = bundle.get("segments", [])
    sig = [r for r in seg_rows_all if r.get("p_holm", 1) < 0.05]
    if sig:
        top = sorted(sig, key=lambda r: abs(r["diff"]), reverse=True)[:10]
        srows = "".join(
            f'<tr><td>{esc(segment_display(r["segment_col"], r["segment"]))}</td>'
            f'<td>{_dot(config, r["arm"])}{esc(arm_label(config, r["arm"]))}</td>'
            f'<td>{esc(r["metric"])}</td>'
            f'<td class="num mono">{fmt_for(r["metric"], r["diff"])}</td>'
            f'<td class="num mono">[{fmt_for(r["metric"], r["ci_low"])}, {fmt_for(r["metric"], r["ci_high"])}]</td>'
            f'<td class="num mono">{r["p_holm"]:.3g}</td></tr>'
            for r in top
        )
        seg_intro = (
            f"<p>{len(sig)} segment comparisons survive Holm correction at 0.05. "
            f"Largest effects (exploratory — see DESIGN.md):</p>"
        )
        seg_table = (
            '<div class="table-wrap"><table><thead><tr><th>Segment</th><th>Arm</th><th>Metric</th>'
            '<th class="num">Difference</th><th class="num">95% CI</th><th class="num">Holm p</th>'
            f'</tr></thead><tbody>{srows}</tbody></table></div>'
        )
    else:
        seg_intro = "<p>No segment comparison survives Holm correction at 0.05 — report as no heterogeneous effect found.</p>"
        seg_table = ""

    # power table (primary + secondary metrics)
    power_metrics = [primary_key] + ([secondary_key] if secondary_key else ([guardrail_key] if guardrail_key else []))
    pw_rows = "".join(
        f'<tr><td>{_dot(config, r["arm"])}{esc(arm_label(config, r["arm"]))}</td>'
        f'<td>{esc(r["metric"])}</td>'
        f'<td class="num mono">{fmt_for(r["metric"], r["mde"])}</td>'
        f'<td class="num mono">{int(r["control_n"]):,}</td><td class="num mono">{int(r["treatment_n"]):,}</td></tr>'
        for r in bundle.get("power", []) if r["metric"] in power_metrics
    )

    # quality
    def qint(name):
        return int(qd.get(name, 0))

    stat_strip = "".join(
        f'<div class="stat"><div class="stat-num mono">{value}</div><div class="stat-lab">{label}</div></div>'
        for label, value in [
            ("rows", f"{qint('rows'):,}"),
            ("missing values", f"{qint('missing_values_total'):,}"),
            ("duplicate rows", f"{qint('duplicate_rows'):,}"),
            ("segment comparisons", f"{qint('segment_comparisons'):,}"),
        ]
    )
    qrows = "".join(
        f'<tr><td>{esc(str(r["check"]))}</td><td class="num mono">{float(r["value"]):,.4g}</td></tr>'
        for r in bundle.get("quality_rows", [])
    )

    # charts (embedded JSON; no network fetch)
    def forest_rows(metric_key):
        return [
            {"arm": r["arm"], "label": arm_label(config, r["arm"]).split(" (")[0],
             "color": arm_color(config, r["arm"]), "diff": r["diff"],
             "ci_low": r["ci_low"], "ci_high": r["ci_high"]}
            for r in bundle["primary"] if r["metric"] == metric_key
        ]

    forests = [{
        "id": "chart-primary-forest",
        "title": f"{metrics[primary_key]['label']} — difference vs control (95% CI)",
        "format": metrics[primary_key]["format"],
        "rows": forest_rows(primary_key),
    }]
    second_forest_metric = secondary_key or guardrail_key
    if second_forest_metric:
        forests.append({
            "id": "chart-secondary-forest",
            "title": f"{metrics[second_forest_metric]['label']} — difference vs control (95% CI)",
            "format": metrics[second_forest_metric]["format"],
            "rows": forest_rows(second_forest_metric),
        })

    seg_primary_sig = sorted(
        [r for r in sig if r["metric"] == primary_key],
        key=lambda r: r["diff"], reverse=True,
    )[:8]
    chart_data = {
        "arm_bars": {
            "id": "chart-arm-bars",
            "title": f"Outcome by arm — {metrics[primary_key]['label']}",
            "format": metrics[primary_key]["format"],
            "rows": [
                {"arm": a["arm"], "label": arm_label(config, a["arm"]),
                 "color": arm_color(config, a["arm"]), "value": a[primary_key]}
                for a in bundle.get("arm_summary", [])
            ],
        },
        "forests": forests,
        "segments": {
            "id": "chart-segments",
            "title": f"Top Holm-significant segment effects — {metrics[primary_key]['label']} (95% CI)",
            "format": metrics[primary_key]["format"],
            "rows": [
                {"label": segment_display(r["segment_col"], r["segment"]), "arm": r["arm"],
                 "color": arm_color(config, r["arm"]), "diff": r["diff"],
                 "ci_low": r["ci_low"], "ci_high": r["ci_high"]}
                for r in seg_primary_sig
            ],
        },
    }
    chart_json = json.dumps(chart_data).replace("</", "<\\/")

    forest_figs = "".join(
        f'<figure class="chart"><figcaption>{esc(f["title"])}</figcaption>'
        f'<div id="{f["id"]}"></div>'
        f'<noscript><p class="chart-note">Enable JavaScript to view the chart — the values are in the table above.</p></noscript></figure>'
        for f in forests
    )
    seg_chart_title = f"Top Holm-significant segment effects — {metrics[primary_key]['label']} (95% CI)"
    limitations = "".join(f"<li>{esc(x)}</li>" for x in config.get("limitations", []))
    source = bundle.get("source", {})
    sha = esc(str(source.get("sha256", "")))
    md5 = esc(str(source.get("md5", "")))
    dataset_line = esc(config.get("dataset_name", ""))
    source_line = esc(config.get("dataset_source", ""))

    body = f"""
<header class="hero">
  <p class="kicker">PRE-REGISTERED EXPERIMENT · ANALYTICS REPORT</p>
  <h1>{esc(h1)}</h1>
  <p class="subtitle">{subtitle}</p>
  <p class="meta"><a href="{REPO_URL}/blob/main/MEMO.md">MEMO.md</a> · <a href="{REPO_URL}/blob/main/DESIGN.md">DESIGN.md</a> · <a href="{REPO_URL}">Repository</a> · {dataset_line}</p>
</header>

<section class="decision" aria-label="Decision">
  <div class="main">
    <p class="micro">DECISION</p>
    <h2>{esc(decision['headline'])}</h2>
    <p>{esc(decision['sentence'])}</p>
    <p class="caption">{esc(decision.get('expected_line', ''))}</p>
  </div>
  <div class="figure">
    <div class="value mono">{esc(decision.get('figure', '—'))}</div>
    <div class="lab">{esc(decision.get('figure_label', ''))}</div>
  </div>
</section>

<section aria-label="Outcome by arm">
  <h2 class="sec" style="border:0;margin-top:0">Outcome by arm</h2>
  <div class="cards">{"".join(cards)}</div>
  <figure class="chart">
    <figcaption>Outcome by arm — {esc(metrics[primary_key]['label'])}</figcaption>
    <div id="chart-arm-bars"></div>
    <noscript><p class="chart-note">Enable JavaScript to view the chart — the values are in the cards above.</p></noscript>
  </figure>
</section>

<section aria-label="Primary results">
  <p class="sec-label">01</p>
  <h2 class="sec">Primary results</h2>
  <div class="table-wrap"><table>
    <thead><tr><th>Arm</th><th>Metric</th><th class="num">Difference</th><th class="num">95% CI</th><th class="num">p</th></tr></thead>
    <tbody>{"".join(prows)}</tbody>
  </table></div>
  <p class="caption">Intervals are two-sided 95% CIs (Welch t for mean metrics; Newcombe hybrid-score CI with pooled z-test for proportions).{' The guardrail CI must not decline significantly (upper bound ≥ 0) for a ship recommendation.' if guardrail_key else ''}</p>
  {forest_figs}
</section>

<section aria-label="Segment results">
  <p class="sec-label">02</p>
  <h2 class="sec">Segment results</h2>
  {seg_intro}
  {seg_table}
  <figure class="chart">
    <figcaption>{esc(seg_chart_title)}</figcaption>
    <div id="chart-segments"></div>
    <noscript><p class="chart-note">Enable JavaScript to view the chart — the values are in the table above.</p></noscript>
  </figure>
</section>

<section aria-label="Detectable effects">
  <p class="sec-label">03</p>
  <h2 class="sec">Detectable effects</h2>
  <div class="table-wrap"><table>
    <thead><tr><th>Arm</th><th>Metric</th><th class="num">MDE (α=0.05, power=0.80)</th><th class="num">Control n</th><th class="num">Arm n</th></tr></thead>
    <tbody>{pw_rows}</tbody>
  </table></div>
  <p class="caption">An effect half the MDE would need roughly 4× the sample size.</p>
</section>

<section aria-label="Data quality">
  <p class="sec-label">04</p>
  <h2 class="sec">Data quality</h2>
  <div class="stats">{stat_strip}</div>
  <div class="table-wrap"><table>
    <thead><tr><th>Check</th><th class="num">Value</th></tr></thead>
    <tbody>{qrows}</tbody>
  </table></div>
  <p class="caption">No records dropped. Exact-duplicate rows are retained and counted — dropping rows from a randomised experiment would break randomisation.</p>
</section>

<section aria-label="What this cannot tell you">
  <p class="sec-label">05</p>
  <h2 class="sec">What this cannot tell you</h2>
  <ul class="limits">{limitations}</ul>
</section>
"""

    footer = f"""
<footer>
  <p>Generated from reports/*.csv by experiment_audit — no numbers typed by hand ·
  source {source_line} · MD5 <code>{md5}</code> · SHA-256 <code>{sha}</code></p>
  <p><a href="{REPO_URL}">github.com/piyyushkumar27/email-experiment-audit</a> ·
  Short-form decision record: <a href="{REPO_URL}/blob/main/MEMO.md">MEMO.md</a> ·
  Methods and pre-registered decision rule: <a href="{REPO_URL}/blob/main/DESIGN.md">DESIGN.md</a></p>
</footer>
"""

    return (
        "<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        f"<title>{esc(h1)}</title>\n<style>{CSS}</style>\n</head>\n<body>\n"
        f"<main>{body}</main>{footer}\n"
        f'<script type="application/json" id="chart-data">{chart_json}</script>\n'
        f"<script>{JS}</script>\n</body>\n</html>\n"
    )


def build_index_page(entries: list[dict]) -> str:
    """Multi-experiment index page (generated from result bundles)."""
    esc = html.escape
    cards = []
    for e in entries:
        pill_kind = "pill"
        cards.append(
            f'<article class="card"><h3>{esc(e["label"])}</h3>'
            f'<div class="big" style="font-size:1.3rem;font-family:var(--serif)">{esc(e["decision_headline"])}</div>'
            f'<dl>'
            f'<div><dt>Dataset</dt><dd>{esc(e["dataset"])}</dd></div>'
            f'<div><dt>Arms</dt><dd>{esc(e["arms"])}</dd></div>'
            f'<div><dt>n</dt><dd class="mono">{int(e["n"]):,}</dd></div>'
            f'<div><dt>Primary result</dt><dd class="mono">{esc(e["primary_summary"])}</dd></div>'
            f'</dl>'
            f'<p style="margin:16px 0 0"><a href="{esc(e["href"])}">View report →</a></p>'
            f"</article>"
        )
    body = f"""
<header class="hero">
  <p class="kicker">EXPERIMENT AUDIT TOOLKIT · INDEX</p>
  <h1>Pre-registered experiment audits</h1>
  <p class="subtitle">Each report below was generated by the same pipeline: a DESIGN.md fixed before analysis, checksum-verified data, pre-registered decision rules, and memos whose every number comes from that experiment's reports/*.csv.</p>
  <p class="meta"><a href="{REPO_URL}">Repository</a> · <a href="{REPO_URL}/blob/main/README.md">README</a></p>
</header>
<section>
  <div class="cards">{"".join(cards)}</div>
</section>
"""
    footer = f"""
<footer>
  <p>Generated by experiment_audit.build_index_page — no numbers typed by hand ·
  <a href="{REPO_URL}">github.com/piyyushkumar27/email-experiment-audit</a></p>
</footer>
"""
    return (
        "<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        "<title>Experiment audit toolkit — index</title>\n"
        f"<style>{CSS}</style>\n</head>\n<body>\n<main>{body}</main>{footer}\n</body>\n</html>\n"
    )

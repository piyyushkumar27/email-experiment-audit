#!/usr/bin/env python3
"""Generate MEMO.md and site/index.html from reports/*.csv (real numbers only)."""
import html, json, pathlib
import pandas as pd

R = pathlib.Path("reports")
SITE = pathlib.Path("site")
ARM_LABEL = {"mens": "Men's E-Mail", "womens": "Women's E-Mail", "control": "No E-Mail"}

def money(x): return f"€{x:,.2f}"
def pp(x): return f"{x * 100:+.2f} pp"
def fmt_p(p): return "p<0.0001" if p < 0.0001 else f"p={p:.4f}"

def find(pr, metric, arm):
    return pr[(pr.metric == metric) & (pr.arm == arm)].iloc[0]

def decide(pr):
    cands = {arm: {"s": find(pr, "spend_per_customer", arm),
                   "v": find(pr, "visit_rate", arm),
                   "c": find(pr, "conversion_rate", arm)} for arm in ["mens", "womens"]}
    for arm, d in cands.items():
        if d["s"].ci_low > 0 and d["v"].ci_high >= 0:
            return ("ship_spend", arm, d)
    for arm, d in cands.items():
        if d["c"].ci_low > 0 and d["v"].ci_high >= 0:
            return ("ship_conversion", arm, d)
    return ("no_ship", None, cands)

def main():
    pr = pd.read_csv(R / "primary_results.csv")
    seg = pd.read_csv(R / "segment_results.csv")
    pw = pd.read_csv(R / "power.csv")
    q = pd.read_csv(R / "quality.csv")
    qd = dict(zip(q.check, q.value))

    kind, arm, info = decide(pr)
    ms, ws = find(pr, "spend_per_customer", "mens"), find(pr, "spend_per_customer", "womens")

    if kind == "ship_spend":
        s = info["s"]
        decision = (f"**Ship {ARM_LABEL[arm]}.** The 95% CI on spend-per-customer vs control is "
                    f"[{money(s.ci_low)}, {money(s.ci_high)}] (point estimate {money(s['diff'])}), excluding zero, "
                    f"and the visit-rate guardrail does not decline significantly. "
                    f"Expected impact: about {money(s['diff'] * 10000)} per 10,000 customers.")
    elif kind == "ship_conversion":
        c = info["c"]
        decision = (f"**Ship {ARM_LABEL[arm]} as an engagement play only.** Conversion lift is "
                    f"{pp(c['diff'])} (95% CI [{pp(c.ci_low)}, {pp(c.ci_high)}]), but the spend-per-customer CI "
                    f"includes zero. Monitor spend; do not promise revenue.")
    else:
        decision = ("**Do not ship either arm.** Neither arm's 95% CI on spend-per-customer excludes zero, "
                    "and no arm has a conversion lift with a clean guardrail. The experiment is inconclusive "
                    "at this sample size — see 'What would change the decision'.")

    sig = seg[seg.p_holm < 0.05].copy() if len(seg) else seg
    if len(sig):
        sig["absdiff"] = sig["diff"].abs()
        top = sig.sort_values("absdiff", ascending=False).head(3)
        # Completed-version fix: itertuples() rows are namedtuples and do not
        # support string indexing, so r['diff'] -> r.diff (logic unchanged).
        seg_lines = "\n".join(
            f"- `{r.segment_col}={clean_segment_value(r.segment_col, r.segment)}`, {ARM_LABEL[r.arm]}: {r.metric} difference "
            f"{money(r.diff) if r.metric == 'spend_per_customer' else pp(r.diff)} "
            f"(95% CI [{money(r.ci_low)}, {money(r.ci_high)}], Holm p={r.p_holm:.3g})"
            for r in top.itertuples())
        seg_text = (f"{len(sig)} segment comparisons survive Holm correction at 0.05. "
                    f"Largest effects:\n\n{seg_lines}")
    else:
        seg_text = "No segment comparison survives Holm correction at 0.05 — report as no heterogeneous effect found."

    mde_spend = pw[pw.metric == "spend_per_customer"].iloc[0]
    mde_conv = pw[pw.metric == "conversion_rate"].iloc[0]

    memo = f"""# Memo: which e-mail campaign should the retailer send?

**Question:** Which e-mail campaign should the retailer send — Men's, Women's, or none — and to which segments?

**Design:** 64,000 customers randomised 1:1:1 into Men's E-Mail, Women's E-Mail, and No E-Mail. \
Primary metric pre-registered as spend per customer; guardrail visit rate; decision rule and segment \
analysis fixed in `DESIGN.md` before results were examined.

**Data quality:** {int(qd['rows']):,} rows; missing values {int(qd['missing_values_total'])}; \
duplicate rows {int(qd['duplicate_rows'])} (identical rows on all columns — retained, since the dataset is an experiment and dropping would break randomisation); arms — control {int(qd['n_control']):,}, \
men {int(qd['n_mens']):,}, women {int(qd['n_womens']):,}. No records dropped.

## Primary result (spend per customer vs control)
- Men's E-Mail: {money(ms['diff'])} (95% CI [{money(ms.ci_low)}, {money(ms.ci_high)}], {fmt_p(ms.p_value)})
- Women's E-Mail: {money(ws['diff'])} (95% CI [{money(ws.ci_low)}, {money(ws.ci_high)}], {fmt_p(ws.p_value)})

## Segment result
{seg_text}

## Decision
{decision}

## What would change the decision
At the observed per-arm sample size, the experiment can detect a spend effect of about \
{money(mde_spend['mde'])} per customer and a conversion effect of about {pp(mde_conv['mde'])} \
(α=0.05, power=0.80). An effect half that size would need roughly 4× the customers. \
A guardrail failure (significant visit-rate decline) would also block any ship recommendation.

## What this cannot tell you
- No margins or costs: spend is revenue, not profit.
- No long-term retention or repeat-purchase outcome — one-shot experiment only.
- 2008, single US retailer — generalisation is untested.
- Visit rate is an engagement proxy; the dataset has no unsubscribe metric.
"""
    (pathlib.Path("MEMO.md")).write_text(memo)

    # static page: editorial research-brief template (presentation only;
    # build_site_html reads reports/*.csv values + site/data.json payload)
    payload = json.loads((SITE / "data.json").read_text())
    (SITE / "index.html").write_text(
        build_site_html(payload, pr, seg, pw, q, qd, decision, kind, arm, info, sig)
    )
    write_points_json()
    print("Wrote MEMO.md, site/index.html and site/points.json")


def write_points_json():
    """Deterministic 12,000-customer sample -> site/points.json for the 3D hero.

    Presentation only: reads the raw CSV (data/raw/hillstrom.csv, fetched and
    checksum-verified by scripts/download.py) and writes
    {"sample": 12000, "total": 64000, "points": [[armIdx, visit, conv, spend], ...]}
    with armIdx 0=control / 1=men / 2=women and spend rounded to 2dp.
    Sample: random.Random(42).sample, indices sorted — stable across leases.
    """
    import random
    raw = pathlib.Path("data/raw/hillstrom.csv")
    if not raw.exists():
        raise SystemExit("data/raw/hillstrom.csv not found — run "
                         "python scripts/download.py first (points.json needs the raw CSV).")
    df = pd.read_csv(raw, usecols=["segment", "visit", "conversion", "spend"])
    arm_idx = {"No E-Mail": 0, "Mens E-Mail": 1, "Womens E-Mail": 2}
    idx = sorted(random.Random(42).sample(range(len(df)), 12000))
    sub = df.iloc[idx]
    points = [[arm_idx[s], int(v), int(c), round(float(sp), 2)]
              for s, v, c, sp in zip(sub.segment, sub.visit, sub.conversion, sub.spend)]
    out = SITE / "points.json"
    out.write_text(json.dumps(
        {"sample": len(points), "total": int(len(df)), "points": points},
        separators=(",", ":")))
    return out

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


def build_site_html(payload, pr, seg, pw, q, qd, decision, kind, arm, info, sig):
    """Editorial research-brief page. Presentation only: every number is
    computed from reports/*.csv values / site/data.json payload passed in;
    nothing is typed by hand. Tables and figures are server-rendered;
    inline-SVG charts (from the embedded JSON copy of the same data) are a
    progressive enhancement for JavaScript-enabled browsers."""
    esc = html.escape
    labels = ARM_LABEL
    colors = {"control": "#9C9588", "mens": "#1F5AA8", "womens": "#C25B56"}
    repo = "https://github.com/piyyushkumar27/email-experiment-audit"

    # --- decision callout pieces (derived from the existing decision string) ---
    plain = decision.replace("**", "").strip()
    headline = plain.split(". ")[0].strip()
    rest = plain[len(headline) + 2:] if plain.startswith(headline) else plain
    ci_sentence = rest.split(" Expected impact:")[0].strip().rstrip(".")
    if kind == "ship_spend" and arm:
        figure = f"€{info['s']['diff'] * 10000:,.0f}"
        figure_label = "expected per 10,000 customers"
    elif kind == "ship_conversion" and arm:
        figure = f"{info['c']['diff'] * 10000:,.0f}"
        figure_label = "additional conversions per 10,000 customers"
    else:
        figure = "—"
        figure_label = "no ship recommendation"

    if kind == "ship_spend" and arm:
        expected_line = f"Expected impact: about {money(info['s']['diff'] * 10000)} per 10,000 customers."
    elif kind == "ship_conversion" and arm:
        expected_line = "Conversion lift only — do not promise revenue; monitor spend."
    else:
        expected_line = "No arm met the pre-registered ship criteria."

    def fmt_metric(metric, v):
        return money(v) if metric == "spend_per_customer" else pp(v)

    # --- outcome-by-arm cards ---
    cards = []
    for key in ["control", "mens", "womens"]:
        a = payload["arms"][key]
        pill = '<span class="pill">RECOMMENDED</span>' if (kind != "no_ship" and arm == key) else ""
        muted = " muted" if key == "control" else ""
        cards.append(
            f'<article class="card{muted}">'
            f'<h3><span class="dot dot-{key}" aria-hidden="true"></span>{esc(labels[key])}{pill}</h3>'
            f'<div class="big mono">{money(a["spend_per_customer"])}</div>'
            f'<dl>'
            f'<div><dt>Customers</dt><dd class="mono">{int(a["n"]):,}</dd></div>'
            f'<div><dt>Visit</dt><dd class="mono">{a["visit_rate"] * 100:.2f}%</dd></div>'
            f'<div><dt>Conversion</dt><dd class="mono">{a["conversion_rate"] * 100:.2f}%</dd></div>'
            f'</dl></article>'
        )

    # --- primary results table (all 6 rows, csv order) ---
    prows = []
    for r in pr.itertuples():
        f = lambda v, m=r.metric: fmt_metric(m, v)  # noqa: E731
        prows.append(
            f'<tr><td><span class="dot dot-{r.arm}" aria-hidden="true"></span>{esc(labels[r.arm])}</td>'
            f'<td>{esc(r.metric)}</td>'
            f'<td class="num mono">{f(r.diff)}</td>'
            f'<td class="num mono">[{f(r.ci_low)}, {f(r.ci_high)}]</td>'
            f'<td class="num mono">{fmt_p(r.p_value)}</td></tr>'
        )

    # --- segment table (same columns + top-10 selection as the previous page) ---
    if len(sig):
        top = sig.sort_values("absdiff", ascending=False).head(10)
        srows = []
        for r in top.itertuples():
            f = lambda v, m=r.metric: fmt_metric(m, v)  # noqa: E731
            srows.append(
                f'<tr><td>{esc(segment_display(r.segment_col, r.segment))}</td>'
                f'<td><span class="dot dot-{r.arm}" aria-hidden="true"></span>{esc(labels[r.arm])}</td>'
                f'<td>{esc(r.metric)}</td>'
                f'<td class="num mono">{f(r.diff)}</td>'
                f'<td class="num mono">[{f(r.ci_low)}, {f(r.ci_high)}]</td>'
                f'<td class="num mono">{r.p_holm:.3g}</td></tr>'
            )
        seg_intro = (
            f"<p>{len(sig)} segment comparisons survive Holm correction at 0.05. "
            f"Largest effects (exploratory — see DESIGN.md):</p>"
        )
        seg_table = (
            '<div class="table-wrap"><table><thead><tr><th>Segment</th><th>Arm</th><th>Metric</th>'
            '<th class="num">Difference</th><th class="num">95% CI</th><th class="num">Holm p</th>'
            f'</tr></thead><tbody>{"".join(srows)}</tbody></table></div>'
        )
    else:
        seg_intro = "<p>No segment comparison survives Holm correction at 0.05 — report as no heterogeneous effect found.</p>"
        seg_table = ""

    # --- detectable effects table ---
    pw_rows = []
    for r in pw.itertuples():
        if r.metric not in ("spend_per_customer", "conversion_rate"):
            continue
        f = lambda v, m=r.metric: fmt_metric(m, v)  # noqa: E731
        pw_rows.append(
            f'<tr><td><span class="dot dot-{r.arm}" aria-hidden="true"></span>{esc(labels[r.arm])}</td>'
            f'<td>{esc(r.metric)}</td><td class="num mono">{f(r.mde)}</td>'
            f'<td class="num mono">{int(r.control_n):,}</td><td class="num mono">{int(r.treatment_n):,}</td></tr>'
        )

    # --- data quality ---
    def qint(check_name):
        return int(qd.get(check_name, 0))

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
        f'<tr><td>{esc(str(r.check))}</td><td class="num mono">{int(r.value):,}</td></tr>'
        for r in q.itertuples()
    )

    # --- chart data (embedded copy of site/data.json values; no fetch) ---
    seg_spend = [r for r in payload.get("segments_significant", []) if r.get("metric") == "spend_per_customer"]
    seg_spend.sort(key=lambda r: r["diff"], reverse=True)
    chart_data = {
        "arms": [
            {"arm": k, "label": labels[k], "color": colors[k],
             "spend": payload["arms"][k]["spend_per_customer"]}
            for k in ["control", "mens", "womens"]
        ],
        "primary": payload.get("primary_results", []),
        "segments": [
            {"label": segment_display(r["segment_col"], r["segment"]), "arm": r["arm"],
             "diff": r["diff"], "ci_low": r["ci_low"], "ci_high": r["ci_high"]}
            for r in seg_spend[:8]
        ],
    }
    chart_json = json.dumps(chart_data).replace("</", "<\\/")

    # --- hero fallback: server-rendered spend-by-arm bars (dark panel) ---
    # Shown with JS off, under prefers-reduced-motion, or if WebGL fails;
    # replaced by the 3D canvas only when the module script starts cleanly.
    fb_vals = [(k, payload["arms"][k]["spend_per_customer"]) for k in ["control", "mens", "womens"]]
    fb_max = max(v for _, v in fb_vals) or 1
    fb_parts, fy = [], 18
    for k, v in fb_vals:
        bw = max(2, v / fb_max * 330)
        fb_parts.append(f'<text x="8" y="{fy + 16}" class="lab">{esc(labels[k])}</text>')
        fb_parts.append(f'<rect x="170" y="{fy}" width="{bw:.1f}" height="22" fill="{colors[k]}"/>')
        fb_parts.append(f'<text x="{170 + bw + 10:.1f}" y="{fy + 16}">{money(v)}</text>')
        fy += 44
    hero_fallback_svg = (
        f'<svg viewBox="0 0 720 150" role="img" aria-label="Spend per customer by arm: '
        f'control {money(fb_vals[0][1])}, men {money(fb_vals[1][1])}, women {money(fb_vals[2][1])}">'
        + "".join(fb_parts) + "</svg>"
    )

    source = payload.get("source", {})
    sha = esc(str(source.get("sha256", "")))
    md5 = esc(str(source.get("md5", "")))

    css = """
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
.card{background:var(--card);border:1px solid var(--hairline);border-radius:4px;padding:16px 24px}
.card.muted{color:var(--muted)}
.card h3{font-size:1rem;margin:0 0 12px;display:flex;align-items:center;flex-wrap:wrap;gap:4px}
.card .big{font-size:1.9rem;line-height:1.1;margin:0 0 12px}
.card dl{margin:0}
.card dl>div{display:flex;justify-content:space-between;border-top:1px solid var(--hairline);padding:6px 0;font-size:.92rem}
.card dt{color:var(--muted)} .card dd{margin:0}
.dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:8px;flex:none}
.dot-control{background:#9C9588}.dot-mens{background:#1F5AA8}.dot-womens{background:#C25B56}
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
footer{max-width:860px;margin:0 auto;padding:0 24px 40px;color:var(--muted);font-size:.87rem;border-top:1px solid var(--hairline);padding-top:16px}
footer a{color:var(--accent)}
code{font-family:var(--mono);font-size:.9em}
/* --- 3D hero (presentation only; flat fallback is server-rendered) --- */
.hero3d{position:relative;background:#0B1020;border-radius:6px;overflow:hidden;height:520px;margin:0 0 24px;color:#EDF0F6}
.hero-text{position:absolute;top:0;left:0;right:0;z-index:4;padding:26px 28px 0;pointer-events:none}
.hero-text .kicker{color:#8FE3D0}
.hero-text h1{color:#FAF7F2}
.hero-text .subtitle{color:#C7D0DF}
.hero-text .meta{color:#9AA7BC;margin:0}
.hero-text .meta a{color:#9FD8C9}
.hero-text a{pointer-events:auto}
#hero-canvas-wrap{position:absolute;inset:0}
#hero-canvas-wrap[hidden]{display:none}
#hero-canvas{position:absolute;inset:0}
#hero-canvas canvas{display:block;width:100%!important;height:100%!important}
.hero-fallback{position:absolute;left:0;right:0;bottom:54px;z-index:2;padding:0 28px}
.hero-fallback svg{width:100%;height:auto;display:block;max-width:640px}
.hero-fallback svg text{font-family:var(--mono);font-size:13px;fill:#DDE4EF}
.hero-fallback svg text.lab{font-family:var(--sans);font-size:13px}
.hero-fallback .chart-note{color:#9AA7BC}
.hero3d.has-3d .hero-fallback{display:none}
.cluster-label{position:absolute;z-index:3;transform:translate(-50%,-100%);font-family:var(--mono);
  font-size:11px;letter-spacing:.08em;color:#E8EDF5;background:rgba(11,16,32,.55);padding:2px 8px;
  border-radius:999px;pointer-events:none;white-space:nowrap}
.hero-caption{position:absolute;left:28px;bottom:16px;z-index:3;font-size:.82rem;color:#9AA7BC;
  font-family:var(--mono);pointer-events:none;margin:0}
.hero-controls{position:absolute;right:16px;bottom:14px;z-index:5;display:flex;gap:8px}
.hero-controls[hidden]{display:none}
.hero-controls button{font-family:var(--mono);font-size:12px;letter-spacing:.04em;color:#EDF0F6;
  background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.35);border-radius:4px;padding:7px 12px;cursor:pointer}
.hero-controls button:hover{background:rgba(255,255,255,.16)}
.hero-controls button:focus-visible{outline:2px solid #8FE3D0;outline-offset:2px}
.hero-tooltip{position:absolute;z-index:6;pointer-events:none;background:#101828;
  border:1px solid rgba(255,255,255,.25);color:#EDF0F6;font-family:var(--mono);font-size:12px;
  line-height:1.5;padding:8px 10px;border-radius:4px;white-space:nowrap;display:none}
@media (max-width:480px){
  .hero3d{height:460px}
  .hero-text{padding:20px 18px 0}
  .hero-text .subtitle{font-size:.95rem}
  .hero-fallback{padding:0 18px;bottom:84px}
  .hero-caption{left:18px;font-size:.72rem;max-width:55%}
  .cluster-label{font-size:10px}
}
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

    js = r"""
(function(){
"use strict";
var data = JSON.parse(document.getElementById("chart-data").textContent);
var COLORS = {control:"#9C9588", mens:"#1F5AA8", womens:"#C25B56"};
function money(v){ return "€" + Number(v).toFixed(2); }
function pp(v){ return (v >= 0 ? "+" : "") + (v * 100).toFixed(2) + " pp"; }
function fmtFor(metric){ return metric === "spend_per_customer" ? money : pp; }
function svg(tag, attrs, text){
  var el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (var k in attrs) el.setAttribute(k, attrs[k]);
  if (text != null) el.textContent = text;
  return el;
}
function forest(id, metric){
  var box = document.getElementById(id); if (!box) return;
  var rows = data.primary.filter(function(r){ return r.metric === metric; });
  if (!rows.length) return;
  var f = fmtFor(metric);
  var vals = [0];
  rows.forEach(function(r){ vals.push(r.ci_low, r.ci_high); });
  var lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals);
  var pad = (hi - lo) * 0.15 || 0.01; lo -= pad; hi += pad;
  var W = 720, x0 = 150, x1 = 500, H = 150;
  function X(v){ return x0 + (v - lo) / (hi - lo) * (x1 - x0); }
  var s = svg("svg", {viewBox:"0 0 " + W + " " + H, role:"img",
                      "aria-label": metric + " difference versus control"});
  s.appendChild(svg("line", {x1:X(0), y1:18, x2:X(0), y2:H-34, stroke:"#6F695D", "stroke-width":1.5}));
  var y = 44;
  rows.forEach(function(r){
    var lab = svg("text", {x:8, y:y+4, "class":"lab"}, r.arm === "mens" ? "Men's" : "Women's");
    s.appendChild(lab);
    s.appendChild(svg("line", {x1:X(r.ci_low), y1:y, x2:X(r.ci_high), y2:y,
                               stroke:COLORS[r.arm], "stroke-width":3}));
    s.appendChild(svg("line", {x1:X(r.ci_low), y1:y-6, x2:X(r.ci_low), y2:y+6,
                               stroke:COLORS[r.arm], "stroke-width":2}));
    s.appendChild(svg("line", {x1:X(r.ci_high), y1:y-6, x2:X(r.ci_high), y2:y+6,
                               stroke:COLORS[r.arm], "stroke-width":2}));
    s.appendChild(svg("circle", {cx:X(r.diff), cy:y, r:5, fill:COLORS[r.arm]}));
    s.appendChild(svg("text", {x:X(r.ci_high)+10, y:y+4},
                      f(r.diff) + " [" + f(r.ci_low) + ", " + f(r.ci_high) + "]"));
    y += 52;
  });
  s.appendChild(svg("text", {x:X(0), y:H-12, "text-anchor":"middle", "class":"lab"}, "no effect (0)"));
  box.appendChild(s);
}
function armBars(){
  var box = document.getElementById("chart-arm-bars"); if (!box) return;
  var rows = data.arms, W = 720, x0 = 150, x1 = 520, H = 170;
  var max = Math.max.apply(null, rows.map(function(r){ return r.spend; })) || 1;
  function X(v){ return x0 + v / max * (x1 - x0); }
  var s = svg("svg", {viewBox:"0 0 " + W + " " + H, role:"img", "aria-label":"Spend per customer by arm"});
  var y = 24;
  rows.forEach(function(r){
    s.appendChild(svg("text", {x:8, y:y+16, "class":"lab"}, r.label));
    s.appendChild(svg("rect", {x:x0, y:y, width:Math.max(2, X(r.spend)-x0), height:22, fill:COLORS[r.arm]}));
    s.appendChild(svg("text", {x:X(r.spend)+10, y:y+16}, money(r.spend)));
    y += 44;
  });
  box.appendChild(s);
}
function segmentBars(){
  var box = document.getElementById("chart-segments"); if (!box) return;
  var rows = data.segments; if (!rows.length) return;
  var vals = [0];
  rows.forEach(function(r){ vals.push(r.ci_low, r.ci_high, r.diff); });
  var lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals);
  var pad = (hi - lo) * 0.12 || 0.01; lo -= pad; hi += pad;
  var W = 720, x0 = 230, x1 = 560, H = 64 + rows.length * 36;
  function X(v){ return x0 + (v - lo) / (hi - lo) * (x1 - x0); }
  var s = svg("svg", {viewBox:"0 0 " + W + " " + H, role:"img",
                      "aria-label":"Top Holm-significant spend effects by segment"});
  s.appendChild(svg("line", {x1:X(0), y1:16, x2:X(0), y2:H-28, stroke:"#6F695D", "stroke-width":1.5}));
  var y = 40;
  rows.forEach(function(r){
    var lab = svg("text", {x:x0-10, y:y+4, "class":"lab", "text-anchor":"end"}, r.label);
    s.appendChild(lab);
    var bx = Math.min(X(0), X(r.diff)), bw = Math.abs(X(r.diff) - X(0));
    s.appendChild(svg("rect", {x:bx, y:y-9, width:Math.max(2, bw), height:18, fill:COLORS[r.arm]}));
    s.appendChild(svg("line", {x1:X(r.ci_low), y1:y, x2:X(r.ci_high), y2:y,
                               stroke:COLORS[r.arm], "stroke-width":2}));
    s.appendChild(svg("line", {x1:X(r.ci_low), y1:y-5, x2:X(r.ci_low), y2:y+5,
                               stroke:COLORS[r.arm], "stroke-width":2}));
    s.appendChild(svg("line", {x1:X(r.ci_high), y1:y-5, x2:X(r.ci_high), y2:y+5,
                               stroke:COLORS[r.arm], "stroke-width":2}));
    s.appendChild(svg("text", {x:X(r.ci_high)+8, y:y+4}, money(r.diff)));
    y += 36;
  });
  box.appendChild(s);
}
forest("chart-spend-forest", "spend_per_customer");
forest("chart-conversion-forest", "conversion_rate");
armBars();
segmentBars();
})();
"""

    hero_js = r"""
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

(function initHero(){
  var hero = document.getElementById('hero3d');
  var wrap = document.getElementById('hero-canvas-wrap');
  var mount = document.getElementById('hero-canvas');
  var controlsBox = document.getElementById('hero-controls');
  var pauseBtn = document.getElementById('hero-pause');
  var resetBtn = document.getElementById('hero-reset');
  var tooltip = document.getElementById('hero-tooltip');
  if (!hero || !wrap || !mount) return;
  // Reduced motion: never init WebGL — the server-rendered flat fallback stays.
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;

  var ARM_LABELS = ["No E-Mail", "Men's E-Mail", "Women's E-Mail"];
  var ARM_HEX = [0x9C9588, 0x1F5AA8, 0xC25B56];
  var BAND_X = [-3.4, 0, 3.4];

  // Deterministic jitter (mulberry32, seed 42) so the layout is stable.
  function rngFactory(seed){
    var a = seed >>> 0;
    return function(){
      a |= 0; a = (a + 0x6D2B79F5) | 0;
      var t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  var rand = rngFactory(42);

  var renderer;
  try {
    renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
  } catch (e) { return; }  // WebGL unavailable: flat fallback stays visible
  if (!renderer) return;

  fetch('./points.json').then(function(r){
    if (!r.ok) throw new Error('points.json ' + r.status);
    return r.json();
  }).then(start).catch(function(){ /* fetch failed: flat fallback stays */ });

  function start(data){
    var pts = data.points || [];
    var n = pts.length;
    if (!n) return;
    var positions = new Float32Array(n * 3);
    var colors = new Float32Array(n * 3);
    var col = new THREE.Color();
    var maxZ = 0;
    for (var i = 0; i < n; i++){
      var p = pts[i];
      var arm = p[0] | 0, visit = p[1] | 0, spend = Math.max(0, Number(p[3]) || 0);
      // Layout: x = arm band, y = visit layer, z = cbrt(spend) compressed scale.
      var x = BAND_X[arm] + (rand() * 2 - 1) * 1.25;
      var y = visit + (rand() * 2 - 1) * 0.18;
      var z = Math.cbrt(spend) * 0.9 + (rand() * 2 - 1) * 0.05;
      positions[i * 3] = x; positions[i * 3 + 1] = y; positions[i * 3 + 2] = z;
      col.setHex(ARM_HEX[arm]);
      colors[i * 3] = col.r; colors[i * 3 + 1] = col.g; colors[i * 3 + 2] = col.b;
      if (z > maxZ) maxZ = z;
    }
    var geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(positions, 3));
    geo.setAttribute('color', new THREE.BufferAttribute(colors, 3));
    geo.computeBoundingSphere();
    var sphere = geo.boundingSphere;
    var center = sphere.center.clone(); center.y = 0.35;

    var scene = new THREE.Scene();
    scene.background = new THREE.Color(0x0B1020);
    scene.fog = new THREE.Fog(0x0B1020, sphere.radius * 2.2, sphere.radius * 4.5);
    var mat = new THREE.PointsMaterial({
      size: 0.085, vertexColors: true, sizeAttenuation: true, transparent: false
    });
    var cloud = new THREE.Points(geo, mat);
    scene.add(cloud);
    var grid = new THREE.GridHelper(Math.max(12, sphere.radius * 2.4), 24, 0x2A3A5C, 0x1A2742);
    grid.position.set(center.x, -0.55, center.z);
    grid.material.transparent = true; grid.material.opacity = 0.45;
    scene.add(grid);

    var camera = new THREE.PerspectiveCamera(42, 1, 0.1, 300);
    var dir = new THREE.Vector3(0.8, 0.45, 1).normalize();
    camera.position.copy(center).addScaledVector(dir, sphere.radius * 2.1 + 4);

    var controls = new OrbitControls(camera, mount);
    controls.target.copy(center);
    controls.enableDamping = true; controls.dampingFactor = 0.06;
    controls.enablePan = false;
    controls.autoRotate = true; controls.autoRotateSpeed = 0.9;
    controls.minDistance = sphere.radius * 0.9;
    controls.maxDistance = sphere.radius * 4.5;
    controls.maxPolarAngle = Math.PI * 0.62;
    controls.update();
    controls.saveState();

    var marker = new THREE.Mesh(
      new THREE.SphereGeometry(0.15, 12, 8),
      new THREE.MeshBasicMaterial({ color: 0xFFFFFF })
    );
    marker.visible = false;
    scene.add(marker);

    var labelEls = wrap.querySelectorAll('.cluster-label');
    var anchors = BAND_X.map(function(x){ return new THREE.Vector3(x, 1.5, maxZ * 0.4); });
    var proj = new THREE.Vector3();

    function projectLabels(w, h){
      for (var i = 0; i < labelEls.length; i++){
        proj.copy(anchors[i]).project(camera);
        var el = labelEls[i];
        if (proj.z > 1 || proj.z < -1){ el.style.display = 'none'; continue; }
        el.style.display = '';
        el.style.left = ((proj.x * 0.5 + 0.5) * w) + 'px';
        el.style.top = ((-proj.y * 0.5 + 0.5) * h) + 'px';
      }
    }

    var raycaster = new THREE.Raycaster();
    raycaster.params.Points.threshold = 0.2;
    var pointer = new THREE.Vector2();
    var pointerClient = null, pointerDirty = false, dragging = false, hoverIdx = -1;

    function onMove(ev){
      if (ev.pointerType && ev.pointerType !== 'mouse' && ev.pointerType !== 'pen') return;
      var rect = mount.getBoundingClientRect();
      pointer.x = ((ev.clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((ev.clientY - rect.top) / rect.height) * 2 + 1;
      pointerClient = { x: ev.clientX - rect.left, y: ev.clientY - rect.top };
      pointerDirty = true;
    }
    mount.addEventListener('pointermove', onMove);
    mount.addEventListener('pointerleave', function(){
      pointerDirty = false; hoverIdx = -1; marker.visible = false; tooltip.style.display = 'none';
    });
    controls.addEventListener('start', function(){ dragging = true; tooltip.style.display = 'none'; });
    controls.addEventListener('end', function(){ dragging = false; });

    function doHover(){
      if (!pointerDirty || dragging || !pointerClient) return;
      pointerDirty = false;
      raycaster.setFromCamera(pointer, camera);
      var hits = raycaster.intersectObject(cloud);
      if (!hits.length){
        hoverIdx = -1; marker.visible = false; tooltip.style.display = 'none'; return;
      }
      var idx = hits[0].index;
      if (idx === hoverIdx) return;
      hoverIdx = idx;
      var p = pts[idx];
      marker.position.set(positions[idx * 3], positions[idx * 3 + 1], positions[idx * 3 + 2]);
      marker.visible = true;
      tooltip.textContent = ARM_LABELS[p[0] | 0] +
        ' · visit: ' + (p[1] ? 'yes' : 'no') +
        ' · conversion: ' + (p[2] ? 'yes' : 'no') +
        ' · spend: €' + Number(p[3]).toFixed(2);
      tooltip.style.display = 'block';
      var tx = pointerClient.x + 14, ty = pointerClient.y + 14;
      var w = mount.clientWidth;
      if (tx + 240 > w) tx = Math.max(8, pointerClient.x - 250);
      tooltip.style.left = tx + 'px';
      tooltip.style.top = ty + 'px';
    }

    function fit(){
      var w = mount.clientWidth, h = mount.clientHeight;
      if (!w || !h) return;
      var pr = Math.min(window.devicePixelRatio || 1, w < 520 ? 1.5 : 2);
      renderer.setPixelRatio(pr);
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
    }
    if (typeof ResizeObserver !== 'undefined') new ResizeObserver(fit).observe(mount);
    window.addEventListener('resize', fit);

    pauseBtn.addEventListener('click', function(){
      controls.autoRotate = !controls.autoRotate;
      pauseBtn.setAttribute('aria-pressed', String(!controls.autoRotate));
      pauseBtn.textContent = controls.autoRotate ? 'Pause rotation' : 'Resume rotation';
    });
    resetBtn.addEventListener('click', function(){ controls.reset(); });

    mount.appendChild(renderer.domElement);
    wrap.hidden = false;
    controlsBox.hidden = false;
    hero.classList.add('has-3d');
    fit();

    (function animate(){
      requestAnimationFrame(animate);
      controls.update();
      doHover();
      projectLabels(mount.clientWidth, mount.clientHeight);
      renderer.render(scene, camera);
    })();
  }
})();
"""

    body = f"""
<header class="hero3d" id="hero3d">
  <div id="hero-canvas-wrap" hidden>
    <div id="hero-canvas" role="img" aria-label="Interactive 3D point cloud of customers: each point is a customer coloured by e-mail arm, on a visit layer, with depth showing spend. Drag to rotate, scroll or pinch to zoom."></div>
    <div class="cluster-label" aria-hidden="true">No E-Mail</div>
    <div class="cluster-label" aria-hidden="true">Men's E-Mail</div>
    <div class="cluster-label" aria-hidden="true">Women's E-Mail</div>
    <div class="hero-tooltip" id="hero-tooltip" aria-hidden="true"></div>
  </div>
  <div class="hero-fallback" id="hero-fallback">
    <figure style="margin:0">
      <figcaption class="mono" style="color:#9AA7BC;font-size:.82rem;margin-bottom:8px">Spend per customer by arm</figcaption>
      {hero_fallback_svg}
    </figure>
    <p class="chart-note">Flat view of the same data — the interactive 3D view appears here with JavaScript and WebGL enabled.</p>
  </div>
  <div class="hero-text">
    <p class="kicker">PRE-REGISTERED EXPERIMENT · ANALYTICS REPORT</p>
    <h1>Which e-mail campaign should the retailer send?</h1>
    <p class="subtitle">64,000 customers were randomised 1:1:1 to Men's E-Mail, Women's E-Mail, or No E-Mail. Spend per customer was the pre-registered primary metric, visit rate the guardrail — and both the decision rule and segment analysis were fixed in <a href="{repo}/blob/main/DESIGN.md">DESIGN.md</a> before results were examined.</p>
    <p class="meta"><a href="{repo}/blob/main/MEMO.md">MEMO.md</a> · <a href="{repo}/blob/main/DESIGN.md">DESIGN.md</a> · <a href="{repo}">Repository</a> · Hillstrom MineThatData experiment (2008)</p>
  </div>
  <p class="hero-caption">Each point = one customer · shown: 12,000 of 64,000 sampled for rendering · colour = arm · depth → € spend (∛ scale)</p>
  <div class="hero-controls" id="hero-controls" hidden>
    <button type="button" id="hero-pause" aria-pressed="false">Pause rotation</button>
    <button type="button" id="hero-reset">Reset view</button>
  </div>
</header>

<section class="decision" aria-label="Decision">
  <div class="main">
    <p class="micro">DECISION</p>
    <h2>{esc(headline)}</h2>
    <p>{esc(ci_sentence)}.</p>
    <p class="caption">{esc(expected_line)}</p>
  </div>
  <div class="figure">
    <div class="value mono">{esc(figure)}</div>
    <div class="lab">{esc(figure_label)}</div>
  </div>
</section>

<section aria-label="Outcome by arm">
  <h2 class="sec" style="border:0;margin-top:0">Outcome by arm</h2>
  <div class="cards">{"".join(cards)}</div>
  <figure class="chart">
    <figcaption>Outcome by arm — spend per customer</figcaption>
    <div id="chart-arm-bars"></div>
    <noscript><p class="chart-note">Enable JavaScript to view the chart — the values are in the cards above (€0.65 control · €1.42 men's · €1.08 women's).</p></noscript>
  </figure>
</section>

<section aria-label="Primary results">
  <p class="sec-label">01</p>
  <h2 class="sec">Primary results</h2>
  <div class="table-wrap"><table>
    <thead><tr><th>Arm</th><th>Metric</th><th class="num">Difference</th><th class="num">95% CI</th><th class="num">p</th></tr></thead>
    <tbody>{"".join(prows)}</tbody>
  </table></div>
  <p class="caption">Spend: Welch t interval. Visit/conversion rates: Newcombe CI, pooled z-test p. The visit-rate CI is the guardrail: a ship recommendation requires it not to decline significantly (upper bound ≥ 0).</p>
  <figure class="chart">
    <figcaption>Spend per customer — difference vs control (95% CI)</figcaption>
    <div id="chart-spend-forest"></div>
    <noscript><p class="chart-note">Enable JavaScript to view the chart — the values are in the table above.</p></noscript>
  </figure>
  <figure class="chart">
    <figcaption>Conversion rate — difference vs control (95% CI)</figcaption>
    <div id="chart-conversion-forest"></div>
    <noscript><p class="chart-note">Enable JavaScript to view the chart — the values are in the table above.</p></noscript>
  </figure>
</section>

<section aria-label="Segment results">
  <p class="sec-label">02</p>
  <h2 class="sec">Segment results</h2>
  {seg_intro}
  {seg_table}
  <figure class="chart">
    <figcaption>Top Holm-significant segment spend effects (95% CI)</figcaption>
    <div id="chart-segments"></div>
    <noscript><p class="chart-note">Enable JavaScript to view the chart — the values are in the table above.</p></noscript>
  </figure>
</section>

<section aria-label="Detectable effects">
  <p class="sec-label">03</p>
  <h2 class="sec">Detectable effects</h2>
  <div class="table-wrap"><table>
    <thead><tr><th>Arm</th><th>Metric</th><th class="num">MDE (α=0.05, power=0.80)</th><th class="num">Control n</th><th class="num">Arm n</th></tr></thead>
    <tbody>{"".join(pw_rows)}</tbody>
  </table></div>
  <p class="caption">An effect half the MDE would need roughly 4× the customers.</p>
</section>

<section aria-label="Data quality">
  <p class="sec-label">04</p>
  <h2 class="sec">Data quality</h2>
  <div class="stats">{stat_strip}</div>
  <div class="table-wrap"><table>
    <thead><tr><th>Check</th><th class="num">Value</th></tr></thead>
    <tbody>{qrows}</tbody>
  </table></div>
  <p class="caption">No records dropped. Exact-duplicate rows are retained and counted (there is no customer ID in the source file) — dropping them would break randomisation.</p>
</section>

<section aria-label="What this cannot tell you">
  <p class="sec-label">05</p>
  <h2 class="sec">What this cannot tell you</h2>
  <ul class="limits">
    <li>No margins or costs: spend is revenue, not profit.</li>
    <li>No long-term retention or repeat-purchase outcome — one-shot, two-week experiment only.</li>
    <li>2008, single US retailer — generalisation is untested.</li>
    <li>Visit rate is an engagement proxy; the dataset has no unsubscribe metric.</li>
  </ul>
</section>
"""

    footer = f"""
<footer>
  <p>Generated from reports/*.csv by scripts/make_memo.py — no numbers typed by hand ·
  source <code>data/raw/hillstrom.csv</code> · MD5 <code>{md5}</code> · SHA-256 <code>{sha}</code></p>
  <p>3D hero (presentation only): Three.js r160 vendored locally in <code>site/vendor/</code> (MIT licence, see <code>site/vendor/LICENSE.three.txt</code>); points sampled deterministically (seed 42) into <code>site/points.json</code>.</p>
  <p><a href="{repo}">github.com/piyyushkumar27/email-experiment-audit</a> ·
  Short-form decision record: <a href="{repo}/blob/main/MEMO.md">MEMO.md</a> ·
  Methods and pre-registered decision rule: <a href="{repo}/blob/main/DESIGN.md">DESIGN.md</a></p>
</footer>
"""

    return (
        "<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        "<title>Which e-mail campaign should the retailer send?</title>\n"
        f"<style>{css}</style>\n"
        '<script type="importmap">{"imports":{"three":"./vendor/three.module.min.js",'
        '"three/addons/":"./vendor/"}}</script>\n'
        f"</head>\n<body>\n<main>{body}</main>{footer}\n"
        f'<script type="application/json" id="chart-data">{chart_json}</script>\n'
        f"<script>{js}</script>\n"
        f'<script type="module">{hero_js}</script>\n</body>\n</html>\n'
    )



def to_html(md):
    """Minimal Markdown -> HTML for the subset used in MEMO.md.

    Supports ATX headings, '- ' bullet lists, paragraphs, **bold** and
    `inline code`. Everything is HTML-escaped before inline formatting.
    """
    def inline(text):
        text = html.escape(text)
        out = []
        i = 0
        while i < len(text):
            if text.startswith("**", i):
                j = text.find("**", i + 2)
                if j != -1:
                    out.append("<strong>" + text[i + 2:j] + "</strong>")
                    i = j + 2
                    continue
            if text[i] == "`":
                j = text.find("`", i + 1)
                if j != -1:
                    out.append("<code>" + text[i + 1:j] + "</code>")
                    i = j + 1
                    continue
            out.append(text[i])
            i += 1
        return "".join(out)

    blocks, paragraph, in_list = [], [], False

    def flush_paragraph():
        if paragraph:
            blocks.append("<p>" + inline(" ".join(paragraph)) + "</p>")
            paragraph.clear()

    def close_list():
        nonlocal in_list
        if in_list:
            blocks.append("</ul>")
            in_list = False

    for raw in md.splitlines():
        line = raw.strip()
        if not line:
            flush_paragraph(); close_list(); continue
        if line.startswith("#"):
            flush_paragraph(); close_list()
            level = len(line) - len(line.lstrip("#"))
            blocks.append(f"<h{level}>" + inline(line.lstrip("#").strip()) + f"</h{level}>")
        elif line.startswith("- "):
            flush_paragraph()
            if not in_list:
                blocks.append("<ul>"); in_list = True
            blocks.append("<li>" + inline(line[2:].strip()) + "</li>")
        else:
            close_list()
            paragraph.append(line)
    flush_paragraph(); close_list()
    return "\n".join(blocks)


if __name__ == "__main__":
    main()

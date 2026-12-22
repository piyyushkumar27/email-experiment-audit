#!/usr/bin/env python3
"""Build the standalone report page at site/index.html.

Run after scripts/analyze.py and scripts/make_memo.py. Everything on the
page is read from reports/*.csv, site/data.json, and MEMO.md — no numbers
are typed into this script. The output is a single self-contained HTML file
(inline CSS + inline SVG chart, no external assets) suitable for GitHub Pages
via .github/workflows/pages.yml. It supersedes the simple page written by
make_memo.py; MEMO.md remains the canonical short-form decision record.
"""

import html
import json
import pathlib
import re

import pandas as pd

R = pathlib.Path("reports")
SITE = pathlib.Path("site")
ARM_LABEL = {"mens": "Men's E-Mail", "womens": "Women's E-Mail", "control": "No E-Mail"}


def money(x):
    return f"€{x:,.2f}"


def pct(x):
    return f"{x * 100:.2f}%"


def pp(x):
    return f"{x * 100:+.2f} pp"


def fmt_p(p):
    return f"{p:.3g}" if p >= 0.001 else "<0.001"


def boldify(text):
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html.escape(text))


def decision_text(memo: str) -> str:
    match = re.search(r"## Decision\s*\n(.+?)(?:\n## |\Z)", memo, flags=re.S)
    return match.group(1).strip() if match else ""


def forest_svg(rows):
    """Horizontal CI plot for spend-per-customer differences vs control."""
    vals = [r.ci_low for r in rows] + [r.ci_high for r in rows] + [0.0]
    lo, hi = min(vals), max(vals)
    pad = (hi - lo) * 0.12 or 0.1
    lo, hi = lo - pad, hi + pad
    W, H, x0, x1 = 720, 150, 150, 560

    def X(v):
        return x0 + (v - lo) / (hi - lo) * (x1 - x0)

    parts = [
        f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" '
        f'aria-label="Spend per customer difference versus control with 95% CI">',
        f'<line x1="{X(0):.0f}" y1="18" x2="{X(0):.0f}" y2="{H - 34}" stroke="#333" stroke-width="1.5"/>',
    ]
    y = 44
    for r in rows:
        parts.append(f'<text x="8" y="{y + 4}" class="lab">{html.escape(ARM_LABEL[r.arm])}</text>')
        parts.append(
            f'<line x1="{X(r.ci_low):.0f}" y1="{y}" x2="{X(r.ci_high):.0f}" y2="{y}" '
            f'stroke="#2456a6" stroke-width="3"/>'
            f'<line x1="{X(r.ci_low):.0f}" y1="{y - 6}" x2="{X(r.ci_low):.0f}" y2="{y + 6}" stroke="#2456a6" stroke-width="2"/>'
            f'<line x1="{X(r.ci_high):.0f}" y1="{y - 6}" x2="{X(r.ci_high):.0f}" y2="{y + 6}" stroke="#2456a6" stroke-width="2"/>'
            f'<circle cx="{X(r.diff):.0f}" cy="{y}" r="5" fill="#2456a6"/>'
        )
        parts.append(
            f'<text x="{X(r.ci_high) + 10:.0f}" y="{y + 4}" class="lab">'
            f'{money(r.diff)} [{money(r.ci_low)}, {money(r.ci_high)}]</text>'
        )
        y += 52
    parts.append(
        f'<text x="{X(0):.0f}" y="{H - 12}" text-anchor="middle" class="lab">no effect (0)</text>'
        f'<text x="{x0}" y="{H - 12}" class="lab">{money(lo)}</text>'
        f'<text x="{x1}" y="{H - 12}" text-anchor="end" class="lab">{money(hi)}</text></svg>'
    )
    return "".join(parts)


CSS = """
body { font-family: -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
       margin: 0; background: #f6f7f8; color: #1a1a1a; }
main { max-width: 880px; margin: 2rem auto; background: #fff; padding: 2.5rem 3rem;
       border-radius: 8px; box-shadow: 0 1px 4px rgba(0,0,0,.08); line-height: 1.55; }
h1 { font-size: 1.7rem; margin-bottom: .3rem; }
h2 { font-size: 1.25rem; margin-top: 2.2rem; border-bottom: 1px solid #e3e7ec; padding-bottom: .3rem; }
.sub { color: #556; margin-top: 0; }
.decision { background: #eef4ff; border-left: 4px solid #2456a6; padding: 1rem 1.25rem; border-radius: 4px; }
.cards { display: flex; gap: 1rem; flex-wrap: wrap; }
.card { flex: 1 1 200px; border: 1px solid #dde3ea; border-radius: 8px; padding: 1rem 1.25rem; }
.card h3 { margin: 0 0 .5rem; font-size: 1rem; }
.card .big { font-size: 1.5rem; font-weight: 700; }
.card .small { color: #556; font-size: .9rem; }
table { border-collapse: collapse; width: 100%; font-size: .95rem; }
th, td { border-bottom: 1px solid #e3e7ec; padding: .45rem .6rem; text-align: left; }
th { background: #f0f3f7; }
td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
svg .lab { font-size: 13px; fill: #222; }
footer { max-width: 880px; margin: 0 auto 2rem; color: #667; font-size: .85rem; }
code { background: #eef1f4; padding: .1em .35em; border-radius: 4px; font-size: .9em; }
"""


def main() -> None:
    memo = pathlib.Path("MEMO.md").read_text()
    payload = json.loads((SITE / "data.json").read_text())
    primary = pd.read_csv(R / "primary_results.csv")
    segments = pd.read_csv(R / "segment_results.csv")
    power = pd.read_csv(R / "power.csv")
    quality = pd.read_csv(R / "quality.csv")
    summary = pd.read_csv(R / "arm_summary.csv")
    qd = dict(zip(quality.check, quality.value))

    cards = "".join(
        f'<div class="card"><h3>{html.escape(r.label)}</h3>'
        f'<div class="big">{money(r.spend_per_customer)}</div>'
        f'<div class="small">spend per customer<br>n = {int(r.n):,} · visit {pct(r.visit_rate)} · '
        f'conversion {pct(r.conversion_rate)}</div></div>'
        for r in summary.itertuples()
    )

    def prow(r):
        is_spend = r.metric == "spend_per_customer"
        f = money if is_spend else pp
        return (
            f"<tr><td>{html.escape(ARM_LABEL[r.arm])}</td><td>{html.escape(r.metric)}</td>"
            f'<td class="num">{f(r.diff)}</td>'
            f'<td class="num">[{f(r.ci_low)}, {f(r.ci_high)}]</td>'
            f'<td class="num">{fmt_p(r.p_value)}</td></tr>'
        )

    primary_rows_html = "".join(prow(r) for r in primary.itertuples())
    spend_rows = primary[primary.metric == "spend_per_customer"]

    sig = segments[segments.p_holm < 0.05].copy()
    if len(sig):
        sig["absdiff"] = sig["diff"].abs()
        top = sig.sort_values("absdiff", ascending=False).head(10)
        seg_rows = "".join(
            f"<tr><td><code>{html.escape(str(r.segment_col))}={html.escape(str(r.segment))}</code></td>"
            f"<td>{html.escape(ARM_LABEL[r.arm])}</td><td>{html.escape(r.metric)}</td>"
            f'<td class="num">{money(r.diff) if r.metric == "spend_per_customer" else pp(r.diff)}</td>'
            f'<td class="num">[{money(r.ci_low) if r.metric == "spend_per_customer" else pp(r.ci_low)}, '
            f'{money(r.ci_high) if r.metric == "spend_per_customer" else pp(r.ci_high)}]</td>'
            f'<td class="num">{r.p_holm:.3g}</td></tr>'
            for r in top.itertuples()
        )
        seg_html = (
            f"<p>{len(sig)} segment comparisons survive Holm correction at 0.05 "
            f"(largest effects shown; exploratory — see DESIGN.md §5).</p>"
            f"<table><tr><th>Segment</th><th>Arm</th><th>Metric</th>"
            f'<th class="num">Difference</th><th class="num">95% CI</th><th class="num">Holm p</th></tr>'
            f"{seg_rows}</table>"
        )
    else:
        seg_html = "<p>No segment comparison survives Holm correction at 0.05 — no heterogeneous effect found.</p>"

    power_rows_html = "".join(
        f"<tr><td>{html.escape(ARM_LABEL[r.arm])}</td><td>{html.escape(r.metric)}</td>"
        f'<td class="num">{money(r.mde) if r.metric == "spend_per_customer" else pp(r.mde)}</td>'
        f'<td class="num">{int(r.control_n):,}</td><td class="num">{int(r.treatment_n):,}</td></tr>'
        for r in power.itertuples()
        if r.metric in ("spend_per_customer", "conversion_rate")
    )
    quality_rows_html = "".join(
        f"<tr><td>{html.escape(str(r.check))}</td><td class=\"num\">{int(r.value):,}</td></tr>"
        for r in quality.itertuples()
    )
    source = payload.get("source", {})

    html_doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Which e-mail campaign should the retailer send?</title>
<style>{CSS}</style>
</head>
<body>
<main>
<h1>Which e-mail campaign should the retailer send?</h1>
<p class="sub">Hillstrom MineThatData e-mail experiment (2008) · 64,000 customers randomised
1:1:1 to Men's E-Mail, Women's E-Mail, or No E-Mail · primary metric: spend per customer ·
guardrail: visit rate · design fixed in <a href="https://github.com/piyyushkumar27/email-experiment-audit/blob/main/DESIGN.md"><code>DESIGN.md</code></a> before results were examined.</p>

<div class="decision">{boldify(decision_text(memo))}</div>

<h2>Outcome by arm</h2>
<div class="cards">{cards}</div>

<h2>Primary results (arm − control)</h2>
{forest_svg(spend_rows.itertuples())}
<table>
<tr><th>Arm</th><th>Metric</th><th class="num">Difference</th><th class="num">95% CI</th><th class="num">p</th></tr>
{primary_rows_html}
</table>
<p>Spend: Welch t interval. Visit/conversion rates: Newcombe CI, pooled z-test p.
The visit-rate CI is the guardrail: a ship recommendation requires it not to
decline significantly (upper bound ≥ 0).</p>

<h2>Segment results (exploratory, Holm-adjusted)</h2>
{seg_html}

<h2>Detectable effects at this sample size</h2>
<table>
<tr><th>Arm</th><th>Metric</th><th class="num">MDE (α=0.05, power=0.80)</th><th class="num">Control n</th><th class="num">Arm n</th></tr>
{power_rows_html}
</table>
<p>An effect half the MDE would need roughly 4× the customers.</p>

<h2>Data quality</h2>
<table><tr><th>Check</th><th class="num">Value</th></tr>{quality_rows_html}</table>
<p>No records dropped. Exact-duplicate rows are retained and counted (there is no
customer ID in the source file).</p>

<h2>What this cannot tell you</h2>
<ul>
<li>No margins or costs: spend is revenue, not profit.</li>
<li>No long-term retention or repeat-purchase outcome — one-shot, two-week experiment only.</li>
<li>2008, single US retailer — generalisation is untested.</li>
<li>Visit rate is an engagement proxy; the dataset has no unsubscribe metric.</li>
</ul>
</main>
<footer>
Generated by <code>python scripts/make_report.py</code> from <code>reports/*.csv</code> and <code>MEMO.md</code> ·
source file <code>{html.escape(str(source.get("file", "")))}</code> ·
MD5 <code>{html.escape(str(source.get("md5", "")))}</code> ·
SHA-256 <code>{html.escape(str(source.get("sha256", "")))}</code><br>
Short-form decision record: <code>MEMO.md</code> · Methods and pre-registered decision rule: <code>DESIGN.md</code>
</footer>
</body>
</html>
"""
    (SITE / "index.html").write_text(html_doc)
    print("Wrote site/index.html")


if __name__ == "__main__":
    main()

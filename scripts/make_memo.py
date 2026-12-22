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
            f"- `{r.segment_col}={r.segment}`, {ARM_LABEL[r.arm]}: {r.metric} difference "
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

    # static page
    payload = json.loads((SITE / "data.json").read_text())
    html_memo = to_html(memo)
    source_sha = str(payload.get("source", {}).get("sha256", ""))[:12]
    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Memo: which e-mail campaign should the retailer send?</title>
<style>
body {{ font-family: -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
       margin: 0; background: #f6f7f8; color: #1a1a1a; }}
main {{ max-width: 760px; margin: 2rem auto; background: #fff; padding: 2.5rem 3rem;
       border-radius: 8px; box-shadow: 0 1px 4px rgba(0,0,0,.08); line-height: 1.55; }}
h1 {{ font-size: 1.6rem; }} h2 {{ font-size: 1.2rem; margin-top: 2rem; }}
code {{ background: #eef1f4; padding: .1em .35em; border-radius: 4px; font-size: .9em; }}
footer {{ max-width: 760px; margin: 0 auto 2rem; color: #667; font-size: .85rem; text-align: center; }}
</style>
</head>
<body>
<main>
{html_memo}
</main>
<footer>Generated by scripts/make_memo.py from reports/*.csv{(" · source sha256 " + source_sha + "…") if source_sha else ""}</footer>
</body>
</html>
"""
    (SITE / "index.html").write_text(html)
    print("Wrote MEMO.md and site/index.html")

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

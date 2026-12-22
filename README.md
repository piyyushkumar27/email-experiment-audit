# Email Experiment Audit

Which e-mail campaign should a retailer send — **Men's E-Mail**, **Women's
E-Mail**, or **none** — and to which segments? This repository is a fully
reproducible analysis of Kevin Hillstrom's MineThatData E-Mail Analytics and
Data Mining Challenge experiment (2008): 64,000 customers randomised 1:1:1,
primary metric **spend per customer**, guardrail **visit rate**, decision rule
and segment analysis pre-registered in [`DESIGN.md`](DESIGN.md) before results
were examined. Every number in [`MEMO.md`](MEMO.md) is generated from
`reports/*.csv` — nothing is hand-typed.

TODO: add the live GitHub Pages URL here after the first successful deploy.
TODO: confirm the dataset attribution/licence wording Hillstrom requires.
TODO: add a maintainer contact for questions about the analysis.

## Decision

See [`MEMO.md`](MEMO.md) for the generated decision and expected impact, and
the rendered report (GitHub Pages, from `site/`) for charts and tables.

## Run it

```bash
pip install -r requirements.txt
python scripts/download.py    # fetch + checksum-verify the raw CSV -> data/raw/
python scripts/analyze.py     # reports/*.csv + site/data.json
python scripts/make_memo.py   # MEMO.md + site/index.html (memo page)
python scripts/make_report.py # final standalone report -> site/index.html
```

## Files

| Path | What it is |
|---|---|
| `DESIGN.md` | Pre-registration: design, metrics, guardrail, decision rule, segment family, limitations |
| `scripts/download.py` | Downloads the original 64,000-row CSV and verifies MD5/SHA-256 before use |
| `scripts/analyze.py` | Primary/segment/power/quality tables (Welch t for spend; Newcombe CIs for rates; Holm across segments) |
| `scripts/make_memo.py` | Applies the DESIGN.md decision rule to `reports/*.csv` → `MEMO.md` |
| `scripts/make_report.py` | Builds the standalone HTML report page in `site/` |
| `reports/*.csv` | `primary_results`, `segment_results`, `power`, `quality`, `arm_summary` |
| `site/` | GitHub Pages payload (`index.html`, `data.json`); deployed by `.github/workflows/pages.yml` |

## Caveats (from DESIGN.md)

Spend is **revenue, not profit** (no margins/costs in the data). One-shot,
two-week experiment from a single US retailer in 2008. Visit rate is an
engagement proxy; there is no unsubscribe metric. Duplicate rows (no customer
ID in the source) are retained and counted in `reports/quality.csv`.

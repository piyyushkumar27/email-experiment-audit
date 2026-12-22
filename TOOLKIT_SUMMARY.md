# Toolkit summary — experiment-audit refactor & multi-experiment rollout

**Date:** 2026-12-22 · **Branch:** `arena/d72209d9-email-experiment-audit` · PR → `main`

## What was delivered

The single-experiment Hillstrom analysis was refactored into a reusable
package, `experiment_audit`, that runs the same pre-registered audit pipeline
on any randomised-experiment CSV + YAML config, and was then applied to three
experiments. A multi-experiment index page and per-experiment report pages
are published under `site/` (GitHub Pages); the original Hillstrom report
remains live at the root URL unchanged.

## Files created / changed

**New package `experiment_audit/`** (no new heavy dependencies — pandas/numpy/scipy only):

| File | Purpose |
|---|---|
| `__init__.py`, `__main__.py` | Package metadata; `python -m experiment_audit` entry point |
| `loader.py` | CSV/schema checks, arm mapping (label or one-hot), derived columns, segment bins, quality rows incl. SRM |
| `prereg.py` | Generates `DESIGN.md` from config **before** outcome analysis |
| `stats.py` | Welch/Newcombe estimators, Holm, MDE, Bayesian summaries (exact Hillstrom numerics preserved) |
| `cuped.py` | CUPED with θ estimated on control; raw + adjusted CIs, variance-reduction % |
| `sequential.py` | Pocock constant bounds (MVN rectangle probability + bisection; K=4 bound 2.361), look evaluation |
| `uplift.py` | Transformed-outcome per-segment uplift, bootstrap CIs (normal for n>10k), Holm |
| `report.py` | Decision rule, memo + HTML report rendering (every number from `reports/*.csv`), index page builder |
| `cli.py` | `run` and `build-site` commands; YAML-subset config parser |

**Configs:** `configs/{hillstrom,cookie_cats,gerber,criteo}.yaml` (pre-registration: arms, metrics, guardrail, segments, covariate, sequential looks, limitations).

**Results:** `results/{hillstrom,cookie-cats,gerber-social-pressure}/` — each with generated `DESIGN.md`, `MEMO.md`, `reports/*.csv` (9 tables incl. `cuped_results`, `sequential_results`, `uplift_results`, `bayes_results`), `site/index.html` + `data.json`.

**Site:** `site/experiments.html` (toolkit-generated multi-experiment index: dataset, arms, n, primary result, decision, link per experiment) and `site/experiments/<id>/` pages. Root `site/index.html` (Hillstrom) untouched.

**Data/docs:** `data/manifest.json` (provenance), `scripts/download_{criteo,cookie_cats,gerber}.py` (checksum-verifying fetchers), `README.md` (restructured as toolkit overview), `tests/` (3 files), `tests/fixtures/hillstrom_expected_primary.csv` (regression baseline).

**Unchanged:** root `DESIGN.md`, `MEMO.md`, `reports/`, `scripts/analyze.py`, `scripts/make_memo.py`, `scripts/download.py`, `.github/workflows/pages.yml` — kept as the regression baseline.

## Regression gate (critical) — PASSED

Hillstrom through the new package vs the pre-refactor baseline:

- `primary_results.csv`: all 6 rows, max abs difference **0.0** across `diff/ci_low/ci_high/p_value/n_arm/n_control` (tolerance was 1e-9) — bitwise identical.
- MEMO decision line: **identical** — `**Ship Men's E-Mail.** … Expected impact: about €7,698.27 per 10,000 customers.`
- Enforced by `tests/test_regression.py` (2 tests).

## Test results

```
.venv/bin/python -m pytest tests -q   →  12 passed, exit code 0
```

Covers: Hillstrom regression gate (2), stats unit tests (6: Welch, Newcombe, dispatch, Holm, MDE, Bayes), Pocock bound reference values (K=1 → 1.960, K=4 → 2.361), synthetic end-to-end ship/no-ship decisions incl. negative-significant wording, config parser. Generated-page JS validated separately: `node --check` clean on all pages; DOM-stub runtime renders all charts (Hillstrom 9/14/14/19 SVG elements; Cookie Cats 6/8/8/13; Gerber 15/26/–/49).

## Experiment results

| Experiment | n | Primary result (vs control) | Decision |
|---|---|---|---|
| Hillstrom | 64,000 | Men's spend +€0.77 [€0.49, €1.05]; Women's +€0.42 [€0.17, €0.68] | Ship Men's E-Mail (€7,698.27 / 10k customers) |
| Cookie Cats | 90,189 | retention_7 −0.82pp [−1.33, −0.31], p=0.0016; retention_1 guardrail clean | Do not ship (gate_40 hurts retention) |
| Gerber–Green–Larimer | 344,084 | Neighbors turnout +8.13pp [7.60, 8.66]; Self +4.85pp; Hawthorne +2.57pp; Civic Duty +1.79pp | Ship Neighbors mailer |

All three reproduce their published headline findings. CUPED: Hillstrom history θ≈0.0007 (0.03% variance reduction — covariate nearly uninformative for spend); Gerber age θ≈0.0040 (1.65%); Cookie Cats N/A (no pre-period covariate — documented, not misused).

## Dataset provenance (see `data/manifest.json` for full record)

| Dataset | Source URL | SHA-256 | Licence | Status |
|---|---|---|---|---|
| Hillstrom | minethatdata.com (publisher) | `0e589332…91291aece` (MD5 `0af45f3c…b809`, publisher's published value) | Educational/challenge reuse | Analysed; regression-pinned |
| Cookie Cats | GitHub mirror `ryanschaub/Mobile-Games-A-B-Testing-with-Cookie-Cats` (DataCamp/Kaggle origin) | `5ab54d76…4d17ee342c46bd` | **Unconfirmed** — raw file not redistributed (gitignored); MD5 matches an independent repo's published value | Analysed |
| Gerber et al. 2008 | GitHub mirror `TarekDib03/Analytics` (course replication CSV) | `b04b5bb7…e36d8f9e5d2b2f7a6054311b1c` | Academic replication/teaching reuse; raw file not redistributed | Analysed |
| Criteo Uplift v2.1 | `go.criteo.net/criteo-research-uplift-v2.1.csv.gz`; mirror `maks-sh/scikit-uplift-data` (criteo10) | `020cfae1…4f8b44` (1/10 file); `2716e1bf…f616dc` (full) | CC BY-NC-SA 4.0 | **Not fetched** — sandbox egress blocked (TLS EOF on official host, GitHub release assets, and Hugging Face). Config + fetch script shipped; Gerber run as the third experiment per the fallback clause. Nothing faked. |

## TODOs / follow-ups

1. **Criteo**: on an unrestricted network run `python scripts/download_criteo.py`, then `python -m experiment_audit run --input data/raw/criteo.csv --config configs/criteo.yaml --outdir results/criteo-uplift` and rebuild the site index.
2. Cookie Cats publisher licence is unconfirmed — replace the mirror provenance if Tactile/DataCamp terms are located; raw CSV stays out of git meanwhile.
3. Add O'Brien-Fleming alpha-spending if a future dataset has genuine interim-look timestamps (current sequential check uses cumulative-sample fractions in file order — documented in `experiment_audit/sequential.py`).
4. Consider a `pyproject.toml` packaging step if the toolkit is to be installed rather than run from the repo root.

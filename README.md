# An experiment audit toolkit

A reusable **pre-registered experiment-audit pipeline**: point it at any
randomised-experiment CSV plus a YAML config, and it produces a fixed-horizon
analysis with a pre-registered decision rule, segment + CUPED + sequential +
uplift diagnostics, a decision memo, and a rendered report page — with every
number generated from that experiment's `reports/*.csv` (nothing hand-typed).

Three experiments are run through the same pipeline (see
[`results/`](results/) and the multi-experiment index
[`site/experiments.html`](site/experiments.html)):

| Experiment | Design | Primary metric | Decision |
|---|---|---|---|
| **Hillstrom e-mail** (MineThatData 2008) | Men's / Women's E-Mail vs none, 64,000 customers | spend per customer | **Ship Men's E-Mail** (+€0.77, 95% CI [€0.49, €1.05]) |
| **Cookie Cats** (Tactile, gate 30→40) | gate_40 vs gate_30, 90,189 players | 7-day retention | **Do not ship** — gate_40 significantly reduces retention (−0.82pp) |
| **Gerber–Green–Larimer** (2008) | 4 mailers vs control, 344,084 voters | turnout | **Ship Neighbors mailer** (+8.13pp) |

A fourth experiment, **Criteo Uplift**, is fully configured
([`configs/criteo.yaml`](configs/criteo.yaml)) with a checksum-verifying
fetch script ([`scripts/download_criteo.py`](scripts/download_criteo.py)) but
could not be downloaded from the build sandbox (all egress routes failed TLS);
per the task's fallback clause the Gerber experiment was run as the third
experiment instead. See [`data/manifest.json`](data/manifest.json) and
[`TOOLKIT_SUMMARY.md`](TOOLKIT_SUMMARY.md) for the honest provenance trail.

- **Live reports:** https://piyyushkumar27.github.io/email-experiment-audit/
  (Hillstrom report at the root URL; index of all experiments at
  `/experiments.html`)

## Method (same pipeline, every dataset)

1. **Load + quality** (`experiment_audit/loader.py`) — CSV schema checks, arm
   mapping (label column or one-hot), boolean coercion, derived columns,
   segment bins; quality rows (rows, missing, duplicates — retained, never
   silently dropped — per-arm counts, optional SRM chi-square) →
   `reports/quality.csv`.
2. **Pre-register** (`experiment_audit/prereg.py`) — `DESIGN.md` is generated
   from the config *before* any outcome analysis, fixing metrics, guardrail,
   tiered decision rule, and segment family.
3. **Primary analysis** (`experiment_audit/stats.py`) — treatment-vs-control
   differences with 95% CIs (Welch t for means; Newcombe hybrid-score CI +
   pooled z for proportions), Holm-adjusted segment family, MDE/power,
   Bayesian posterior summaries (flat priors) alongside.
4. **CUPED** (`experiment_audit/cuped.py`) — θ = cov/var estimated on control
   only; raw and CUPED CIs both reported with variance-reduction %. Skipped
   (documented) when no pre-period covariate exists.
5. **Sequential check** (`experiment_audit/sequential.py`) — Pocock constant
   bounds (overall α=0.05, information fractions from the config; bound by
   multivariate-normal rectangle probability + bisection). Diagnostic only —
   the fixed-horizon decision stands.
6. **Uplift segmentation (exploratory)** (`experiment_audit/uplift.py`) —
   transformed-outcome estimator per pre-declared segment, bootstrap CIs
   (normal approximation only for very large segments), Holm correction.
7. **Report** (`experiment_audit/report.py`, `cli.py`) — `MEMO.md` + a
   standalone `site/index.html`, every figure pulled from the CSVs above.

Dependencies: pandas / numpy / scipy only (no sklearn — the uplift estimator
is implemented directly).

## Run it

```bash
pip install -r requirements.txt
python scripts/download.py             # Hillstrom CSV -> data/raw/ (checksum-verified)
python scripts/download_cookie_cats.py # Cookie Cats CSV -> data/raw/
python scripts/download_gerber.py      # Gerber CSV -> data/raw/

python -m experiment_audit run --input data/raw/hillstrom.csv \
    --config configs/hillstrom.yaml --outdir results/hillstrom
python -m experiment_audit run --input data/raw/cookie_cats.csv \
    --config configs/cookie_cats.yaml --outdir results/cookie-cats
python -m experiment_audit run --input data/raw/gerber.csv \
    --config configs/gerber.yaml --outdir results/gerber-social-pressure

python -m experiment_audit build-site --results results --site-dir site
python -m pytest tests -q              # incl. the Hillstrom regression gate
```

Each `results/<experiment>/` contains `DESIGN.md`, `MEMO.md`, `reports/*.csv`
(`primary_results`, `segment_results`, `power`, `quality`, `arm_summary`,
`cuped_results`, `sequential_results`, `uplift_results`, `bayes_results`) and
`site/` (`index.html`, `data.json`).

## Regression guarantee

Refactoring the original Hillstrom scripts into the package changed **no
numbers**: `tests/test_regression.py` asserts the toolkit's Hillstrom
`primary_results.csv` equals the pre-refactor baseline (committed fixture in
`tests/fixtures/`, identical to root `reports/primary_results.csv`) to 1e-9
(in practice bitwise), and that the MEMO decision line is identical.

## Layout

| Path | What it is |
|---|---|
| `experiment_audit/` | The toolkit package: `loader`, `prereg`, `stats`, `cuped`, `sequential`, `uplift`, `report`, `cli` |
| `configs/*.yaml` | Per-experiment pre-registration configs (arms, metrics, segments, decision inputs) |
| `results/<experiment>/` | Toolkit outputs per experiment (DESIGN.md, MEMO.md, reports/, site/) |
| `site/` | GitHub Pages payload: Hillstrom report (root, legacy pipeline), `experiments.html` index, `experiments/<id>/` per-experiment pages |
| `data/manifest.json` | Dataset provenance: source URL, licence, MD5/SHA-256, row counts, status |
| `scripts/download*.py` | Checksum-verifying dataset fetchers (raw files are gitignored) |
| `DESIGN.md`, `MEMO.md`, `reports/`, `scripts/analyze.py`, `scripts/make_memo.py` | Original Hillstrom analysis (kept as the regression baseline; root `site/index.html` is its page) |
| `tests/` | Regression gate + unit/smoke tests |

## Limitations

- Decisions use fixed-horizon 95% CIs; the sequential (Pocock) check is a
  diagnostic — datasets here have no usable timestamps, so looks are
  cumulative-sample fractions in file order.
- CUPED needs a genuine pre-period covariate; Cookie Cats has none
  (retention_1 is post-treatment), so it is not applied there.
- Segment/uplift analyses are exploratory, Holm-adjusted, and cannot overturn
  the pre-registered decision rule. Cookie Cats' gamerounds segment is
  post-treatment by construction.
- Hillstrom spend is revenue, not profit; the experiment is one-shot (2008,
  single retailer). Cookie Cats' licence is unconfirmed — raw data is not
  redistributed. Criteo was unreachable from the build sandbox (see above);
  run `scripts/download_criteo.py` on an unrestricted network to execute it.

# Email Experiment Audit — EMAIL-2026-014

A complete, reproducible A/B-test audit package for an email subject-line experiment:
**frozen pre-registration → seeded synthetic dataset → stdlib-only analysis →
guardrail-checked decision memo**. The analysis script reads the decision rules from the
pre-registration config and applies them mechanically, so the verdict cannot be negotiated
after seeing the p-value.

> **Data notice:** [`data/email_experiment.csv`](data/email_experiment.csv) is *synthetic and
> illustrative* (seeded generator in [`src/generate_data.py`](src/generate_data.py)). No real
> subscriber data were used. The clone-and-run story, the statistics, and the audit discipline
> are real; the effect sizes demonstrate the textbook "inconclusive primary" scenario.

## Verdict in one line

> **EXTEND/REPLICATE — do not ship Variant B on this evidence.**
> Primary CTR: A 2.501% vs B 2.768% → **+0.267pp, 95% CI [−0.022, +0.557]pp, p = 0.071**;
> guardrails pass; secondaries do not survive Holm correction; see
> [`docs/DECISION_MEMO.md`](docs/DECISION_MEMO.md).

## Experiment at a glance

| | |
|---|---|
| **Variants** | A: generic subject · B: benefit-led subject + personalised preview (body/CTA identical) |
| **Unit / allocation** | Subscriber-level, 50/50, 24,000 assigned per arm |
| **Primary metric** | Click-through rate per delivered email, 7-day window (opens demoted to diagnostic due to Apple MPP) |
| **Design** | Baseline 3.0%, relative MDE 15%, α = 0.05 two-sided, power 80% → 24,193 delivered/arm |
| **Guardrails** | Unsubscribe margin +0.10pp · spam-complaint margin +0.03pp (upper 95% CI must be below) |
| **Decision rule** | Ship / futility / replicate / invalid — frozen in [`PREREGISTRATION.md`](PREREGISTRATION.md) §7 before send |

## Quick start (no dependencies beyond Python ≥ 3.9 stdlib)

```bash
git clone https://github.com/piyyushkumar27/email-experiment-audit.git
cd email-experiment-audit

python3 src/generate_data.py   # regenerate the synthetic dataset (seed 20261201)
python3 src/analyze.py         # DQ/SRM checks + results + figures + verdict
python3 -m unittest discover -s tests -v
```

`src/analyze.py` prints the headline numbers and writes `outputs/decision.json` plus all
tables/figures. The numbers in the memos are generated from these outputs, not hand-typed.

## Repository map

```
PREREGISTRATION.md            Frozen plan: hypotheses, metrics, margins, decision rule (2026-11-27)
config/preregistration.json   Machine-readable thresholds consumed by the analysis code
data/
  email_experiment.csv        Synthetic user-level dataset: 48,000 rows, one per randomised subscriber
  data_dictionary.csv         Column definitions and analysis roles
src/
  generate_data.py            Seeded synthetic-data generator (documented design intent)
  stats.py                    Stdlib statistics: pooled z-test, Wilson/Newcombe CIs, RR log-CI,
                              chi-square SRM, Holm correction, sample-size / MDE helpers
  analyze.py                  End-to-end audit: integrity checks, primary/secondary/guardrail
                              estimation, subgroups, sensitivities, decision engine, SVG figures
docs/
  DECISION_MEMO.md            Ship/no-ship memo for stakeholders (plain-language verdict)
  AUDIT_REPORT.md             Full technical audit: integrity, results, robustness, limitations
outputs/
  decision.json               Machine-readable verdict + input-file SHA-256 provenance
  tables/                     primary/secondary/guardrail/subgroup/sensitivity/power/DQ CSVs
  figures/                    primary_effect_ci.svg · funnel.svg · subgroup_forest.svg
tests/test_stats.py           Unit tests for the statistics helpers (stdlib unittest)
```

## Headline results

| Analysis | Result |
|---|---|
| **Primary CTR (B−A)** | **+0.267pp** [−0.022, +0.557], +10.7% relative [−0.9%, +23.5%], **p = 0.071** → inconclusive |
| Unsubscribe guardrail | −0.017pp, upper bound +0.059pp < +0.10pp margin ✅ |
| Spam-complaint guardrail | −0.008pp, upper bound +0.016pp < +0.03pp margin ✅ |
| Opens (diagnostic) | +0.97pp, Holm p = 0.073 — not significant after correction; MPP-inflated either way |
| Conversions | +0.17pp, Holm p = 0.086 — suggestive, cannot override the primary |
| Subgroups | new +0.68pp / established +0.22pp / dormant −0.21pp; interactions p ≥ 0.054 → exploratory only |
| Integrity | SRM p = 1.000 (exact allocation), 0 critical DQ failures, covariates balanced ≤0.8pp |

## Methodological highlights (what this audit demonstrates)

- **Pre-registration with teeth:** thresholds live in `config/preregistration.json`; the decision
  engine in `src/analyze.py` implements ship / futility / replicate / invalid exactly as frozen.
- **Modern email measurement:** opens treated as MPP-contaminated diagnostics; clicks are primary;
  bot-click sensitivity pre-specified.
- **Appropriate intervals for rare events:** Newcombe hybrid-score CIs for differences (not Wald),
  which behave sensibly for spam complaints at 4-vs-2 events.
- **Multiplicity honesty:** Holm correction across the secondary family; subgroup interaction
  screens instead of within-subgroup significance fishing; no post-hoc power.
- **Non-inferiority guardrails:** pass = upper CI bound below a pre-set absolute margin, stated
  as “rule out increases above X”, never as “proven zero harm”.
- **Reproducibility without a stack:** pure-standard-library Python, seeded data generation,
  hash-pinned inputs, generated (not pasted) tables and figures.

## Reading order

1. [`PREREGISTRATION.md`](PREREGISTRATION.md) — what was promised before the data existed.
2. [`docs/DECISION_MEMO.md`](docs/DECISION_MEMO.md) — the decision and its business framing.
3. [`docs/AUDIT_REPORT.md`](docs/AUDIT_REPORT.md) — full evidence, caveats, replication sizing.
4. `outputs/tables/*.csv` — every number, inspectable.

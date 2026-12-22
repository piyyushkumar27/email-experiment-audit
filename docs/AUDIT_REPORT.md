# Audit report — EMAIL-2026-014

**Experiment:** Benefit-led subject line + personalised preview text (B) vs. generic newsletter subject (A)
**Pre-registered:** 2026-11-27 · **Send:** 2026-12-01 09:00 IST · **Window:** 7 days · **Analysis:** 2026-12-15
**Governing document:** [`../PREREGISTRATION.md`](../PREREGISTRATION.md) + [`../config/preregistration.json`](../config/preregistration.json)
**Verdict (pre-registered rule, applied mechanically): EXTEND/REPLICATE — do not ship on this evidence**
**Data:** synthetic, seeded, illustrative (`src/generate_data.py`, seed 20261201) — no real subscriber data. All numbers below are reproduced by `python3 src/analyze.py` from the committed CSV; input hashes are in `outputs/decision.json`.

---

## 1. Executive summary

| Question | Answer |
|---|---|
| Did the experiment run as designed? | Yes — assignment, denominators, windows and logging all check out (§3). |
| Did B beat A on the primary metric? | Point estimate +0.267pp CTR (+10.7% relative), but 95% CI **[−0.022, +0.557]pp** includes 0; **p = 0.071**. Inconclusive, leaning positive. |
| Any guardrail harm? | No — unsubscribe upper bound +0.059pp < +0.10pp margin; spam upper bound +0.016pp < +0.03pp margin (§4.3). |
| Do secondaries rescue a ship? | No — open/conversion raw p < 0.05, but **Holm-adjusted p = 0.073 / 0.086**; and secondaries cannot override the primary rule by design (§4.2). |
| Do subgroups justify a partial rollout? | No — interactions vs. rest are p = 0.099 / 0.731 / 0.054; hypothesis-generating only (§4.4). |
| Decision | **Replicate with a fresh powered sample; do not ship, do not kill** (§5). |

## 2. Design recap (as pre-registered)

- **Unit/allocation:** subscriber-level, 50/50, assigned once pre-send; target 24,000 assigned/arm.
- **Primary:** CTR per delivered email within 7 days. Chosen over opens because Apple Mail Privacy Protection makes recorded opens a mixture of human opens and machine pre-fetches.
- **Design assumptions:** baseline CTR 3.0%, relative MDE 15% (+0.45pp), α = 0.05 two-sided, power 80% → 24,193 delivered/arm required.
- **Guardrails:** unsubscribe margin +0.10pp, spam-complaint margin +0.03pp (upper 95% CI must be below margin).
- **Minimum worthwhile effect:** +0.15pp absolute (futility bound).
- **Monitoring:** fixed horizon; no peeking, no early stop, no pooling-after-peek without an alpha-spending plan.
- **Multiplicity:** one primary test; 3 secondaries Holm-adjusted as a family; subgroups/sensitivities pre-specified and labelled exploratory/supportive.

## 3. Data integrity audit

All checks come from `outputs/tables/data_quality_checks.csv` (generated, not hand-typed):

| Check | Result |
|---|---|
| Rows / unique `user_id` | 48,000 / 48,000 — no duplicates |
| Variant coding | Only {A, B} |
| Event logic | 0 violations: clicks, opens, unsubscribes, complaints, bot flags only where delivered/clicked as appropriate; `bounced_hard = 1 − delivered` for every row |
| Attribution window | 0 clicks beyond 168h |
| **SRM (assigned vs 50/50)** | A = 24,000, B = 24,000; χ² = 0.000, **p = 1.000** (fail threshold p < 0.001) — pass. *Note:* allocation in this dataset is exact by construction, so the assigned-count SRM is uninformative here; the substantive balance evidence is in delivered counts and covariates below. In production data this check is a real tripwire and must not be weakened because it passed trivially on synthetic data. |
| Delivered balance | A 23,549 (451 hard bounces, 1.88%) vs B 23,554 (446, 1.86%) — difference 5 emails |
| Covariate balance (max \|B−A\| share) | tenure segment 0.52pp · mail client 0.76pp · device 0.28pp — no meaningful imbalance |

**Audit judgement:** no critical check failed, so the experiment is *decidable* — the inconclusive result in §4 is a property of the evidence, not of broken logging. (Had SRM failed at p < 0.001 the pre-registered verdict would have been INVALID regardless of the click numbers.)

## 4. Results

### 4.1 Primary metric

| Arm | Delivered (n) | Clicks | CTR | Open rate (diag.) | Conversions |
|---|---:|---:|---:|---:|---:|
| A | 23,549 | 589 | 2.501% | 32.27% | 177 (0.752%) |
| B | 23,554 | 652 | 2.768% | 33.24% | 217 (0.921%) |
| **B − A** | | **+63 clicks** | **+0.267pp** | +0.974pp | +0.170pp |

- **Absolute effect:** +0.267pp, **95% Newcombe CI [−0.022, +0.557]pp**
- **Relative effect:** RR 1.107 → **+10.7% uplift**, 95% CI **[−0.9%, +23.5%]** (log method)
- **Test:** pooled two-proportion z = 1.81, **two-sided p = 0.0705**
- **Precision vs design:** achieved MDE at the observed 2.50% control rate is +0.403pp (16.1% relative) — the study as realised could reliably catch effects ≳0.40pp, and the observed +0.27pp is below that. Hence the CI, not the p-value alone, is the translation: **effects > +0.56pp are effectively ruled out; effects between 0 and +0.56pp remain plausible; a small negative effect (≥ −0.02pp) is also just inside the interval.**

![Primary CI](../outputs/figures/primary_effect_ci.svg)

This is the textbook inconclusive zone and precisely the case the pre-registered three-way rule (ship / futility / replicate) exists for: p ≥ 0.05 blocks “ship”; upper bound +0.557pp ≥ +0.15pp minimum worthwhile blocks “kill”.

### 4.2 Secondary metrics (Holm family of 3)

| Metric | A | B | Diff (pp) | 95% CI (pp) | Raw p | Holm p |
|---|---:|---:|---:|---:|---:|---:|
| Open / delivered *(diagnostic)* | 32.269% | 33.243% | +0.974 | [+0.126, +1.821] | 0.0243 | **0.0730** |
| Conversion / delivered | 0.752% | 0.921% | +0.170 | [+0.005, +0.335] | 0.0432 | **0.0864** |
| Click-to-open *(diagnostic)* | 7.409% | 8.123% | +0.714 | [−0.132, +1.559] | 0.0978 | **0.0978** |

Interpretation discipline:

- Raw-p “significance” for opens and conversions evaporates under the pre-registered Holm correction. Reporting only raw p-values here would manufacture two false wins out of three tries.
- Even uncorrected, these could not license shipping. The pre-registration states secondaries are supportive; a confirmatory claim lives or dies with the primary.
- Open-based metrics carry the additional MPP caveat: recorded opens (32–33%) far exceed human opens, and B's open advantage (+1.07pp among non-Apple clients in sensitivity analysis, §4.5) is at most weak mechanistic support (“subject drew slightly more attention”), not evidence of incremental clicks at the pre-registered standard.

### 4.3 Guardrails

| Guardrail | A (events/n) | B (events/n) | Diff pp | 95% CI pp | Margin pp | Upper bound < margin? |
|---|---|---|---|---|---|---|
| Unsubscribe / delivered | 42 / 23,549 = 0.178% | 38 / 23,554 = 0.161% | −0.017 | [−0.093, +0.059] | +0.10 | ✅ Yes (+0.059) |
| Spam complaint / delivered | 4 / 23,549 = 0.017% | 2 / 23,554 = 0.008% | −0.008 | [−0.036, +0.016] | +0.03 | ✅ Yes (+0.016) |

Caveats an auditor must attach:

- Guardrail “pass” is a statement about the **upper confidence bound vs a tolerance margin**, not proof of zero harm. For unsubscribe we can rule out increases above +0.059pp; we cannot rule out a tiny increase (+0.03pp, say) — the margin defines how much ignorance is acceptable, and it was set before data arrived.
- Spam complaints are single-digit counts. The Newcombe interval handles the skewness honestly (Wald intervals would go negative here and understate the upper tail), but with 4 vs 2 events the bound is necessarily wide relative to baseline. Absolute-margin framing (+0.03pp) is the right scale for sender-reputation risk; relative-risk CIs (0.09–2.73) are shown in the CSV for completeness and should not be quoted as “complaints halved”.

### 4.4 Pre-specified subgroups (exploratory)

| Segment | A CTR | B CTR | Diff pp | 95% CI pp | Raw p |
|---|---:|---:|---:|---:|---:|
| new | 2.842% (190/6,685) | 3.521% (234/6,646) | +0.679 | [+0.082, +1.279] | 0.0256 |
| established | 2.665% (324/12,156) | 2.882% (354/12,283) | +0.217 | [−0.196, +0.630] | 0.3024 |
| dormant | 1.593% (75/4,708) | 1.384% (64/4,625) | −0.209 | [−0.708, +0.287] | 0.4040 |

![Forest plot](../outputs/figures/subgroup_forest.svg)

- Diff-of-differences interaction screens (segment vs. rest, Wald): **new p = 0.099 · established p = 0.731 · dormant p = 0.054** — none reaches 0.05, and no multiplicity correction has even been applied yet.
- The eye-catching “new subscribers love it” (+0.68pp) is exactly the pattern noise produces when one of three subgroups is sliced post hoc: a within-subgroup p = 0.026 with a non-significant interaction is *not* evidence of differential effect. The correct claim is: “data are compatible with a somewhat larger effect for new subscribers and with no heterogeneity at all.”
- Actionable use: pre-register the segment-interaction as a secondary hypothesis in the replication (§5). No segment-targeted rollout is justified now.

### 4.5 Sensitivity analyses (pre-specified)

| Sensitivity | Diff pp | 95% CI pp | p | Effect on conclusion |
|---|---:|---:|---:|---|
| Primary excluding suspected bot clicks (586 vs 641 clicks) | +0.233 | [−0.055, +0.521] | 0.112 | None — slightly attenuated, still inconclusive. Bot-flag balance (3 in A vs 11 in B) is small-count noise; removing them does not create or destroy the signal. |
| Open diagnostic, non-Apple clients only (n ≈ 12.7k/arm) | +1.074 | [+0.052, +2.097] | 0.0395 | Mechanistic support only. Confirms the recorded-open gap is not purely an MPP artefact, but opens remain a diagnostic. |

No pre-specified sensitivity flips the primary verdict — the conclusion is not hostage to bot-flagging choices.

### 4.6 What was *not* done (and why)

- **No post-hoc (“observed”) power.** It is a 1-to-1 transform of the p-value; the CI carries the information.
- **No interim looks / sequential retesting.** The fixed-horizon rule was honoured; dashboards during the window would have invited peeking at a p-value that wandered across 0.05 by chance.
- **No covariate-adjusted primary model.** Assignment was balanced; a pre-registered CUPED/stratified estimator could have narrowed the CI slightly in a future design, but retrofitting one now to chase significance would break the confirmatory contract. (For the replication: consider pre-specifying stratification by segment to buy precision legitimately.)
- **No pooling with a future send** without a group-sequential plan.

## 5. Decision

Applying `PREREGISTRATION.md` §7 mechanically (and as coded in `src/analyze.py` → `outputs/decision.json`):

1. Critical DQ/SRM failure? **No.**
2. Guardrail breach? **No.**
3. Primary p < 0.05 with CI > 0? **No** (p = 0.0705; CI [−0.022, +0.557]pp).
4. Futility (upper CI < +0.15pp)? **No** (+0.557pp).
5. → **EXTEND/REPLICATE.** Do not ship B as a proven improvement; do not abandon it either.

### Replication sizing (80% power, α = 0.05 two-sided, baseline CTR 2.50%)

| Target effect | Delivered / arm | Approx. assigned / arm @ ~98.1% delivery |
|---|---:|---:|
| +15% relative (+0.375pp) — recommended planning target | 29,181 | ~29,800 |
| +12% relative (+0.30pp) | 45,012 | ~45,900 |
| Observed point estimate (+0.267pp) | 56,482 | ~57,600 |

Planning on the observed estimate alone is optimistic (winner's curse): conditional on p ≈ 0.07 the true effect is likelier smaller than +0.267pp than larger. If list size cannot support ~30k delivered/arm in one send, run two sends under one pre-registered group-sequential plan (e.g. O'Brien–Fleming spending) with user-level assignment frozen — do **not** improvise peeking.

### If leadership ships anyway

That is a business judgement overriding a statistical pre-commitment. The audit trail then requires: (i) logging the deviation in the pre-registration, (ii) no external claim of a proven uplift, (iii) guardrail monitoring on rollout (unsubscribe/complaint upper bounds), and (iv) treating the rollout itself as unblinded — i.e. its “results” can't be recycled as confirmatory evidence.

## 6. Limitations

1. **Synthetic data.** Rates, segments and bot flags were generated from documented parameters (`src/generate_data.py`) with the true B effect deliberately set below the design MDE. The dataset demonstrates audit mechanics and decision discipline; it estimates nothing about any real list. The exact 50/50 assigned counts (SRM p = 1.000) are an artefact of exact-allocation generation.
2. **Single send.** One December send cannot separate subject-line effects from seasonality/novelty, and says nothing about repeated exposure or fatigue — a rolled-out B is experienced monthly, not once.
3. **Click measurement.** Security scanners and privacy pre-fetching contaminate clicks modestly; the bot-flag sensitivity bounds this only as well as the flag is accurate.
4. **Open diagnostics.** MPP inflation is modelled, not measured; real non-Apple sensitivity analyses inherit client-mix confounding (client correlates with device/segment).
5. **Rare guardrail events.** Spam-complaint inference rests on 6 total events; the margin-pass is the strongest statement available at this n, and replication should retain complaint monitoring rather than treat it as settled.
6. **Provenance.** As noted in the pre-registration, this package's commit hashes bind the analysis to the plan text; a production audit should additionally anchor the pre-registration in a server-timestamped tracker before launch.

## 7. Reproducibility

```bash
python3 src/generate_data.py   # regenerates data/email_experiment.csv (seed 20261201)
python3 src/analyze.py         # checks + tables + figures + outputs/decision.json
python3 -m unittest discover -s tests -v
```

- Dependencies: **Python ≥3.9 standard library only** (no pandas/scipy) — `src/stats.py` implements the pooled z-test, Wilson/Newcombe intervals, RR log-interval, χ² SRM, Holm and sample-size math.
- Inputs are hash-pinned in `outputs/decision.json` (data CSV, config JSON, pre-registration MD).
- Figures are generated SVG: `primary_effect_ci.svg`, `funnel.svg`, `subgroup_forest.svg`.
- Tables: `data_quality_checks`, `primary_result`, `secondary_results`, `guardrail_results`, `subgroup_results`, `interaction_screens`, `sensitivity_results`, `power_mde` (all under `outputs/tables/`).

**Auditor sign-off checklist:** ☐ pre-registration predates send ☐ primary metric & α unchanged ☐ SRM/DQ pass ☐ guardrail margins unchanged ☐ Holm applied to secondaries ☐ subgroups labelled exploratory ☐ decision follows §7 mechanically ☐ deviations logged (none).

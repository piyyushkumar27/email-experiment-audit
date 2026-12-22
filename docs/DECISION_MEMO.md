# Decision memo — EMAIL-2026-014 benefit-led subject line

| | |
|---|---|
| **To** | Lifecycle Marketing Lead; Growth analytics reviewers |
| **From** | Experiment audit (analysis of EMAIL-2026-014) |
| **Date** | 2026-12-15 (fixed-horizon analysis; attribution window closed 2026-12-08) |
| **Re** | Ship / no-ship decision for Variant B (benefit-led subject + personalised preview) |
| **Pre-registration** | [`PREREGISTRATION.md`](../PREREGISTRATION.md), frozen 2026-11-27, before send |
| **Data** | 48,000 assigned (24,000/arm); 47,103 delivered. **Synthetic illustrative data** — see README; no real subscribers |

---

## Recommendation

> **Do not ship Variant B on this evidence. Run a fresh, adequately powered replication.**
>
> The primary result is *inconclusive*, not negative: the 95% CI for the click-through
> difference runs from essentially zero to a worthwhile gain. Guardrails pass. Under the
> decision rule frozen before launch this is the pre-registered **EXTEND/REPLICATE** outcome —
> neither a ship (CI includes 0, p = 0.071) nor a kill (upper CI bound +0.56pp is well above the
> +0.15pp minimum worthwhile effect). Shipping now would be deciding on a coin-flip-adjacent
> result; killing it would discard a plausible +0.3–0.5pp effect. The honest action is one more
> clean test.

## Evidence

**Primary metric — click-through rate per delivered email (7-day window)**

| Arm | Delivered | Clicks | CTR |
|---|---:|---:|---:|
| A (control) | 23,549 | 589 | 2.501% |
| B (treatment) | 23,554 | 652 | 2.768% |
| **B − A** | | | **+0.267 pp** (95% Newcombe CI **−0.022 to +0.557** pp); relative **+10.7%** (95% CI −0.9% to +23.5%); two-sided **p = 0.071** |

![Primary effect](../outputs/figures/primary_effect_ci.svg)

The design targeted a 15% relative uplift (+0.45pp at the assumed 3.0% baseline). At the
observed 2.50% control rate, this sample could detect ≈+0.40pp (16% relative) with 80% power —
the observed +0.27pp sits below that, which is exactly why the CI straddles zero. The data are
*compatible* with anything from “no effect” to “+0.56pp”. That is the finding; no amount of
re-slicing turns it into a ship decision (see below).

**Guardrails — both pass (non-inferiority margins pre-registered)**

| Guardrail | A | B | B−A (95% CI) | Margin | Verdict |
|---|---:|---:|---:|---:|---|
| Unsubscribe / delivered | 0.178% (42) | 0.161% (38) | −0.017pp (−0.093, +0.059) | +0.10pp | ✅ Pass |
| Spam complaints / delivered | 0.017% (4) | 0.008% (2) | −0.008pp (−0.036, +0.016) | +0.03pp | ✅ Pass |

No adverse signal on list health — but note spam counts are tiny (4 vs 2); the pass means
“upper bound below the tolerance margin”, not “proven zero complaint risk”. Sender-reputation
monitoring should continue in any replication.

**Secondary metrics — supportive at best, none survives multiplicity correction**

| Metric | B−A | Raw p | Holm-adjusted p |
|---|---:|---:|---:|
| Open rate / delivered *(diagnostic — MPP inflated)* | +0.97pp | 0.024 | 0.073 |
| Conversion / delivered | +0.17pp | 0.043 | 0.086 |
| Click-to-open *(diagnostic)* | +0.71pp | 0.098 | 0.098 |

Two raw p-values under 0.05 will tempt a “look, conversions are up 23%” narrative. Resist it:
after the pre-registered Holm correction **none is significant**, and per §7 of the
pre-registration secondaries cannot override an inconclusive primary anyway. They are
consistent with the primary point estimate (directionally positive) and raise the prior for
the replication — that is their proper role.

**Data validity — clean**

Sample-ratio check passes (24,000 vs 24,000 assigned; χ² p = 1.000 — exact allocation in this
dataset), delivered counts are balanced (23,549 vs 23,554), covariate shares differ by ≤0.8pp
across arms, and all critical integrity checks pass (unique IDs, clicks/opens/unsubscribes only
where delivered, all clicks inside the 7-day window). Full table:
[`outputs/tables/data_quality_checks.csv`](../outputs/tables/data_quality_checks.csv).
There is no data-quality excuse available to either side of this decision.

**Robustness**

- Excluding suspected bot clicks: +0.233pp (95% CI −0.055, +0.521), p = 0.112 — same conclusion, slightly smaller.
- Opens among non-Apple clients only (MPP-free diagnostic): +1.07pp (95% CI +0.05, +2.10) — the subject line plausibly does win a little more attention; opens still don't decide shipments.

## What we must *not* do with these numbers

1. **Don't ship to the “new subscriber” segment.** That subgroup shows +0.68pp (95% CI +0.08, +1.28, raw p = 0.026), but the pre-specified interaction screen (`new` vs rest) is p = 0.099, the other segments are flat/negative (established +0.22pp; dormant −0.21pp), and segment-hunting after seeing results is how false wins are manufactured. Segment-specific rollout is a hypothesis for the replication to test — optionally as a pre-registered secondary claim — not a decision today.
2. **Don't “just extend the window / add next send and pool”.** Pooling after peeking at p = 0.071 without an alpha-spending plan quietly inflates false-positive risk. A replication must be a fresh sample under a fresh (or amended, pre-registered) plan; if leadership insists on pooling, that requires a sequential-design justification signed before more data arrives.
3. **Don't report post-hoc power.** “We had 41% power for the observed effect” is just p = 0.071 restated. The CI already says everything: effects above +0.56pp are ruled out; effects up to that remain live possibilities.

## Recommended next step (costed)

Run **one** replication send, pre-registered the same way, sized honestly:

| Replication target | Delivered needed / arm | ≈ Assigned / arm |
|---|---:|---:|
| Detect +15% relative at observed 2.50% baseline (+0.375pp, 80% power) | 29,181 | ~29,800 |
| Detect the observed +0.27pp (80% power) — likely infeasible in one send | 56,500 | ~57,600 |

Powering on the observed effect is optimistic (it ignores winner's-curse shrinkage), so the
practical recommendation is the first row, possibly across two sends with user-level assignment
held fixed and a group-sequential (alpha-spending) plan declared up front. Pre-register the
`new`-segment interaction as a secondary hypothesis this time if the team wants that claim tested.

**Value framing for the decision:** at the point estimate, B is worth ≈+63 clicks and ≈+40
conversions per 23.5k delivered sends — real money if conversion value is material, and cheap
to implement. That asymmetry is why the answer is “replicate”, not “abandon”. If leadership
chooses to ship anyway as a judgment call, log it as an explicit deviation from the
pre-registration, do not claim a proven uplift, and keep guardrail monitoring on rollout.

## Bottom line

Inconclusive primary (+0.27pp, CI −0.02 to +0.56, p = 0.071) · guardrails pass · data clean ·
secondaries/subgroups suggestive but not confirmatory → **EXTEND/REPLICATE. Do not ship B yet.**

*Machine-readable verdict: [`outputs/decision.json`](../outputs/decision.json) ·
Technical detail: [`AUDIT_REPORT.md`](AUDIT_REPORT.md) · All tables: [`outputs/tables/`](../outputs/tables/)*

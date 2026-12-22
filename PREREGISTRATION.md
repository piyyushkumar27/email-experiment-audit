# Pre-registration — EMAIL-2026-014

**Title:** Benefit-led subject line + personalised preview text vs. generic newsletter subject (A/B email experiment)
**Experiment ID:** EMAIL-2026-014
**Pre-registered at:** 2026-11-27 10:00 IST (Asia/Kolkata) — *before* send and before any outcome data existed
**Planned send:** 2026-12-01 09:00 IST · **Attribution window:** 7 days · **Planned analysis:** 2026-12-15
**Machine-readable companion:** [`config/preregistration.json`](config/preregistration.json) — the analysis script reads its thresholds from this file, so the decision rule in code cannot silently drift from this document.
**Authors / approvers:** Growth analytics (experiment owner), Lifecycle marketing (content owner), Data platform (assignment & logging owner). Sign-off recorded in the experiment tracker before launch.

> **Provenance note (honest limitation).** This repository is a reproducible rebuild of the audit package. The SHA-256 of this file is recorded in `outputs/decision.json` at analysis time, which binds the analysis to this exact text. In a live organisation this document would additionally live in a timestamped, append-only tracker (e.g. an issue/PR with server timestamps) created before launch; a git commit packaged afterwards cannot by itself prove the clock. Readers should treat the dates above as the *as-designed* plan and the hash chain as the integrity evidence available here.

---

## 1. Background and hypothesis

The monthly newsletter currently uses a generic subject line (“Your December update is here”) with a boilerplate preview. Stakeholders hypothesise that a benefit-led subject line naming the member’s own rewards, plus a personalised preview repeating that benefit, will increase engagement.

- **H1 (primary):** Variant B increases click-through rate per delivered email versus Variant A.
- **H0:** No difference in click-through rate per delivered email.

Subject lines act first on opens, but opens are no longer a trustworthy primary metric (see §4), so the confirmatory claim is staked on clicks.

## 2. Variants

| Arm | Subject line | Preview text | Body / CTA / images |
|---|---|---|---|
| **A (control)** | “Your December update is here” | “News, offers and updates from us this month…” | Identical |
| **B (treatment)** | “Your member rewards are ready, {{first_name}}” | “You have rewards waiting — see what is new in your account…” | Identical |

Only subject + preview change. Rewards balance/eligibility logic, landing pages, send time, sender and frequency are held constant. Personalisation token falls back to a generic greeting when `first_name` is missing (pre-specified; missing-name users stay in the analysis).

## 3. Population, randomisation, and analysis population

- **Eligible population:** subscribers with a deliverable opted-in address at assignment time; transactional-only contacts excluded.
- **Randomisation unit:** subscriber (`user_id`), assigned **once**, 50/50, before send. User-level (not per-send) assignment prevents the same person seeing both variants across resends.
- **Target sample:** 24,000 assigned per arm (≈23,500 delivered per arm after hard bounces; see §6).
- **Analysis population (primary):** intention-to-treat on delivered — all randomised subscribers whose email was delivered, analysed in their assigned arm regardless of opens. Hard bounces are undeliverable and excluded from delivered denominators (they cannot click); no other post-assignment exclusions.
- **Contamination controls:** assignment logged immutably at send; resend/burst logic must reuse the assignment service; suppression lists applied pre-assignment only.

## 4. Metrics

### 4.1 Primary metric (single, confirmatory)

**Click-through rate per delivered email = clicked ÷ delivered**, per randomised subscriber, within 7 days of send.

Rationale: a click is a deliberate human action and is far less distorted than opens. Since Apple Mail Privacy Protection (2021), many clients pre-fetch tracking pixels, recording machine “opens” that no human saw. Open-based rates (including click-to-open) are therefore **diagnostics only** in this experiment — they may explain a click result, they may never substitute for it.

### 4.2 Secondary metrics (supportive only, Holm-adjusted as a family)

1. Open rate per delivered (diagnostic; MPP-inflated).
2. Click-to-open rate (diagnostic; MPP-distorted denominator).
3. Conversion rate per delivered (completed target action within 7 days).

Secondaries are reported with effect sizes and CIs regardless of significance. **No secondary result can overturn the primary decision rule** — in particular, a “significant” conversion or open result alongside an inconclusive primary is not a ship recommendation; at most it motivates the replication's hypothesis.

### 4.3 Guardrails (non-inferiority, must pass to ship)

| Guardrail | Margin (B−A, absolute) | Pass rule |
|---|---|---|
| Unsubscribe rate per delivered | **+0.10 pp** | Upper bound of two-sided 95% Newcombe CI < margin |
| Spam-complaint rate per delivered | **+0.03 pp** | Upper bound of two-sided 95% Newcombe CI < margin |

Margins reflect list-owner tolerance: baseline unsubscribe ≈0.18% and complaints ≈0.02% are already near mailbox-provider thresholds where sender reputation is at stake; an increase beyond the margin is material even if clicks rise. Guardrail tests are one-sided in intent but implemented conservatively via the two-sided 95% CI upper bound (equivalent to a one-sided 97.5% bound).

Delivery/bounce rate is monitored as a data-quality diagnostic, not a guardrail: subject lines cannot plausibly change hard-bounce rates, so a large difference would signal an assignment/logging fault.

## 5. Statistical methods (fixed before data collection)

- **Primary test:** two-proportion pooled z-test (score test), two-sided **α = 0.05**, applied once at the fixed horizon. No alpha is spent on the primary metric elsewhere.
- **Effect estimation:** absolute difference (pp) with **Newcombe hybrid-score 95% CI** (preferred to Wald for low-rate metrics); relative uplift (B/A − 1) with log-method 95% CI.
- **Secondaries:** same estimators; **Holm** step-down adjustment across the 3-metric family.
- **SRM check:** chi-square goodness-of-fit of assigned counts vs 50/50; **p < 0.001** = invalid experiment (investigate assignment/logging; do not decide).
- **Covariate balance:** segment / mail-client / device shares by arm (diagnostic).
- **Sequential monitoring:** **none.** Fixed-horizon only — one analysis after the 7-day window closes. Interim peeking would inflate Type I error; if a future experiment needs monitoring it must pre-specify an alpha-spending (e.g. O'Brien–Fleming) plan instead.
- **Post-hoc power:** will **not** be reported (observed power is a monotone transform of the p-value and adds nothing). Precision is interpreted through the CI against the thresholds in §7, and through the design MDE in §6.

## 6. Sample size and minimum detectable effect

Planning assumptions: baseline CTR 3.0%, relative MDE **15%** (absolute +0.45 pp), α = 0.05 two-sided, power 80%.

→ Required **24,193 delivered per arm**; with an expected ≈98% delivery rate we target **24,000 assigned per arm** and accept a hair under 80% design power if bounces run at expectation. (The audit report recomputes the achieved MDE at the observed control rate.)

The 15% relative MDE was chosen as the smallest uplift that would justify the ongoing personalisation-token maintenance and rendering QA — i.e. effects smaller than this are not worth shipping machinery for, even if detectable with a bigger list. **Minimum worthwhile effect** for the futility rule (§7) is set lower, at **+0.15 pp absolute**, to distinguish “prove it isn't useful” from “not yet proven useful”.

## 7. Pre-registered decision rule

Applied mechanically, in this order:

1. **INVALID — do not decide** if SRM p < 0.001 or any critical data-quality check fails (duplicates, impossible event sequences, window violations). Investigate and re-randomise.
2. **DO NOT SHIP (guardrail)** if any guardrail upper CI bound ≥ its margin.
3. **SHIP B** only if *all* of: primary p < 0.05 **and** Newcombe 95% CI entirely above 0 **and** guardrails pass **and** no invalid condition.
4. **DO NOT SHIP (futility)** if the primary upper 95% CI bound < +0.15 pp: even the optimistic bound is below the minimum worthwhile effect — abandon B as designed.
5. **EXTEND / REPLICATE (inconclusive)** otherwise — CI includes 0 but reaches worthwhile effects. Run a **fresh** replication on a new sample sized for the updated baseline. Do **not** silently pool the peeked datasets without an alpha-spending plan, and do **not** promote a secondary/subgroup finding to a ship decision.

## 8. Pre-specified subgroups and sensitivities

**Subgroups (exploratory, hypothesis-generating):** tenure segment — `new` (<90 days since subscription), `established`, `dormant` (>12 months inactive). Reported as a forest plot with per-segment CIs and diff-of-differences interaction screens. Subgroup claims require an interaction, not merely a within-subgroup p < 0.05, and still cannot override §7.

**Sensitivities (pre-specified):**

1. Suspected bot clicks (security-scanner / link-prefetch clicks flagged in logging) set to 0 — events excluded, delivered denominators unchanged.
2. Open-based diagnostics repeated excluding Apple Mail clients (MPP-affected).

If a sensitivity flips the primary conclusion, that fragility is reported prominently; the primary (all-clicks) analysis remains the decision basis per §7.

## 9. Risks, ethics, and compliance

- Only opted-in subscribers; one click anywhere honours unsubscribe immediately (footer + List-Unsubscribe header) in both arms.
- No deceptive subject lines: B's claim (“rewards are ready”) must be true for every recipient at send time; eligibility logic is tested pre-launch. CAN-SPAM / GDPR / India's DPDP Act requirements (accurate headers/subject, functioning opt-out, data minimisation) apply to both arms equally.
- Sender-reputation risk is the binding constraint — hence hard guardrail margins (§4.3) rather than post-hoc judgement.
- `user_id` in the analysis extract is pseudonymous; no names, addresses, or message content are included. (In this repository the data are synthetic — see README.)

## 10. Known limitations accepted at design time

- Single send: results may not generalise across seasons/newsletter types; novelty effects cannot be separated from subject-line effects in one send.
- Clicks still include some automated security-scanner clicks (addressed by sensitivity #1, imperfectly).
- Apple MPP makes client-level open diagnostics approximate; non-Apple sensitivity (#2) is a partial remedy.
- Fixed-horizon design trades speed for validity: the team must resist interim dashboard peeking (dashboards show counts only until the window closes).

## 11. Deviations

Any deviation from this document (metric redefinition, window change, exclusion, early analysis) must be logged here with date, reason, and whether outcomes had been seen — and the affected claims downgraded from confirmatory to exploratory. **As of the 2026-12-15 analysis: no deviations.** The analysis script enforces §§4–7 from `config/preregistration.json`.
